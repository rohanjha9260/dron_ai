"""XGBoost placement readiness predictor with integrity checks and SHAP support."""

import logging
import os
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml_engine.artifacts.integrity import (
    ChecksumNotFoundError,
    verify_file_integrity,
    write_sha256_sidecar,
)
from ml_engine.evaluation.metrics import evaluate_binary_classifier
from ml_engine.explainability.shap_explainer import ShapExplainer
from ml_engine.preprocessing import (
    FEATURE_NAMES,
    load_scaler,
    normalize_features,
    prepare_dataset_features,
    save_scaler,
)

logger = logging.getLogger(__name__)

# Re-export cleanly for compatibility
__all__ = ["ChecksumNotFoundError", "PlacementPredictor"]


class PlacementPredictor:
    """XGBoost-based placement readiness predictor loaded once as a runtime singleton."""

    model_version: str = "xgboost-v1"

    def __init__(
        self,
        max_depth: int = 5,
        learning_rate: float = 0.05,
        n_estimators: int = 150,
        eval_metric: str = "logloss",
        random_state: int = 42,
        n_jobs: int = 1,
    ) -> None:
        self.model: XGBClassifier | None = None
        self.scaler: StandardScaler | None = None
        self.is_trained: bool = False
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.n_estimators = n_estimators
        self.eval_metric = eval_metric
        self.random_state = random_state
        self.n_jobs = n_jobs
        self._cached_feature_importance: dict[str, float] | None = None
        self._cached_top_factors: list[str] | None = None
        self._cached_booster: Any = None
        self._explainer: ShapExplainer | None = None

    def train(
        self,
        data_path: str,
        save_path: str | None = None,
        scaler_save_path: str | None = None,
    ) -> dict[str, Any]:
        """Train XGBoost with an 80/20 leakage-free split and optionally serialize."""
        if not os.path.exists(data_path):
            raise FileNotFoundError(f"Training dataset not found at: {data_path}")

        logger.info("Loading and preprocessing training data from: %s", data_path)
        raw_df = pd.read_csv(data_path)
        x_df, y_series = prepare_dataset_features(raw_df)

        x_mat = x_df.to_numpy(dtype=np.float64)
        y_vec = y_series.to_numpy(dtype=int)

        x_train_raw, x_test_raw, y_train, y_test = train_test_split(
            x_mat,
            y_vec,
            test_size=0.20,
            stratify=y_vec,
            random_state=self.random_state,
        )

        x_train, local_scaler = normalize_features(x_train_raw, scaler=None)
        x_test, _ = normalize_features(x_test_raw, scaler=local_scaler)

        local_model = XGBClassifier(
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            n_estimators=self.n_estimators,
            eval_metric=self.eval_metric,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=self.random_state,
            n_jobs=self.n_jobs,
        )

        logger.info("Training XGBClassifier...")
        local_model.fit(x_train, y_train)
        self.model = local_model
        self.scaler = local_scaler
        self.is_trained = True
        self._update_cached_importances()

        y_pred = self.model.predict(x_test)
        y_proba = self.model.predict_proba(x_test)[:, 1]
        metrics = evaluate_binary_classifier(y_test, y_pred, y_proba)

        importances = self.model.feature_importances_
        sorted_importance = dict(
            sorted(
                ((name, float(imp)) for name, imp in zip(FEATURE_NAMES, importances)),
                key=lambda item: item[1],
                reverse=True,
            )
        )
        metrics["feature_importance"] = sorted_importance

        if save_path:
            self.save(save_path)
        if scaler_save_path and self.scaler is not None:
            save_scaler(self.scaler, scaler_save_path)

        return metrics

    def predict(
        self,
        features: np.ndarray,
        scaler: StandardScaler | None = None,
        include_shap: bool = False,
    ) -> dict[str, Any]:
        """Run fast (<5ms SLA) single-row placement probability inference."""
        if self.model is None:
            raise RuntimeError(
                "Placement model is not loaded or trained. Call train() or load() first."
            )

        feat_arr = np.asarray(features, dtype=np.float64)
        if feat_arr.ndim == 1:
            if feat_arr.shape[0] != len(FEATURE_NAMES):
                raise ValueError(
                    f"Expected feature array with {len(FEATURE_NAMES)} elements, "
                    f"got {feat_arr.shape[0]}"
                )
            feat_arr = feat_arr.reshape(1, -1)
        elif feat_arr.ndim == 2:
            if feat_arr.shape[0] != 1:
                raise ValueError(
                    f"predict() expects a single feature vector (1 row), got shape {feat_arr.shape}."
                )
            if feat_arr.shape[1] != len(FEATURE_NAMES):
                raise ValueError(
                    f"Expected feature matrix with {len(FEATURE_NAMES)} columns, "
                    f"got {feat_arr.shape[1]}"
                )
        else:
            raise ValueError(f"Invalid feature array dimensions: {feat_arr.ndim}")

        feat_arr = np.nan_to_num(feat_arr.copy(), nan=0.0, posinf=0.0, neginf=0.0)
        active_scaler = scaler if scaler is not None else self.scaler
        if active_scaler is not None:
            mean = getattr(active_scaler, "mean_", None)
            scale = getattr(active_scaler, "scale_", None)
            if mean is not None and scale is not None:
                safe_scale = np.where(scale == 0.0, 1.0, scale)
                feat_arr = (feat_arr - mean) / safe_scale
            else:
                feat_arr = active_scaler.transform(feat_arr)

        if self._cached_feature_importance is None:
            self._update_cached_importances()

        if self._cached_booster is not None:
            proba = float(self._cached_booster.inplace_predict(feat_arr)[0])
        else:
            proba = float(self.model.predict_proba(feat_arr)[0, 1])

        result: dict[str, Any] = {
            "placement_probability": round(proba, 4),
            "is_placed": bool(proba >= 0.5),
            "feature_importance": dict(self._cached_feature_importance or {}),
            "top_factors": list(self._cached_top_factors or []),
        }

        if include_shap:
            if self._explainer is None:
                self._explainer = ShapExplainer(self.model, FEATURE_NAMES)
            shap_detail = self._explainer.explain_single(feat_arr)
            result["shap_values"] = shap_detail["shap_values"]
            result["base_value"] = shap_detail["base_value"]
            result["top_drivers"] = shap_detail["top_drivers"]

        return result

    def _update_cached_importances(self) -> None:
        self._explainer = None
        get_booster = getattr(self.model, "get_booster", None)
        self._cached_booster = get_booster() if callable(get_booster) else None
        importances = getattr(self.model, "feature_importances_", None)
        if importances is not None:
            feature_imp = {name: float(imp) for name, imp in zip(FEATURE_NAMES, importances)}
            self._cached_feature_importance = dict(
                sorted(feature_imp.items(), key=lambda item: item[1], reverse=True)
            )
            self._cached_top_factors = list(self._cached_feature_importance.keys())[:3]
        else:
            self._cached_feature_importance = {}
            self._cached_top_factors = []

    def save(self, model_path: str) -> str:
        """Serialize model, scaler, and feature schema alongside a SHA-256 sidecar."""
        if self.model is None:
            raise RuntimeError(
                "Cannot save an uninitialized model. Train or load a model first."
            )

        abs_path = os.path.abspath(model_path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        payload = {
            "model": self.model,
            "scaler": self.scaler,
            "feature_names": FEATURE_NAMES,
        }
        tmp_model = f"{abs_path}.tmp"
        tmp_sidecar = f"{abs_path}.sha256.tmp"
        try:
            joblib.dump(payload, tmp_model)
            sha256_hash = write_sha256_sidecar(tmp_model)
            # Move tmp sidecar written as `<tmp_model>.sha256` to `tmp_sidecar` then replace both
            os.replace(f"{tmp_model}.sha256", tmp_sidecar)
            os.replace(tmp_model, abs_path)
            os.replace(tmp_sidecar, f"{abs_path}.sha256")
        finally:
            for leftover in (tmp_model, f"{tmp_model}.sha256", tmp_sidecar):
                if os.path.exists(leftover):
                    os.remove(leftover)
        logger.info("Saved XGBoost model to: %s (SHA-256: %s)", abs_path, sha256_hash)
        return abs_path

    def load(
        self,
        model_path: str,
        allowed_dir: str | None = None,
        expected_hash: str | None = None,
    ) -> None:
        """Load pre-trained XGBoost payload after fail-closed SHA-256 verification."""
        resolved_path = verify_file_integrity(
            model_path,
            allowed_dir=allowed_dir,
            expected_hash=expected_hash,
            require_sidecar=True,
        )

        loaded_obj = joblib.load(resolved_path)
        if isinstance(loaded_obj, dict):
            model = loaded_obj.get("model")
            scaler = loaded_obj.get("scaler")
            if "feature_names" in loaded_obj and loaded_obj["feature_names"] != FEATURE_NAMES:
                raise ValueError(
                    f"Artifact feature schema mismatch: {loaded_obj['feature_names']}"
                )
            if not isinstance(model, XGBClassifier):
                raise TypeError(f"Payload does not contain a valid XGBClassifier: {type(model)}")
            self.model = model
            self.scaler = scaler
        elif isinstance(loaded_obj, XGBClassifier):
            self.model = loaded_obj
            self.scaler = None
        else:
            raise TypeError(
                f"Loaded artifact is not a valid XGBClassifier or payload: {type(loaded_obj)}"
            )

        if hasattr(self.model, "set_params"):
            try:
                self.model.set_params(n_jobs=1)
            except Exception:
                pass

        self.is_trained = True
        self._update_cached_importances()
        logger.info("Loaded XGBoost model from: %s", resolved_path)


__all__ = ["ChecksumNotFoundError", "PlacementPredictor", "load_scaler"]
