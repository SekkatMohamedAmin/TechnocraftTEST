"""Private, bounded storage for uploaded biometric media (liveness videos, ID document images).

Media is written only under `Settings.biometric_storage_dir`, with server-generated
file names, a hard byte cap enforced while streaming, a content-type allowlist and a
container-signature check. Images additionally have their pixel dimensions checked
from the header before any decoder sees them. Files are temporary: callers delete
them after verification. Raw media paths are never returned to clients.
"""

from __future__ import annotations

import logging
import re
import struct
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

from app.core.errors import MediaValidationError

logger = logging.getLogger(__name__)

MediaKind = Literal["video", "image"]

# Content type -> stored extension. AVI is accepted for synthetic test fixtures (MJPG).
ALLOWED_VIDEO_TYPES: dict[str, str] = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
    "video/x-msvideo": ".avi",
}
ALLOWED_IMAGE_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
}
_ALLOWED_TYPES: dict[MediaKind, dict[str, str]] = {"video": ALLOWED_VIDEO_TYPES, "image": ALLOWED_IMAGE_TYPES}
_ALLOWED_EXTENSIONS = set(ALLOWED_VIDEO_TYPES.values()) | set(ALLOWED_IMAGE_TYPES.values())

MIN_IMAGE_SIDE_PX = 200
MAX_IMAGE_SIDE_PX = 8000
MAX_IMAGE_PIXELS = 16_000_000  # ~16 MP: bounds decode memory (~48 MB BGR)

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SIGNATURE_BYTES = 12


@dataclass(frozen=True)
class StoredMedia:
    storage_key: str  # "<owner_id>/<uuid>.<ext>", relative to the storage root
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
    if content_type == "image/jpeg":
        return head.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    return False


def image_dimensions(data: bytes, content_type: str) -> Optional[tuple[int, int]]:
    """Read (width, height) from a PNG IHDR or JPEG SOF header without decoding pixels."""
    if content_type == "image/png":
        if len(data) >= 24 and data[12:16] == b"IHDR":
            width, height = struct.unpack(">II", data[16:24])
            return int(width), int(height)
        return None
    if content_type == "image/jpeg":
        i = 2
        n = len(data)
        while i + 4 <= n:
            if data[i] != 0xFF:
                return None
            marker = data[i + 1]
            if marker == 0xFF:  # fill byte
                i += 1
                continue
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:  # standalone markers
                i += 2
                continue
            if marker == 0xD9:  # EOI before any frame header
                return None
            (seg_len,) = struct.unpack(">H", data[i + 2 : i + 4])
            if seg_len < 2:
                return None
            # SOF0..SOF15 except DHT (C4), JPG (C8), DAC (CC)
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                if i + 9 > n:
                    return None
                height, width = struct.unpack(">HH", data[i + 5 : i + 9])
                return int(width), int(height)
            i += 2 + seg_len
        return None
    return None


def resolve_storage_key(storage_root: Path, storage_key: str) -> Path:
    """Resolve a stored key to a path, refusing anything outside the storage root."""
    parts = storage_key.split("/")
    if len(parts) != 2 or not _SAFE_SEGMENT_RE.match(parts[0]):
        raise MediaValidationError("INVALID_STORAGE_KEY", "Invalid media storage key.", 500)
    stem, dot, ext = parts[1].partition(".")
    if not dot or not _SAFE_SEGMENT_RE.match(stem) or f".{ext}" not in _ALLOWED_EXTENSIONS:
        raise MediaValidationError("INVALID_STORAGE_KEY", "Invalid media storage key.", 500)
    root = storage_root.resolve()
    candidate = (root / parts[0] / parts[1]).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise MediaValidationError("INVALID_STORAGE_KEY", "Invalid media storage key.", 500) from exc
    return candidate


async def store_media_stream(
    chunks: AsyncIterator[bytes],
    *,
    kind: MediaKind,
    storage_root: Path,
    owner_id: str,
    content_type: str,
    max_bytes: int,
    declared_length: int | None = None,
) -> StoredMedia:
    """Stream an upload body to private storage, enforcing type, signature and size limits."""
    allowed = _ALLOWED_TYPES[kind]
    label = "Video" if kind == "video" else "Image"
    if content_type not in allowed:
        raise MediaValidationError(
            "UNSUPPORTED_MEDIA_TYPE",
            f"Unsupported {kind} content type. Accepted: {', '.join(sorted(allowed))}.",
            415,
        )
    if not _SAFE_SEGMENT_RE.match(owner_id):
        raise MediaValidationError("INVALID_SESSION_ID", "Invalid session identifier.", 400)
    if declared_length is not None and declared_length > max_bytes:
        raise MediaValidationError("MEDIA_TOO_LARGE", f"{label} exceeds {max_bytes} bytes.", 413)

    storage_key = f"{owner_id}/{uuid.uuid4().hex}{allowed[content_type]}"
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
                    raise MediaValidationError("MEDIA_TOO_LARGE", f"{label} exceeds {max_bytes} bytes.", 413)
                if len(head) < _SIGNATURE_BYTES:
                    head = (head + chunk)[:_SIGNATURE_BYTES]
                fh.write(chunk)
        if size == 0:
            raise MediaValidationError("EMPTY_MEDIA", f"Uploaded {kind} is empty.", 422)
        if not _signature_matches(head, content_type):
            raise MediaValidationError(
                "MEDIA_SIGNATURE_MISMATCH", f"{label} content does not match the declared content type.", 422
            )
        if kind == "image":
            dims = image_dimensions(target.read_bytes(), content_type)
            if dims is None:
                raise MediaValidationError("INVALID_IMAGE", "Image header could not be read.", 422)
            width, height = dims
            if not (MIN_IMAGE_SIDE_PX <= width <= MAX_IMAGE_SIDE_PX and MIN_IMAGE_SIDE_PX <= height <= MAX_IMAGE_SIDE_PX):
                raise MediaValidationError(
                    "INVALID_IMAGE",
                    f"Image must be between {MIN_IMAGE_SIDE_PX} and {MAX_IMAGE_SIDE_PX} px per side.",
                    422,
                )
            if width * height > MAX_IMAGE_PIXELS:
                raise MediaValidationError(
                    "INVALID_IMAGE", f"Image exceeds {MAX_IMAGE_PIXELS} pixels; send a smaller photo.", 422
                )
        completed = True
    finally:
        if not completed:
            delete_media(target)

    return StoredMedia(storage_key=storage_key, path=target, size_bytes=size, content_type=content_type)


async def store_video_stream(
    chunks: AsyncIterator[bytes],
    *,
    storage_root: Path,
    session_id: str,
    content_type: str,
    max_bytes: int,
    declared_length: int | None = None,
) -> StoredMedia:
    """Backward-compatible wrapper for liveness video uploads."""
    return await store_media_stream(
        chunks,
        kind="video",
        storage_root=storage_root,
        owner_id=session_id,
        content_type=content_type,
        max_bytes=max_bytes,
        declared_length=declared_length,
    )


def delete_media(path: Path) -> None:
    """Delete a temporary media file; failures are logged, never silently ignored."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Failed to delete temporary biometric media file")
