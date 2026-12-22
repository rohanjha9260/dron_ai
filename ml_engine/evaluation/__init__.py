"""Model evaluation and inference latency utilities."""

from ml_engine.evaluation.metrics import (
    benchmark_single_row_latency,
    evaluate_binary_classifier,
)

__all__ = ["benchmark_single_row_latency", "evaluate_binary_classifier"]
