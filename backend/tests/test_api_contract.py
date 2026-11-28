"""Lightweight automated verification that FastAPI OpenAPI matches docs/API_CONTRACT.md."""

from __future__ import annotations

from pathlib import Path

from app.main import app
from app.models.kyc_session import KYCState
from app.schemas.kyc import VerificationOutcomeResponse

_REPO_ROOT = Path(__file__).resolve().parents[2]


def test_openapi_routes_match_documented_contract() -> None:
    spec = app.openapi()
    actual_routes = {
        (method.upper(), path)
        for path, methods in spec["paths"].items()
        for method in methods.keys()
        if method.lower() in {"get", "post", "put", "patch", "delete"}
    }

    expected_routes = {
        ("GET", "/health"),
        ("POST", "/api/v1/auth/dev-login"),
        ("POST", "/api/v1/auth/onboarding-session"),
        ("POST", "/api/v1/auth/login/challenge"),
        ("PUT", "/api/v1/auth/login/{login_verification_id}/video"),
        ("POST", "/api/v1/auth/login/{login_verification_id}/guide"),
        ("POST", "/api/v1/auth/login/verify"),
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/kyc/sessions"),
        ("GET", "/api/v1/kyc/sessions/{session_id}"),
        ("POST", "/api/v1/kyc/sessions/{session_id}/documents"),
        ("POST", "/api/v1/kyc/sessions/{session_id}/captures"),
        ("POST", "/api/v1/kyc/sessions/{session_id}/liveness/challenge"),
        ("PUT", "/api/v1/kyc/sessions/{session_id}/liveness/video"),
        ("POST", "/api/v1/kyc/sessions/{session_id}/liveness/guide"),
        ("POST", "/api/v1/kyc/sessions/{session_id}/biometric/verify"),
        ("POST", "/api/v1/kyc/sessions/{session_id}/submit"),
        ("PUT", "/api/v1/kyc/sessions/{session_id}/documents/{side}"),
        ("GET", "/api/v1/wallet"),
        ("GET", "/api/v1/wallet/transactions"),
        ("GET", "/api/v1/wallet/qr"),
        ("POST", "/api/v1/transactions/intents"),
        ("GET", "/api/v1/transactions/intents/{intent_id}"),
        ("POST", "/api/v1/transactions/intents/{intent_id}/cancel"),
        ("POST", "/api/v1/transactions/intents/{intent_id}/face-verification"),
        ("POST", "/api/v1/transactions/intents/{intent_id}/otp"),
        ("POST", "/api/v1/transactions/intents/{intent_id}/confirm"),
        ("GET", "/api/v1/transactions/{transaction_id}/receipt"),
        ("GET", "/api/v1/staff/dashboard"),
        ("GET", "/api/v1/staff/accounts"),
        ("GET", "/api/v1/staff/accounts/{user_id}"),
        ("GET", "/api/v1/staff/transactions"),
        ("GET", "/api/v1/staff/transactions/attempts"),
        ("GET", "/api/v1/staff/transactions/{transaction_id}"),
        ("GET", "/api/v1/staff/evidence"),
        ("GET", "/api/v1/staff/evidence/{evidence_id}"),
        ("GET", "/api/v1/payments"),
        ("POST", "/api/v1/payments/authorize"),
        ("POST", "/api/v1/payments/verifications"),
        ("PUT", "/api/v1/payments/verifications/{verification_id}/video"),
        ("POST", "/api/v1/payments/verifications/{verification_id}/guide"),
        ("GET", "/api/v1/biometric/enrollment"),
        ("POST", "/api/v1/staff/login"),
        ("GET", "/api/v1/staff/me"),
        ("GET", "/api/v1/staff/kyc/queue"),
        ("GET", "/api/v1/staff/kyc/queue/stream"),
        ("GET", "/api/v1/staff/kyc/sessions/{session_id}"),
        ("POST", "/api/v1/staff/kyc/sessions/{session_id}/decision"),
        ("GET", "/api/v1/staff/audit/events"),
        ("POST", "/api/v1/staff/users/{user_id}/unlock"),
        ("GET", "/api/v1/staff/agents"),
        ("POST", "/api/v1/staff/agents"),
        ("PATCH", "/api/v1/staff/agents/{staff_id}"),
        ("GET", "/api/v1/staff/logins"),
        ("GET", "/api/v1/staff/telemetry/summary"),
        ("GET", "/api/v1/staff/telemetry/stream"),
    }
    assert actual_routes == expected_routes

    contract_text = (_REPO_ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    for _, path in expected_routes:
        assert path in contract_text


def test_strict_request_and_response_schemas_match_contract() -> None:
    schemas = app.openapi()["components"]["schemas"]

    strict_request_fields = {
        "DevLoginRequest": ({"user_id"}, {"user_id"}),
        "LoginChallengeRequest": ({"identifier"}, {"identifier"}),
        "LoginVerifyRequest": ({"login_verification_id"}, {"login_verification_id"}),
        "CreateSessionRequest": ({"applicant_ref"}, set()),
        "SubmitDocumentsRequest": (
            {"document_type", "front_fixture_ref", "back_fixture_ref", "document_country"},
            {"document_type", "front_fixture_ref", "back_fixture_ref"},
        ),
        "SubmitCapturesRequest": (
            {"selfie_with_id_ref", "live_video_ref", "video_duration_seconds", "capture_source"},
            {"selfie_with_id_ref", "live_video_ref", "video_duration_seconds"},
        ),
        "SubmitDossierRequest": ({"personal_information"}, set()),
        "PaymentAuthorizeRequest": (
            {"amount", "currency", "recipient_reference", "verification_session_id"},
            {"amount", "currency", "recipient_reference", "verification_session_id"},
        ),
        "StaffLoginRequest": (
            {"username", "password", "totp_code"},
            {"username", "password", "totp_code"},
        ),
        "StaffDecisionRequest": (
            {"decision", "note"},
            {"decision", "note"},
        ),
        "CreateStaffAgentRequest": (
            {"username", "password", "role", "department", "wilaya_scope", "clearance_level", "permissions"},
            {"username", "password"},
        ),
        "UpdateStaffAgentRequest": (
            {"role", "department", "wilaya_scope", "clearance_level", "permissions", "active"},
            set(),
        ),
    }

    for name, (expected_props, expected_required) in strict_request_fields.items():
        schema = schemas[name]
        assert schema.get("additionalProperties") is False, f"{name} must forbid extra fields"
        assert set(schema["properties"].keys()) == expected_props
        assert set(schema.get("required", [])) == expected_required

    assert set(schemas["TokenResponse"]["properties"].keys()) == {
        "access_token",
        "token_type",
        "expires_in",
        "user_id",
        "customer_number",
    }
    assert set(schemas["WalletResponse"]["properties"].keys()) == {"currency", "balance", "status"}
    assert set(schemas["PaymentAuthorizeResponse"]["properties"].keys()) == {
        "payment_id",
        "status",
        "reason",
        "amount",
        "currency",
        "recipient_reference",
        "authorized_at",
    }
    assert set(schemas["KYCSessionResponse"]["properties"].keys()) == {
        "session_id",
        "owner_user_id",
        "state",
        "applicant_ref",
        "created_at",
        "updated_at",
        "expires_at",
        "permitted_next_actions",
        "document_metadata",
        "capture_metadata",
        "verification_result",
        "dossier_id",
    }
    outcome_schema = VerificationOutcomeResponse.model_json_schema()
    assert set(outcome_schema["properties"].keys()) == {
        "verification_id",
        "overall_status",
        "face_detection",
        "image_quality",
        "identity_similarity",
        "passive_anti_spoofing",
        "temporal_liveness",
        "reason",
        "ai_latency_ms",
        "executed_at",
    }
    assert {s.value for s in KYCState} == {
        "CREATED",
        "DOCUMENTS_SUBMITTED",
        "VERIFYING",
        "BIOMETRIC_PENDING",
        "BIOMETRIC_APPROVED",
        "BIOMETRIC_REJECTED",
        "MANUAL_REVIEW",
        "SUBMITTED",
        "EXPIRED",
    }


def test_cors_preflight_allows_dev_login_options(client) -> None:
    res = client.options(
        "/api/v1/auth/dev-login",
        headers={
            "Origin": "http://10.80.214.27:57669",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,authorization",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "*"
