"""Artifact version manifest and Phase 5 MLflow tracking compatibility hooks."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ml_engine.artifacts.integrity import compute_sha256

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ModelArtifactMetadata:
    """Version & checksum descriptor for a serialized model artifact."""

    name: str
    filename: str
    version: str
    exists: bool
    sha256: str | None
    sidecar_exists: bool


@dataclass(slots=True)
class ModelRunRecord:
    """Recorded training/versioning lineage entry."""

    run_id: str
    model_name: str
    model_version: str
    feature_schema_version: str
    metrics: dict[str, float]
    params: dict[str, Any]
    artifact_sha256: str | None
    backend: str
    recorded_at: str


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


def log_training_run(
    *,
    model_name: str,
    model_version: str,
    feature_schema_version: str = "13d-v1",
    metrics: dict[str, float] | None = None,
    params: dict[str, Any] | None = None,
    artifact_path: str | None = None,
    lineage_path: str | None = None,
    tracking_uri: str | None = None,
) -> dict[str, Any]:
    """Record model training run to MLflow (when installed) and local JSON lineage."""
    clean_metrics = {
        str(k): float(v)
        for k, v in (metrics or {}).items()
        if isinstance(v, (int, float))
    }
    clean_params = dict(params or {})
    artifact_sha256 = (
        compute_sha256(artifact_path)
        if artifact_path and os.path.exists(artifact_path)
        else None
    )

    run_id = str(uuid.uuid4())
    backend = "local_registry"

    try:
        import mlflow  # type: ignore[import-not-found]

        if tracking_uri:
            mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment(f"dron_ai_{model_name}")
        with mlflow.start_run(run_name=model_version) as active_run:
            if active_run is not None and getattr(active_run, "info", None) is not None:
                run_id = str(active_run.info.run_id)
            mlflow.set_tag("model_name", model_name)
            mlflow.set_tag("model_version", model_version)
            mlflow.set_tag("feature_schema_version", feature_schema_version)
            if artifact_sha256:
                mlflow.set_tag("artifact_sha256", artifact_sha256)
            if clean_params:
                mlflow.log_params(clean_params)
            if clean_metrics:
                mlflow.log_metrics(clean_metrics)
        backend = "mlflow"
    except ImportError:
        logger.debug("mlflow not installed; recording lineage in local registry.")
    except Exception as exc:
        logger.warning("MLflow logging failed (%s); falling back to local registry.", exc)

    record = ModelRunRecord(
        run_id=run_id,
        model_name=model_name,
        model_version=model_version,
        feature_schema_version=feature_schema_version,
        metrics=clean_metrics,
        params=clean_params,
        artifact_sha256=artifact_sha256,
        backend=backend,
        recorded_at=datetime.now(UTC).isoformat(),
    )
    record_dict = asdict(record)

    if backend == "local_registry" and not lineage_path:
        if artifact_path:
            lineage_path = str(Path(artifact_path).resolve().parent / "mlflow_runs.json")
        else:
            lineage_path = str(
                Path(__file__).resolve().parents[1] / "saved_models" / "mlflow_runs.json"
            )

    if lineage_path:
        target = Path(lineage_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        existing: list[dict[str, Any]] = []
        if target.exists():
            try:
                loaded = json.loads(target.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    existing = loaded
            except json.JSONDecodeError:
                existing = []
        existing.append(record_dict)
        serialized = json.dumps(existing, indent=2)
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(target.parent),
                prefix=".mlflow_runs_",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = tmp_file.name
                tmp_file.write(serialized)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_path, target)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    return record_dict


def list_training_runs(lineage_path: str) -> list[dict[str, Any]]:
    """Read persisted training run lineage entries from `lineage_path`."""
    target = Path(lineage_path)
    if not target.exists():
        return []
    try:
        loaded = json.loads(target.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, list) else []
    except json.JSONDecodeError:
        return []
