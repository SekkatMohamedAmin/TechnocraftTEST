"""Server-side ICAO 9303 MRZ parsing and Tesseract 5 OCR extraction (Phase 4, DEC-020)."""

from ai.ocr.mrz import MRZFields, compute_mrz_check_digit, parse_mrz_lines
from ai.ocr.tesseract_mrz import MRZExtractionResult, extract_mrz_from_image, find_tesseract_cmd

__all__ = [
    "MRZExtractionResult",
    "MRZFields",
    "compute_mrz_check_digit",
    "extract_mrz_from_image",
    "find_tesseract_cmd",
    "parse_mrz_lines",
]
