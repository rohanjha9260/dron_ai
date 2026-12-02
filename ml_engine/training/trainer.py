"""Model training pipelines with leakage-free train/test scaling and integrity sidecars."""

from typing import Any

from ml_engine.inference.placement import PlacementPredictor


def train_placement_model(
    *,
    data_path: str,
    save_path: str | None = None,
    scaler_save_path: str | None = None,
    max_depth: int = 5,
    learning_rate: float = 0.05,
    n_estimators: int = 150,
    random_state: int = 42,
) -> dict[str, Any]:
    """Train, evaluate, and serialize the XGBoost placement predictor and StandardScaler."""
    predictor = PlacementPredictor(
        max_depth=max_depth,
        learning_rate=learning_rate,
        n_estimators=n_estimators,
        eval_metric="logloss",
        random_state=random_state,
        n_jobs=1,
    )
    return predictor.train(
        data_path=data_path,
        save_path=save_path,
        scaler_save_path=scaler_save_path,
    )
