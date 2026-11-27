"""Server-controlled fixture registry preventing arbitrary filesystem access.

Clients pass logical fixture identifiers (e.g., 'person_a_1'), never raw paths.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Mapping, Optional

from ai.detection.face_detector import load_image
import numpy as np

DEFAULT_ALLOWED_FIXTURES: dict[str, str] = {
    "person_a_1": "person_a_1.jpg",
    "person_a_2": "person_a_2.jpg",
    "person_b_1": "person_b_1.jpg",
}

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}


class FixtureError(Exception):
    """Safe error without exposing internal filesystem paths."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class FixtureRegistry:
    """Maps allowlisted fixture IDs to validated images inside an approved directory."""

    def __init__(
        self,
        base_dir: Path,
        allowed_map: Optional[Mapping[str, str]] = None,
        max_bytes: int = 10 * 1024 * 1024,
    ) -> None:
        self.base_dir = base_dir.resolve()
        self.allowed_map = dict(allowed_map if allowed_map is not None else DEFAULT_ALLOWED_FIXTURES)
        self.max_bytes = max_bytes

    def load_fixture_image(self, fixture_id: str) -> np.ndarray:
        """Resolve an allowlisted fixture ID and decode it safely."""
        if not _SAFE_ID_RE.match(fixture_id):
            raise FixtureError("UNSUPPORTED_FIXTURE_ID", "Invalid fixture identifier format.")

        rel_name = self.allowed_map.get(fixture_id)
        if rel_name is None:
            raise FixtureError("UNSUPPORTED_FIXTURE_ID", f"Unsupported fixture identifier '{fixture_id}'.")

        candidate = (self.base_dir / rel_name).resolve()
        try:
            candidate.relative_to(self.base_dir)
        except ValueError as exc:
            raise FixtureError("UNSUPPORTED_FIXTURE_ID", "Fixture path outside approved directory.") from exc

        if candidate.suffix.lower() not in _ALLOWED_EXTENSIONS:
            raise FixtureError("UNSUPPORTED_FORMAT", "Unsupported image format.")

        if not candidate.is_file():
            raise FixtureError("MISSING_FIXTURE", f"Fixture '{fixture_id}' is not available.")

        size = candidate.stat().st_size
        if size <= 0 or size > self.max_bytes:
            raise FixtureError("INVALID_FIXTURE_SIZE", f"Fixture '{fixture_id}' exceeds size limits or is empty.")

        image, err = load_image(candidate)
        if image is None:
            raise FixtureError("INVALID_IMAGE", f"Fixture '{fixture_id}' could not be decoded ({err}).")

        return image
