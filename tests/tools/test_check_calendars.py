"""tools/check_calendars.py: 0 unexplained differences, and what makes it fail (P2-I04)."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import check_calendars as cc
import pytest


def test_every_difference_from_the_library_is_explained(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cc.main() == 0
    out = capsys.readouterr().out
    assert out.endswith("0 unexplained difference(s)\n")
    assert out.count("sessions, ") == 7


def _copy(tmp_path: Path) -> Path:
    venues = tmp_path / "venues"
    shutil.copytree(cc.VENUES, venues)
    return venues


def test_a_wrong_holiday_and_a_stale_explanation_fail(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    venues = _copy(tmp_path)
    seed = json.loads((venues / "xnys.json").read_text(encoding="utf-8"))
    seed["years"][0]["closed"].pop("2015-12-25")
    (venues / "xnys.json").write_text(json.dumps(seed), encoding="utf-8")
    explanations = json.loads((venues / cc.DIFFERENCES).read_text(encoding="utf-8"))
    explanations[0]["days"].append("2019-01-01")
    (venues / cc.DIFFERENCES).write_text(json.dumps(explanations), encoding="utf-8")
    assert cc.main(venues) == 1
    out = capsys.readouterr().out
    assert "unexplained: xnys 2015-12-25 session: QEQ True, library False" in out
    assert "names a day that does not differ" in out
    assert out.endswith("2 unexplained difference(s)\n")


def test_an_unreadable_file_is_an_error(tmp_path: Path) -> None:
    venues = _copy(tmp_path)
    (venues / "xnse.json").write_text("{}", encoding="utf-8")
    assert cc.main(venues) == 2
    assert cc.main(tmp_path / "nowhere") == 2


def test_other_times_are_differences() -> None:
    ours = cc.library_hours("XNYS", date(2026, 11, 23), date(2026, 11, 27))
    opens, _ = ours[date(2026, 11, 27)]
    changed = {**ours, date(2026, 11, 27): (opens, ours[date(2026, 11, 25)][1])}
    (found,) = cc.compare("xnys", changed, ours)
    assert (found.day, found.field) == (date(2026, 11, 27), "close")
