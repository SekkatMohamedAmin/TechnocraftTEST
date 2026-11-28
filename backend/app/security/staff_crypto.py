"""Password hashing (scrypt) and RFC 6238 TOTP utilities using Python stdlib."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time


def hash_password(password: str) -> str:
    """Hash a staff password using scrypt with a random 16-byte salt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode('ascii')}${base64.b64encode(dk).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a scrypt password hash."""
    try:
        scheme, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
    except Exception:
        return False
    actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=len(expected))
    return hmac.compare_digest(actual, expected)


def generate_totp_secret() -> str:
    """Generate a 160-bit base32-encoded TOTP secret."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def compute_totp(secret: str, for_time: float | None = None, step: int = 30, digits: int = 6) -> str:
    """Compute RFC 6238 HMAC-SHA1 TOTP code."""
    normalized = secret.strip().upper().replace(" ", "")
    padding = (-len(normalized)) % 8
    key = base64.b32decode(normalized + ("=" * padding))
    counter = int((time.time() if for_time is None else for_time) // step)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return f"{code_int:0{digits}d}"


def verify_totp(secret: str, code: str, window: int = 1, for_time: float | None = None) -> bool:
    """Verify a 6-digit TOTP code within ±window 30-second steps."""
    cleaned = code.strip()
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False
    now = time.time() if for_time is None else for_time
    for offset in range(-window, window + 1):
        candidate = compute_totp(secret, for_time=now + offset * 30)
        if hmac.compare_digest(cleaned, candidate):
            return True
    return False
