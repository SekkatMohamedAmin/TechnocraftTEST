"""Pinned model manifest, SHA-256 integrity verification, and runtime provenance."""

from __future__ import annotations

import hashlib
import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np


@dataclass(frozen=True)
class ModelSpec:
    filename: str
    role: str
    license: str
    size_bytes: int
    sha256: str
    commercial_cleared: bool


MODEL_MANIFEST: dict[str, ModelSpec] = {
    "yunet": ModelSpec(
        filename="face_detection_yunet_2023mar.onnx",
        role="face_detection",
        license="MIT",
        size_bytes=232_589,
        sha256="8F2383E4DD3CFBB4553EA8718107FC0423210DC964F9F4280604804ED2552FA4",
        commercial_cleared=True,
    ),
    "sface": ModelSpec(
        filename="face_recognition_sface_2021dec.onnx",
        role="face_recognition",
        license="Apache-2.0",
        size_bytes=38_696_353,
        sha256="0BA9FBFA01B5270C96627C4EF784DA859931E02F04419C829E83484087C34E79",
        commercial_cleared=True,
    ),
    "minifasnet_v2": ModelSpec(
        filename="MiniFASNetV2.onnx",
        role="passive_pad",
        license="Apache-2.0 code; undocumented weight provenance (demo-only DEC-018)",
        size_bytes=1_743_581,
        sha256="B32929ADC2D9C34B9486F8C4C7BC97C1B69BC0EA9BEFEFC380E4FAAE4E463907",
        commercial_cleared=False,
    ),
    "minifasnet_v1se": ModelSpec(
        filename="MiniFASNetV1SE.onnx",
        role="passive_pad",
        license="Apache-2.0 code; undocumented weight provenance (demo-only DEC-018)",
        size_bytes=1_742_335,
        sha256="EBAB7F90C7833FBCCD46D3A555410E78D969DB5438E169B6524BE444862B3676",
        commercial_cleared=False,
    ),
}


def sha256_file(path: Path) -> str:
    """Compute uppercase SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def verify_model_integrity(
    model_dir: str | Path,
    *,
    require_pad: bool = False,
    strict: bool = False,
) -> dict[str, Any]:
    """Verify pinned ONNX model sizes and SHA-256 digests in ``model_dir``."""
    root = Path(model_dir)
    models_out: dict[str, dict[str, Any]] = {}
    errors: list[str] = []

    for key, spec in MODEL_MANIFEST.items():
        if spec.role == "passive_pad" and not require_pad:
            path = root / spec.filename
            if not path.is_file():
                models_out[key] = {"filename": spec.filename, "present": False, "verified": False}
                continue
        path = root / spec.filename
        if not path.is_file():
            msg = f"Missing model file: {path}"
            errors.append(msg)
            models_out[key] = {"filename": spec.filename, "present": False, "verified": False, "error": msg}
            continue

        actual_size = path.stat().st_size
        actual_sha = sha256_file(path)
        size_ok = actual_size == spec.size_bytes
        sha_ok = actual_sha == spec.sha256
        verified = size_ok and sha_ok
        if not verified:
            errors.append(
                f"Integrity mismatch for {spec.filename}: size={actual_size}/{spec.size_bytes}, sha256={actual_sha}/{spec.sha256}"
            )
        models_out[key] = {
            "filename": spec.filename,
            "present": True,
            "verified": verified,
            "size_bytes": actual_size,
            "sha256": actual_sha,
            "license": spec.license,
            "commercial_cleared": spec.commercial_cleared,
        }

    if strict and errors:
        raise RuntimeError("; ".join(errors))

    return {
        "verified": len(errors) == 0,
        "errors": errors,
        "models": models_out,
    }


def capture_reproducibility_metadata(
    model_dir: Optional[str | Path] = None,
    *,
    pad_enabled: bool = True,
    deterministic_cpu: bool = False,
    integrity: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Capture runtime environment and verified model provenance."""
    info = integrity
    if info is None and model_dir is not None:
        info = verify_model_integrity(model_dir, require_pad=pad_enabled, strict=False)
    return {
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "opencv_version": cv2.__version__,
        "numpy_version": np.__version__,
        "opencv_threads": cv2.getNumThreads(),
        "deterministic_cpu": deterministic_cpu,
        "models_verified": bool(info["verified"]) if info else False,
        "models": info["models"] if info else {},
    }
