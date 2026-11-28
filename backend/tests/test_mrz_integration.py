"""Backend integration tests for Phase 4 MRZ OCR & real card validation on document upload."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from ai.ocr.mrz import compute_mrz_check_digit, parse_mrz_lines
from ai.ocr.tesseract_mrz import MRZExtractionResult

_SYNTHETIC_FACE = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "person_a_1.jpg"


def _textured_back_png() -> bytes:
    rng = np.random.default_rng(42)
    img = rng.integers(140, 230, size=(300, 500, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def _blank_png() -> bytes:
    img = np.full((300, 500, 3), 240, dtype=np.uint8)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def _sample_mrz() -> MRZExtractionResult:
    doc = "987654321"
    doc_chk = compute_mrz_check_digit(doc)
    opt1 = "<" * 15
    l1 = f"IDDZA{doc}{doc_chk}{opt1}"
    dob = "920710"
    dob_chk = compute_mrz_check_digit(dob)
    exp = "310801"
    exp_chk = compute_mrz_check_digit(exp)
    opt2 = "<" * 11
    comp = compute_mrz_check_digit(doc + doc_chk + opt1 + dob + dob_chk + exp + exp_chk + opt2)
    l2 = f"{dob}{dob_chk}M{exp}{exp_chk}DZA{opt2}{comp}"
    l3 = "KHELIFI<<YACINE<<<<<<<<<<<<<<<"
    fields = parse_mrz_lines(f"{l1}\n{l2}\n{l3}")
    assert fields is not None
    return MRZExtractionResult(status="PARSED", detail="Extracted TD1 MRZ", fields=fields)


def test_invalid_front_card_rejected_422(client: TestClient) -> None:
    onb = client.post("/api/v1/auth/onboarding-session")
    assert onb.status_code == 201
    headers = {"Authorization": f"Bearer {onb.json()['access_token']}"}

    sess = client.post("/api/v1/kyc/sessions", json={}, headers=headers)
    sid = sess.json()["session_id"]

    bad = client.put(
        f"/api/v1/kyc/sessions/{sid}/documents/front?document_type=national_id",
        content=_blank_png(),
        headers={**headers, "Content-Type": "image/png"},
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "INVALID_DOCUMENT_CARD"


def test_national_id_back_upload_attaches_mrz_and_card_validation(client: TestClient, monkeypatch) -> None:
    onb = client.post("/api/v1/auth/onboarding-session")
    assert onb.status_code == 201
    headers = {"Authorization": f"Bearer {onb.json()['access_token']}"}

    sess = client.post("/api/v1/kyc/sessions", json={}, headers=headers)
    assert sess.status_code == 201
    sid = sess.json()["session_id"]

    r_front = client.put(
        f"/api/v1/kyc/sessions/{sid}/documents/front?document_type=national_id",
        content=_SYNTHETIC_FACE.read_bytes(),
        headers={**headers, "Content-Type": "image/jpeg"},
    )
    assert r_front.status_code == 200, r_front.text
    front_val = r_front.json()["document_metadata"]["card_validations"]["front"]
    assert len(front_val["portrait_bbox"]) == 4

    monkeypatch.setattr("app.services.kyc_service.extract_mrz_from_image", lambda path: _sample_mrz())

    r_back = client.put(
        f"/api/v1/kyc/sessions/{sid}/documents/back?document_type=national_id",
        content=_textured_back_png(),
        headers={**headers, "Content-Type": "image/png"},
    )
    assert r_back.status_code == 200, r_back.text
    body = r_back.json()
    assert body["state"] == "DOCUMENTS_SUBMITTED"
    mrz = body["document_metadata"]["mrz_data"]
    assert mrz["status"] == "PARSED"
    assert mrz["fields"]["surname"] == "KHELIFI"
    assert mrz["fields"]["given_names"] == "YACINE"
    assert mrz["fields"]["document_number"] == "987654321"
    assert mrz["fields"]["checksum_valid"] is True


def test_passport_upload_graceful_when_tesseract_unavailable(client: TestClient, monkeypatch) -> None:
    onb = client.post("/api/v1/auth/onboarding-session")
    assert onb.status_code == 201
    headers = {"Authorization": f"Bearer {onb.json()['access_token']}"}

    sess = client.post("/api/v1/kyc/sessions", json={}, headers=headers)
    assert sess.status_code == 201
    sid = sess.json()["session_id"]

    monkeypatch.setattr(
        "app.services.kyc_service.extract_mrz_from_image",
        lambda path: MRZExtractionResult(status="UNAVAILABLE", detail="Tesseract OCR binary not found on host."),
    )

    r_front = client.put(
        f"/api/v1/kyc/sessions/{sid}/documents/front?document_type=passport",
        content=_SYNTHETIC_FACE.read_bytes(),
        headers={**headers, "Content-Type": "image/jpeg"},
    )
    assert r_front.status_code == 200, r_front.text
    body = r_front.json()
    assert body["state"] == "DOCUMENTS_SUBMITTED"
    assert body["document_metadata"]["mrz_data"]["status"] == "UNAVAILABLE"
