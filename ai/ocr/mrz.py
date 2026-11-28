"""ICAO 9303 Machine Readable Zone (MRZ) parser and check-digit validator.

Supports TD1 (3 lines x 30 chars, e.g. Algerian biometric national ID back)
and TD3 (2 lines x 44 chars, e.g. biometric passport).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Literal, Optional

_WEIGHTS = (7, 3, 1)
_DIGIT_CONFUSIONS = str.maketrans({"O": "0", "Q": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "G": "6", "B": "8"})
_MRZ_LINE_RE = re.compile(r"^[A-Z0-9<]+$")


@dataclass(frozen=True)
class MRZFields:
    format: Literal["TD1", "TD3"]
    document_type: str
    issuing_country: str
    document_number: str
    surname: str
    given_names: str
    date_of_birth: Optional[str]
    sex: str
    expiry_date: Optional[str]
    nationality: str
    checksum_valid: bool
    raw_lines: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["raw_lines"] = list(self.raw_lines)
        return data


def _char_value(ch: str) -> int:
    if ch == "<":
        return 0
    if "0" <= ch <= "9":
        return ord(ch) - ord("0")
    if "A" <= ch <= "Z":
        return ord(ch) - ord("A") + 10
    raise ValueError(f"Invalid MRZ character: {ch!r}")


def compute_mrz_check_digit(field: str) -> str:
    """Compute ICAO 9303 mod-10 check digit with 7-3-1 weights."""
    total = sum(_char_value(ch) * _WEIGHTS[idx % 3] for idx, ch in enumerate(field))
    return str(total % 10)


def _normalize_digits(value: str) -> str:
    return value.translate(_DIGIT_CONFUSIONS)


def _format_yymmdd(yymmdd: str, *, is_expiry: bool) -> Optional[str]:
    norm = _normalize_digits(yymmdd)
    if len(norm) != 6 or not norm.isdigit():
        return None
    yy = int(norm[0:2])
    mm = int(norm[2:4])
    dd = int(norm[4:6])
    if not (1 <= mm <= 12 and 1 <= dd <= 31):
        return None
    if is_expiry:
        century = 2000 if yy <= 79 else 1900
    else:
        century = 1900 if yy >= 30 else 2000
    return f"{century + yy:04d}-{mm:02d}-{dd:02d}"


def _clean_name_parts(raw_names: str) -> tuple[str, str]:
    parts = raw_names.split("<<", 1)
    surname = parts[0].replace("<", " ").strip()
    given = parts[1].replace("<", " ").strip() if len(parts) > 1 else ""
    return " ".join(surname.split()), " ".join(given.split())


def _clean_line(line: str) -> str:
    return re.sub(r"[^A-Z0-9<]", "", line.upper().strip())


def _parse_td1(lines: list[str]) -> Optional[MRZFields]:
    if len(lines) != 3 or any(len(line) != 30 for line in lines):
        return None
    l1, l2, l3 = lines
    doc_type = l1[0:2].replace("<", "").strip()
    issuing_country = l1[2:5].replace("<", "").strip()
    doc_num_raw = l1[5:14]
    doc_num_chk = _normalize_digits(l1[14:15])
    opt1 = l1[15:30]

    dob_raw = _normalize_digits(l2[0:6])
    dob_chk = _normalize_digits(l2[6:7])
    sex = l2[7:8] if l2[7:8] in {"M", "F", "<"} else "X"
    if sex == "<":
        sex = "X"
    exp_raw = _normalize_digits(l2[8:14])
    exp_chk = _normalize_digits(l2[14:15])
    nationality = l2[15:18].replace("<", "").strip()
    opt2 = l2[18:29]
    composite_chk = _normalize_digits(l2[29:30])

    try:
        checks = [
            compute_mrz_check_digit(doc_num_raw) == doc_num_chk,
            compute_mrz_check_digit(dob_raw) == dob_chk,
            compute_mrz_check_digit(exp_raw) == exp_chk,
            compute_mrz_check_digit(doc_num_raw + doc_num_chk + opt1 + dob_raw + dob_chk + exp_raw + exp_chk + opt2)
            == composite_chk,
        ]
    except ValueError:
        return None

    surname, given_names = _clean_name_parts(l3)
    return MRZFields(
        format="TD1",
        document_type=doc_type,
        issuing_country=issuing_country,
        document_number=doc_num_raw.replace("<", "").strip(),
        surname=surname,
        given_names=given_names,
        date_of_birth=_format_yymmdd(dob_raw, is_expiry=False),
        sex=sex,
        expiry_date=_format_yymmdd(exp_raw, is_expiry=True),
        nationality=nationality,
        checksum_valid=all(checks),
        raw_lines=tuple(lines),
    )


def _parse_td3(lines: list[str]) -> Optional[MRZFields]:
    if len(lines) != 2 or any(len(line) != 44 for line in lines):
        return None
    l1, l2 = lines
    doc_type = l1[0:2].replace("<", "").strip()
    issuing_country = l1[2:5].replace("<", "").strip()
    surname, given_names = _clean_name_parts(l1[5:44])

    doc_num_raw = l2[0:9]
    doc_num_chk = _normalize_digits(l2[9:10])
    nationality = l2[10:13].replace("<", "").strip()
    dob_raw = _normalize_digits(l2[13:19])
    dob_chk = _normalize_digits(l2[19:20])
    sex = l2[20:21] if l2[20:21] in {"M", "F", "<"} else "X"
    if sex == "<":
        sex = "X"
    exp_raw = _normalize_digits(l2[21:27])
    exp_chk = _normalize_digits(l2[27:28])
    personal_num = l2[28:42]
    personal_chk = _normalize_digits(l2[42:43])
    composite_chk = _normalize_digits(l2[43:44])

    try:
        checks = [
            compute_mrz_check_digit(doc_num_raw) == doc_num_chk,
            compute_mrz_check_digit(dob_raw) == dob_chk,
            compute_mrz_check_digit(exp_raw) == exp_chk,
            compute_mrz_check_digit(
                doc_num_raw + doc_num_chk + dob_raw + dob_chk + exp_raw + exp_chk + personal_num + personal_chk
            )
            == composite_chk,
        ]
    except ValueError:
        return None

    return MRZFields(
        format="TD3",
        document_type=doc_type,
        issuing_country=issuing_country,
        document_number=doc_num_raw.replace("<", "").strip(),
        surname=surname,
        given_names=given_names,
        date_of_birth=_format_yymmdd(dob_raw, is_expiry=False),
        sex=sex,
        expiry_date=_format_yymmdd(exp_raw, is_expiry=True),
        nationality=nationality,
        checksum_valid=all(checks),
        raw_lines=tuple(lines),
    )


def _normalize_mrz_candidate(line: str, target_len: int) -> Optional[str]:
    if abs(len(line) - target_len) > 3:
        return None
    if len(line) < target_len:
        return line.ljust(target_len, "<")
    if len(line) > target_len:
        # Trim excess trailing filler/noise if present
        return line[:target_len]
    return line


def parse_mrz_lines(raw_text: str | list[str]) -> Optional[MRZFields]:
    """Parse candidate OCR text or lines into TD1 or TD3 MRZ fields."""
    candidates = raw_text.splitlines() if isinstance(raw_text, str) else list(raw_text)
    cleaned = [_clean_line(line) for line in candidates]
    cleaned = [line for line in cleaned if len(line) >= 26 and _MRZ_LINE_RE.match(line)]

    for i in range(max(0, len(cleaned) - 2)):
        window = cleaned[i : i + 3]
        norm_td1 = [_normalize_mrz_candidate(line, 30) for line in window]
        if all(x is not None for x in norm_td1) and any("<" in line for line in window):
            parsed = _parse_td1([x for x in norm_td1 if x is not None])
            if parsed is not None:
                return parsed

    for i in range(max(0, len(cleaned) - 1)):
        window = cleaned[i : i + 2]
        norm_td3 = [_normalize_mrz_candidate(line, 44) for line in window]
        if all(x is not None for x in norm_td3) and any("<" in line for line in window):
            parsed = _parse_td3([x for x in norm_td3 if x is not None])
            if parsed is not None:
                return parsed

    return None
