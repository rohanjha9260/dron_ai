"""Integrity verification, path containment, and SHA-256 sidecar utilities for ML artifacts."""

import hashlib
import os
from pathlib import Path


class ChecksumNotFoundError(FileNotFoundError, ValueError):
    """Raised when a required `.sha256` checksum sidecar is missing."""


def compute_sha256(filepath: str) -> str:
    """Compute hex-encoded SHA-256 digest of ``filepath`` in chunks."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            hasher.update(chunk)
    return hasher.hexdigest()


def write_sha256_sidecar(filepath: str) -> str:
    """Write ``<filepath>.sha256`` for an artifact and return the hex digest."""
    abs_path = os.path.abspath(filepath)
    sha256_hash = compute_sha256(abs_path)
    with open(f"{abs_path}.sha256", "w", encoding="utf-8") as f:
        f.write(sha256_hash)
    return sha256_hash


def verify_file_integrity(
    artifact_path: str,
    *,
    allowed_dir: str | None = None,
    expected_hash: str | None = None,
    require_sidecar: bool = False,
) -> str:
    """
    Validate optional directory containment and fail-closed SHA-256 verification.

    Returns the resolved canonical path if verification passes.
    """
    resolved_path = os.path.realpath(os.path.abspath(artifact_path))

    if allowed_dir is not None:
        resolved_allowed = os.path.realpath(os.path.abspath(allowed_dir))
        if not Path(resolved_path).is_relative_to(Path(resolved_allowed)):
            raise ValueError(
                f"Security error: path {artifact_path} is outside allowed directory {allowed_dir}"
            )

    if not os.path.exists(resolved_path):
        raise FileNotFoundError(f"Artifact file not found at: {artifact_path}")

    computed_hash = compute_sha256(resolved_path)

    if expected_hash is not None and computed_hash.lower() != expected_hash.lower():
        raise ValueError(
            f"Integrity check failed for {artifact_path}: "
            f"expected {expected_hash}, got {computed_hash}"
        )

    if expected_hash is None or require_sidecar:
        checksum_path = f"{resolved_path}.sha256"
        if not os.path.exists(checksum_path):
            raise ChecksumNotFoundError(
                f"Integrity check failed: missing checksum sidecar file {checksum_path} "
                f"for {artifact_path}"
            )
        with open(checksum_path, "r", encoding="utf-8") as f:
            recorded_hash = f.read().strip()
        if not recorded_hash or computed_hash.lower() != recorded_hash.lower():
            raise ValueError(
                f"Integrity check failed for {artifact_path}: "
                f"recorded hash {recorded_hash} != {computed_hash}"
            )

    return resolved_path
