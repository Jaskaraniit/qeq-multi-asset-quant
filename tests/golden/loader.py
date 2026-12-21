"""Loader for golden test cases (owner decisions P1-D10 and P1-D24, clarification 13).

A golden case is one UTF-8 JSON file under ``tests/golden/cases/<area>/``, named
``<id>.json``, holding one object with exactly these fields:

* ``id``: the file name's stem, e.g. ``S001-envelope-mixed``;
* ``description``: what the case checks;
* ``inputs`` and ``expected``: objects whose content each area defines;
* ``tolerance_tier``: ``"exact"`` (the only tier in Phase 1, QUANT §4.3);
* ``provenance``: where the expected value came from. Never the code under test;
* ``status``: ``"proposed"``, or ``"verified"`` together with ``verified_by`` and
  ``verified_on`` (``YYYY-MM-DD``), which are allowed only for verified cases.

Anything else (a missing or unknown field, an empty provenance, a duplicate key, or an
id that does not match the file name) is rejected with :class:`GoldenCaseError`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

GOLDEN_ROOT: Final = Path(__file__).resolve().parent
CASES_ROOT: Final = GOLDEN_ROOT / "cases"

_REQUIRED: Final = frozenset(
    {"id", "description", "inputs", "expected", "tolerance_tier", "provenance", "status"}
)
_VERIFICATION: Final = frozenset({"verified_by", "verified_on"})
_ID: Final = re.compile(r"[A-Z][0-9]{3}(?:-[a-z0-9]+)+", re.ASCII)
_DATE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
TOLERANCE_TIERS: Final = frozenset({"exact"})
STATUSES: Final = frozenset({"proposed", "verified"})


class GoldenCaseError(ValueError):
    """A golden case file does not follow the format."""


@dataclass(frozen=True, slots=True)
class GoldenCase:
    id: str
    description: str
    inputs: dict[str, object]
    expected: dict[str, object]
    tolerance_tier: str
    provenance: str
    status: str
    path: Path
    verified_by: str | None = None
    verified_on: date | None = None


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise GoldenCaseError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _text(raw: dict[str, object], name: str, where: str) -> str:
    value = raw[name]
    if not isinstance(value, str) or not value.strip():
        raise GoldenCaseError(f"{where}: {name} must be a non-empty string")
    return value


def _object(raw: dict[str, object], name: str, where: str) -> dict[str, object]:
    value = raw[name]
    if not isinstance(value, dict):
        raise GoldenCaseError(f"{where}: {name} must be an object")
    return value


def load_case(path: Path) -> GoldenCase:
    """Read and validate one case file."""
    where = path.name
    try:
        raw = json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    except UnicodeDecodeError as exc:
        raise GoldenCaseError(f"{where}: not UTF-8 (byte offset {exc.start})") from None
    except GoldenCaseError as exc:
        raise GoldenCaseError(f"{where}: {exc}") from None
    except ValueError as exc:
        raise GoldenCaseError(f"{where}: invalid JSON: {exc}") from None
    if not isinstance(raw, dict):
        raise GoldenCaseError(f"{where}: a case is a JSON object")

    keys = set(raw)
    missing = sorted(_REQUIRED - keys)
    if missing:
        raise GoldenCaseError(f"{where}: missing field(s) {missing}")
    unknown = sorted(keys - _REQUIRED - _VERIFICATION)
    if unknown:
        raise GoldenCaseError(f"{where}: unknown field(s) {unknown}")

    case_id = _text(raw, "id", where)
    if not _ID.fullmatch(case_id) or case_id != path.stem:
        raise GoldenCaseError(
            f"{where}: id {case_id!r} must look like 'S001-name' and match the file name"
        )
    provenance = _text(raw, "provenance", where)
    # Check the type before membership: an array or object is unhashable and would
    # otherwise escape as a raw TypeError.
    tier = raw["tolerance_tier"]
    if not isinstance(tier, str) or tier not in TOLERANCE_TIERS:
        raise GoldenCaseError(f"{where}: tolerance_tier must be one of {sorted(TOLERANCE_TIERS)}")
    status = raw["status"]
    if not isinstance(status, str) or status not in STATUSES:
        raise GoldenCaseError(f"{where}: status must be one of {sorted(STATUSES)}")

    verified_by: str | None = None
    verified_on: date | None = None
    present = keys & _VERIFICATION
    if status == "verified":
        if present != _VERIFICATION:
            raise GoldenCaseError(f"{where}: a verified case needs verified_by and verified_on")
        verified_by = _text(raw, "verified_by", where)
        when = raw["verified_on"]
        if not isinstance(when, str) or not _DATE.fullmatch(when):
            raise GoldenCaseError(f"{where}: verified_on must be YYYY-MM-DD")
        try:
            verified_on = date.fromisoformat(when)
        except ValueError:
            raise GoldenCaseError(f"{where}: verified_on is not a valid date") from None
    elif present:
        raise GoldenCaseError(f"{where}: verified_by/verified_on are only for verified cases")

    return GoldenCase(
        id=case_id,
        description=_text(raw, "description", where),
        inputs=_object(raw, "inputs", where),
        expected=_object(raw, "expected", where),
        tolerance_tier=str(tier),
        provenance=provenance,
        status=str(status),
        path=path,
        verified_by=verified_by,
        verified_on=verified_on,
    )


def load_cases(area: str, root: Path = CASES_ROOT) -> list[GoldenCase]:
    """All cases of ``area`` (``cases/<area>/*.json``), sorted by id. An area with no
    case is an error."""
    directory = root / area
    paths = sorted(directory.glob("*.json"))
    if not paths:
        raise GoldenCaseError(f"no golden cases in {directory}")
    # An id must equal its file name, so ids within an area are unique.
    return sorted((load_case(path) for path in paths), key=lambda case: case.id)
