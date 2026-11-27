"""Explicit domain exceptions mapped to safe HTTP responses."""

from __future__ import annotations


class BackendError(Exception):
    """Base domain error."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class SessionNotFoundError(BackendError):
    def __init__(self, session_id: str) -> None:
        super().__init__("SESSION_NOT_FOUND", f"KYC session '{session_id}' not found.", 404)


class ForbiddenError(BackendError):
    def __init__(self, message: str = "Access to this KYC session is forbidden.") -> None:
        super().__init__("FORBIDDEN", message, 403)


class SessionExpiredError(BackendError):
    def __init__(self, session_id: str) -> None:
        super().__init__("SESSION_EXPIRED", f"KYC session '{session_id}' has expired.", 410)


class InvalidTransitionError(BackendError):
    def __init__(self, current_state: str, action: str, detail: str | None = None) -> None:
        msg = f"Action '{action}' is not permitted in state '{current_state}'."
        if detail:
            msg = f"{msg} {detail}"
        super().__init__("INVALID_STATE_TRANSITION", msg, 409)


class LivenessChallengeError(BackendError):
    """Challenge missing, expired, mismatched, already used, or attempts exhausted."""

    def __init__(self, code: str, message: str, status_code: int = 409) -> None:
        super().__init__(code, message, status_code)


class MediaValidationError(BackendError):
    """Uploaded media rejected (size, type, or content signature)."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(code, message, status_code)
