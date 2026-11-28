"""Tesseract 5 MRZ OCR adapter with OpenCV preprocessing (Phase 4, DEC-020)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Literal, Optional

import cv2
import numpy as np

from ai.ocr.mrz import MRZFields, parse_mrz_lines


@dataclass(frozen=True)
class MRZExtractionResult:
    status: Literal["PARSED", "NOT_FOUND", "UNAVAILABLE", "ERROR"]
    detail: str
    fields: Optional[MRZFields] = None

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "detail": self.detail,
            "fields": self.fields.to_dict() if self.fields is not None else None,
        }


def find_tesseract_cmd() -> Optional[str]:
    """Locate the Tesseract 5 binary from env, PATH, or standard Windows install path."""
    env_cmd = os.environ.get("BEA_TESSERACT_CMD", "").strip()
    if env_cmd and Path(env_cmd).is_file():
        return env_cmd
    on_path = shutil.which("tesseract")
    if on_path:
        return on_path
    win_default = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if win_default.is_file():
        return str(win_default)
    return None


def _preprocess_variants(image: np.ndarray, *, bottom_fraction: float) -> list[np.ndarray]:
    h, w = image.shape[:2]
    y0 = max(0, int(h * (1.0 - bottom_fraction)))
    roi = image[y0:h, 0:w]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) if roi.ndim == 3 else roi
    if gray.shape[1] < 1200:
        scale = max(2, int(round(1400 / max(1, gray.shape[1]))))
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    blur = cv2.GaussianBlur(clahe, (3, 3), 0)
    _, otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    adaptive = cv2.adaptiveThreshold(
        blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
    )
    return [adaptive, otsu, clahe]


def _run_tesseract(cmd: str, image: np.ndarray, timeout_seconds: float = 10.0) -> str:
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        if not cv2.imwrite(str(tmp_path), image):
            raise RuntimeError("Failed to encode preprocessed MRZ band.")
        proc = subprocess.run(
            [
                cmd,
                str(tmp_path),
                "stdout",
                "--psm",
                "6",
                "-l",
                "eng",
                "-c",
                "tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<",
            ],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or f"Tesseract exited with code {proc.returncode}")
        return proc.stdout
    finally:
        tmp_path.unlink(missing_ok=True)


def extract_mrz_from_image(image_path: str | Path) -> MRZExtractionResult:
    """Extract and validate TD1/TD3 MRZ fields from a document image using Tesseract 5."""
    cmd = find_tesseract_cmd()
    if cmd is None:
        return MRZExtractionResult(
            status="UNAVAILABLE",
            detail="Tesseract OCR binary not found on host.",
        )

    image = cv2.imread(str(image_path))
    if image is None or image.size == 0:
        return MRZExtractionResult(
            status="ERROR",
            detail="Unable to decode document image for MRZ OCR.",
        )

    best_partial: Optional[MRZFields] = None
    for fraction in (0.45, 0.65, 1.0):
        for band in _preprocess_variants(image, bottom_fraction=fraction):
            try:
                text = _run_tesseract(cmd, band)
            except Exception as exc:
                return MRZExtractionResult(status="ERROR", detail=f"Tesseract OCR failed: {exc}")
            parsed = parse_mrz_lines(text)
            if parsed is not None:
                if parsed.checksum_valid:
                    return MRZExtractionResult(
                        status="PARSED",
                        detail=f"Extracted {parsed.format} MRZ with valid ICAO 9303 check digits.",
                        fields=parsed,
                    )
                best_partial = best_partial or parsed

    if best_partial is not None:
        return MRZExtractionResult(
            status="PARSED",
            detail=f"Extracted {best_partial.format} MRZ with check-digit mismatch (needs review).",
            fields=best_partial,
        )
    return MRZExtractionResult(status="NOT_FOUND", detail="No valid TD1/TD3 MRZ block detected.")
