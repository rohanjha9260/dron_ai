"""Model evaluation metrics and single-row latency SLA benchmarks."""

import time
from collections.abc import Callable
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)


def evaluate_binary_classifier(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: np.ndarray,
) -> dict[str, Any]:
    """Compute standardized binary placement classification metrics."""
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "roc_auc": float(roc_auc_score(y_true, y_proba)),
        "f1_score": float(f1_score(y_true, y_pred)),
        "confusion_matrix": confusion_matrix(y_true, y_pred).tolist(),
        "classification_report": classification_report(y_true, y_pred, output_dict=True),
    }


def benchmark_single_row_latency(
    predict_fn: Callable[[np.ndarray], Any],
    sample_vector: np.ndarray,
    *,
    iterations: int = 50,
) -> dict[str, float]:
    """Measure p50, p95, and mean inference latency in milliseconds."""
    predict_fn(sample_vector)  # Warmup
    timings_ms: list[float] = []
    for _ in range(max(1, iterations)):
        start = time.perf_counter()
        predict_fn(sample_vector)
        timings_ms.append((time.perf_counter() - start) * 1000.0)
    arr = np.asarray(timings_ms, dtype=np.float64)
    return {
        "mean_ms": round(float(np.mean(arr)), 4),
        "p50_ms": round(float(np.percentile(arr, 50)), 4),
        "p95_ms": round(float(np.percentile(arr, 95)), 4),
        "max_ms": round(float(np.max(arr)), 4),
    }
