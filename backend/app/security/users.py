"""Development-only logical user directory behind a replaceable interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass(frozen=True)
class AuthenticatedUser:
    """Logical authenticated user identity (no real personal data)."""

    user_id: str
    token_use: str = "access"


class UserDirectory(Protocol):
    """Interface for user lookup (replaceable by DB-backed repository later)."""

    def get_user(self, user_id: str) -> Optional[AuthenticatedUser]:
        ...


class DevUserDirectory:
    """In-memory development-only user identities."""

    def __init__(self, allowed_user_ids: tuple[str, ...] = ("user_a", "user_b")) -> None:
        self._users = {uid: AuthenticatedUser(user_id=uid) for uid in allowed_user_ids}

    def get_user(self, user_id: str) -> Optional[AuthenticatedUser]:
        return self._users.get(user_id)
