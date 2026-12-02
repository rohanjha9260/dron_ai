"""SHAP tree explainability engine with cached explainer state."""

from typing import Any

import numpy as np


class ShapExplainer:
    """Compute local SHAP feature attributions for tree-based placement classifiers."""

    def __init__(self, model: Any, feature_names: list[str]) -> None:
        self._model = model
        self._feature_names = feature_names
        self._explainer: Any | None = None

    def _get_explainer(self) -> Any:
        try:
            import shap
        except ImportError as exc:
            raise RuntimeError(
                "SHAP explanations require the optional 'shap' dependency"
            ) from exc
        if self._explainer is None:
            self._explainer = shap.TreeExplainer(self._model)
        return self._explainer

    def explain_single(self, feat_2d: np.ndarray) -> dict[str, Any]:
        """Return per-feature SHAP contributions, base value, and ranked drivers."""
        arr_in = np.asarray(feat_2d, dtype=np.float64)
        if arr_in.ndim != 2 or arr_in.shape[0] != 1:
            raise ValueError(
                f"explain_single() expects a 2D single-row array, got shape {arr_in.shape}"
            )
        explainer = self._get_explainer()
        shap_vals = explainer.shap_values(arr_in)
        if isinstance(shap_vals, list):
            shap_array = np.asarray(shap_vals[1][0], dtype=np.float64)
        else:
            arr = np.asarray(shap_vals, dtype=np.float64)
            shap_array = arr[0] if arr.ndim == 2 else arr

        expected_val = getattr(explainer, "expected_value", None)
        base_value: float | None = None
        if isinstance(expected_val, (list, np.ndarray)):
            flat = np.asarray(expected_val, dtype=np.float64).ravel()
            if flat.size > 0:
                base_value = float(flat[-1])
        elif expected_val is not None:
            base_value = float(expected_val)

        shap_map = {
            name: float(val) for name, val in zip(self._feature_names, shap_array)
        }
        ranked = sorted(shap_map.items(), key=lambda kv: abs(kv[1]), reverse=True)
        top_drivers = [
            {
                "feature": name,
                "contribution": round(val, 4),
                "direction": "positive" if val >= 0 else "negative",
            }
            for name, val in ranked[:5]
        ]
        return {
            "shap_values": shap_map,
            "base_value": base_value,
            "top_drivers": top_drivers,
        }
