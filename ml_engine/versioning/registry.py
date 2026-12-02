"""Artifact version manifest and Phase 5 MLflow tracking compatibility hooks."""

import os
from dataclasses import asdict, dataclass
from typing import Any

from ml_engine.artifacts.integrity import compute_sha256


@dataclass(slots=True)
class ModelArtifactMetadata:
    """Version & checksum descriptor for a serialized model artifact."""

    name: str
    filename: str
    version: str
    exists: bool
    sha256: str | None
    sidecar_exists: bool


def get_model_manifest(model_dir: str) -> dict[str, dict[str, Any]]:
    """Inspect serialized model files and return version/checksum metadata."""
    specs = {
        "placement_xgboost": ("xgboost_placement.pkl", "xgboost-v1"),
        "feature_scaler": ("scaler.pkl", "scaler-v1"),
        "academic_marks_rf": ("marks_predictor.pkl", "rf-marks-v1"),
    }
    manifest: dict[str, dict[str, Any]] = {}
    for logical_name, (filename, version) in specs.items():
        path = os.path.join(model_dir, filename)
        sidecar = f"{path}.sha256"
        exists = os.path.exists(path)
        sha256_val = compute_sha256(path) if exists else None
        manifest[logical_name] = asdict(
            ModelArtifactMetadata(
                name=logical_name,
                filename=filename,
                version=version,
                exists=exists,
                sha256=sha256_val,
                sidecar_exists=os.path.exists(sidecar),
            )
        )
    return manifest
