"""Unit tests for ICAO 9303 MRZ parsing and Tesseract 5 OCR adapter (Phase 4)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from ai.ocr.mrz import compute_mrz_check_digit, parse_mrz_lines
from ai.ocr.tesseract_mrz import extract_mrz_from_image


def _build_valid_td1() -> str:
    doc = "123456789"
    doc_chk = compute_mrz_check_digit(doc)
    opt1 = "<" * 15
    line1 = f"IDDZA{doc}{doc_chk}{opt1}"

    dob = "950315"
    dob_chk = compute_mrz_check_digit(dob)
    exp = "300520"
    exp_chk = compute_mrz_check_digit(exp)
    opt2 = "<" * 11
    comp = compute_mrz_check_digit(doc + doc_chk + opt1 + dob + dob_chk + exp + exp_chk + opt2)
    line2 = f"{dob}{dob_chk}M{exp}{exp_chk}DZA{opt2}{comp}"
    line3 = "BENALI<<KARIM<<<<<<<<<<<<<<<<<"
    assert len(line1) == 30 and len(line2) == 30 and len(line3) == 30
    return f"{line1}\n{line2}\n{line3}"


def _build_valid_td3() -> str:
    line1 = "P<DZABENALI<<AMINA<<<<<<<<<<<<<<<<<<<<<<<<<<"
    doc = "P12345678"
    doc_chk = compute_mrz_check_digit(doc)
    dob = "981104"
    dob_chk = compute_mrz_check_digit(dob)
    exp = "320101"
    exp_chk = compute_mrz_check_digit(exp)
    pers = "<" * 14
    pers_chk = compute_mrz_check_digit(pers)
    comp = compute_mrz_check_digit(doc + doc_chk + dob + dob_chk + exp + exp_chk + pers + pers_chk)
    line2 = f"{doc}{doc_chk}DZA{dob}{dob_chk}F{exp}{exp_chk}{pers}{pers_chk}{comp}"
    assert len(line1) == 44 and len(line2) == 44
    return f"{line1}\n{line2}"


def test_parse_valid_td1_algerian_id() -> None:
    parsed = parse_mrz_lines(_build_valid_td1())
    assert parsed is not None
    assert parsed.format == "TD1"
    assert parsed.issuing_country == "DZA"
    assert parsed.document_number == "123456789"
    assert parsed.surname == "BENALI"
    assert parsed.given_names == "KARIM"
    assert parsed.date_of_birth == "1995-03-15"
    assert parsed.expiry_date == "2030-05-20"
    assert parsed.sex == "M"
    assert parsed.checksum_valid is True


def test_parse_valid_td3_passport() -> None:
    parsed = parse_mrz_lines(_build_valid_td3())
    assert parsed is not None
    assert parsed.format == "TD3"
    assert parsed.issuing_country == "DZA"
    assert parsed.document_number == "P12345678"
    assert parsed.surname == "BENALI"
    assert parsed.given_names == "AMINA"
    assert parsed.date_of_birth == "1998-11-04"
    assert parsed.expiry_date == "2032-01-01"
    assert parsed.sex == "F"
    assert parsed.checksum_valid is True


def test_parse_detects_check_digit_mismatch() -> None:
    corrupted = _build_valid_td1().replace("123456789", "123456780")
    parsed = parse_mrz_lines(corrupted)
    assert parsed is not None
    assert parsed.checksum_valid is False


def test_extract_mrz_unavailable_without_tesseract(tmp_path: Path, monkeypatch) -> None:
    img_path = tmp_path / "id_back.png"
    cv2.imwrite(str(img_path), np.full((300, 500, 3), 255, dtype=np.uint8))
    monkeypatch.setattr("ai.ocr.tesseract_mrz.find_tesseract_cmd", lambda: None)

    result = extract_mrz_from_image(img_path)
    assert result.status == "UNAVAILABLE"
    assert result.fields is None


def test_extract_mrz_with_mocked_tesseract(tmp_path: Path, monkeypatch) -> None:
    img_path = tmp_path / "id_back.png"
    cv2.imwrite(str(img_path), np.full((300, 500, 3), 255, dtype=np.uint8))
    monkeypatch.setattr("ai.ocr.tesseract_mrz.find_tesseract_cmd", lambda: "tesseract")
    monkeypatch.setattr("ai.ocr.tesseract_mrz._run_tesseract", lambda cmd, band: _build_valid_td1())

    result = extract_mrz_from_image(img_path)
    assert result.status == "PARSED"
    assert result.fields is not None
    assert result.fields.checksum_valid is True
    assert result.fields.surname == "BENALI"
