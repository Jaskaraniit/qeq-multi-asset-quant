"""A file that Windows refuses for a moment is tried again, within a limit (P2-I10)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from qeq.core.errors import StorageError
from qeq.infra.store import files


def refusing(times: int) -> tuple[Callable[[], str], list[int]]:
    """An action that another program blocks for its first ``times`` calls."""
    calls: list[int] = []

    def action() -> str:
        calls.append(1)
        if len(calls) <= times:
            raise PermissionError(13, "in use")
        return "done"

    return action, calls


def test_a_short_refusal_is_waited_for(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(files, "WAITS", (0.0, 0.0, 0.0))
    action, calls = refusing(3)
    assert files.patiently(action) == "done"
    assert len(calls) == 4


def test_a_lasting_refusal_is_raised(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(files, "WAITS", (0.0, 0.0))
    action, calls = refusing(99)
    with pytest.raises(PermissionError):
        files.patiently(action)
    assert len(calls) == 3


def test_other_errors_are_not_repeated(monkeypatch: pytest.MonkeyPatch) -> None:
    """A name that is taken is an answer, not a disturbance."""
    monkeypatch.setattr(files, "WAITS", (0.0, 0.0))
    calls: list[int] = []

    def taken() -> None:
        calls.append(1)
        raise FileExistsError

    with pytest.raises(FileExistsError):
        files.patiently(taken)
    assert len(calls) == 1


def test_a_store_that_stays_blocked_reports_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files, "WAITS", (0.0,))
    action, _ = refusing(99)
    monkeypatch.setattr(files, "publish", lambda source, final: files.patiently(action))
    with pytest.raises(StorageError):
        files.write_new(tmp_path / "a.bin", b"x")
    assert not (tmp_path / "a.bin").exists()
