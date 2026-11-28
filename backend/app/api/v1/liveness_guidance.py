"""Shared HTTP & WebSocket live-guidance helpers for head-turn challenges (UX coaching only)."""

from __future__ import annotations

import base64
import json
from typing import Any, Literal

from fastapi import Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from app.ai.verification_adapter import VerificationAdapter
from app.core.config import Settings
from app.schemas.kyc import LiveGuidanceResponse
from app.security.jwt import decode_access_token_claims

MAX_GUIDANCE_FRAME_BYTES = 2 * 1024 * 1024
_VALID_STEPS: tuple[str, ...] = ("LEFT", "RIGHT", "CENTER")
_STEP_PREFIX = b"STEP:"


def normalize_target_step(raw: Any, default: str = "CENTER") -> Literal["LEFT", "RIGHT", "CENTER"]:
    value = str(raw).strip().upper()
    if value in _VALID_STEPS:
        return value  # type: ignore[return-value]
    return default if default in _VALID_STEPS else "CENTER"  # type: ignore[return-value]


def extract_ws_bearer_token(websocket: WebSocket, query_token: str | None) -> str:
    if query_token and query_token.strip():
        return query_token.strip()
    auth_header = websocket.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return ""


async def require_ws_account_user_id(websocket: WebSocket, query_token: str | None, cfg: Settings) -> str | None:
    """Validate customer/onboarding JWT for guidance WebSocket, closing with 4401/4403 on failure."""
    raw_token = extract_ws_bearer_token(websocket, query_token)
    if not raw_token:
        await websocket.close(code=4401)
        return None
    try:
        user_id, token_use = decode_access_token_claims(raw_token, cfg=cfg)
        if token_use == "staff":
            await websocket.close(code=4403)
            return None
        return user_id
    except Exception:
        await websocket.close(code=4403)
        return None


async def evaluate_guidance_http(
    request: Request,
    target_step: str,
    adapter: VerificationAdapter,
) -> LiveGuidanceResponse:
    raw = await request.body()
    if len(raw) > MAX_GUIDANCE_FRAME_BYTES:
        raw = b""
    return await run_in_threadpool(adapter.guide_liveness_frame, raw, normalize_target_step(target_step))


def _unpack_binary_frame(payload: bytes, fallback_step: str) -> tuple[str, bytes]:
    if payload.startswith(_STEP_PREFIX):
        nl = payload.find(b"\n", len(_STEP_PREFIX), len(_STEP_PREFIX) + 16)
        if nl != -1:
            header_step = payload[len(_STEP_PREFIX) : nl].decode("ascii", errors="ignore")
            return normalize_target_step(header_step, default=fallback_step), payload[nl + 1 :]
    return fallback_step, payload


async def stream_guidance_websocket(websocket: WebSocket, initial_step: str = "CENTER") -> None:
    """Run the WebSocket loop accepting binary (`STEP:<step>\\n<bytes>` or raw) and JSON frames."""
    adapter: VerificationAdapter = websocket.app.state.verification_adapter
    await websocket.accept()
    current_step = normalize_target_step(initial_step)
    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            raw_bytes = b""
            frame_step = current_step
            has_image = False

            if msg.get("bytes") is not None:
                frame_step, raw_bytes = _unpack_binary_frame(msg["bytes"], current_step)
                current_step = frame_step
                has_image = True
            elif msg.get("text") is not None:
                try:
                    data = json.loads(msg["text"])
                    if isinstance(data, dict):
                        if "target_step" in data:
                            current_step = normalize_target_step(data["target_step"], default=current_step)
                        frame_step = current_step
                        b64 = data.get("image_base64")
                        if isinstance(b64, str) and b64:
                            raw_bytes = base64.b64decode(b64)
                            has_image = True
                except Exception:
                    raw_bytes = b""
                    has_image = True

            if not has_image:
                continue
            if len(raw_bytes) > MAX_GUIDANCE_FRAME_BYTES:
                raw_bytes = b""
            res = await run_in_threadpool(adapter.guide_liveness_frame, raw_bytes, frame_step)
            await websocket.send_json(res.model_dump())
    except WebSocketDisconnect:
        pass
