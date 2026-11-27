"""Private, bounded storage for uploaded liveness videos.

Media is written only under `Settings.biometric_storage_dir`, with server-generated
file names, a hard byte cap enforced while streaming, a content-type allowlist and a
container-signature check. Files are temporary: callers delete them after verification.
Raw media paths are never returned to clients.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import MediaValidationError

logger = logging.getLogger(__name__)

# Content type -> stored extension. AVI is accepted for synthetic test fixtures (MJPG).
ALLOWED_VIDEO_TYPES: dict[str, str] = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
    "video/x-msvideo": ".avi",
}

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SIGNATURE_BYTES = 12


@dataclass(frozen=True)
class StoredMedia:
    storage_key: str  # "<session_id>/<uuid>.<ext>", relative to the storage root
    path: Path
    size_bytes: int
    content_type: str


def normalize_content_type(raw: str | None) -> str:
    return (raw or "").split(";", 1)[0].strip().lower()


def _signature_matches(head: bytes, content_type: str) -> bool:
    if content_type in ("video/mp4", "video/quicktime"):
        return len(head) >= 8 and head[4:8] == b"ftyp"
    if content_type == "video/webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    if content_type == "video/x-msvideo":
        return len(head) >= 12 and head[0:4] == b"RIFF" and head[8:12] == b"AVI "
    return False


def resolve_storage_key(storage_root: Path, storage_key: str) -> Path:
    """Resolve a stored key to a path, refusing anything outside the storage root."""
    parts = storage_key.split("/")
    if len(parts) != 2 or not _SAFE_SEGMENT_RE.match(parts[0]):
        raise MediaValidationError("INVALID_STORAGE_KEY", "Invalid media storage key.", 500)
    stem, dot, ext = parts[1].partition(".")
    if not dot or not _SAFE_SEGMENT_RE.match(stem) or f".{ext}" not in ALLOWED_VIDEO_TYPES.values():
        raise MediaValidationError("INVALID_STORAGE_KEY", "Invalid media storage key.", 500)
    root = storage_root.resolve()
    candidate = (root / parts[0] / parts[1]).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise MediaValidationError("INVALID_STORAGE_KEY", "Invalid media storage key.", 500) from exc
    return candidate


async def store_video_stream(
    chunks: AsyncIterator[bytes],
    *,
    storage_root: Path,
    session_id: str,
    content_type: str,
    max_bytes: int,
    declared_length: int | None = None,
) -> StoredMedia:
    """Stream an upload body to private storage, enforcing type, signature and size limits."""
    if content_type not in ALLOWED_VIDEO_TYPES:
        raise MediaValidationError(
            "UNSUPPORTED_MEDIA_TYPE",
            f"Unsupported video content type. Accepted: {', '.join(sorted(ALLOWED_VIDEO_TYPES))}.",
            415,
        )
    if not _SAFE_SEGMENT_RE.match(session_id):
        raise MediaValidationError("INVALID_SESSION_ID", "Invalid session identifier.", 400)
    if declared_length is not None and declared_length > max_bytes:
        raise MediaValidationError("MEDIA_TOO_LARGE", f"Video exceeds {max_bytes} bytes.", 413)

    storage_key = f"{session_id}/{uuid.uuid4().hex}{ALLOWED_VIDEO_TYPES[content_type]}"
    target = resolve_storage_key(storage_root, storage_key)
    target.parent.mkdir(parents=True, exist_ok=True)

    size = 0
    head = b""
    completed = False
    try:
        with target.open("xb") as fh:
            async for chunk in chunks:
                if not chunk:
                    continue
                size += len(chunk)
                if size > max_bytes:
                    raise MediaValidationError("MEDIA_TOO_LARGE", f"Video exceeds {max_bytes} bytes.", 413)
                if len(head) < _SIGNATURE_BYTES:
                    head = (head + chunk)[:_SIGNATURE_BYTES]
                fh.write(chunk)
        if size == 0:
            raise MediaValidationError("EMPTY_MEDIA", "Uploaded video is empty.", 422)
        if not _signature_matches(head, content_type):
            raise MediaValidationError(
                "MEDIA_SIGNATURE_MISMATCH", "Video content does not match the declared content type.", 422
            )
        completed = True
    finally:
        if not completed:
            delete_media(target)

    return StoredMedia(storage_key=storage_key, path=target, size_bytes=size, content_type=content_type)


def delete_media(path: Path) -> None:
    """Delete a temporary media file; failures are logged, never silently ignored."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Failed to delete temporary biometric media file")
