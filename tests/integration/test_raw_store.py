"""Raw bytes are kept as received, once, and checked on reading (P2-I06; AC-P2-06)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from land_raw import payload
from pg_stores import fresh_store

from qeq.core.errors import (
    ConflictError,
    DataIntegrityError,
    DomainValidationError,
    NotFoundError,
    StorageError,
)
from qeq.core.time import FixedClock
from qeq.data.batches import BATCH_KINDS
from qeq.data.model.batch import TRANSITIONS, BatchState, RawPayload, batch_for
from qeq.data.ports import RawStore
from qeq.infra.db.facts import fact_problems
from qeq.infra.memory import MemoryStore
from qeq.infra.store import files
from qeq.infra.store.raw import FileRawStore
from qeq.schema_catalog import build_schema_registry

NOW = datetime(2026, 12, 22, 9, tzinfo=UTC)


@pytest.fixture
def store(tmp_path: Path) -> FileRawStore:
    return FileRawStore(tmp_path, build_schema_registry())


def test_bytes_come_back_unchanged(store: FileRawStore) -> None:
    port: RawStore = store
    sent = payload(b"\xef\xbb\xbfa,b\r\n1,2\r\n\x00\xff")
    raw = port.land(sent)
    assert raw.sha256 == sha256(sent.content).hexdigest()
    assert raw.size == len(sent.content)
    assert port.open(raw) == sent.content
    assert list(store.objects()) == [raw]


@settings(max_examples=25, deadline=None)
@given(st.binary(max_size=200))
def test_any_bytes_survive(tmp_path_factory: pytest.TempPathFactory, content: bytes) -> None:
    made = FileRawStore(tmp_path_factory.mktemp("raw"), build_schema_registry())
    assert made.open(made.land(payload(content))) == content


def test_the_same_bytes_are_stored_once(store: FileRawStore, tmp_path: Path) -> None:
    first = store.land(payload())
    later = replace(payload(), received_at=NOW + timedelta(days=90), original_name="again.csv")
    assert store.land(later) == first  # when QEQ first had the bytes stays on record
    assert sum(p.is_file() for p in tmp_path.rglob("*")) == 2
    other = store.land(replace(payload(), dataset_id="other-bars"))
    assert other.sha256 == first.sha256  # another dataset keeps its own copy
    assert len(list(store.objects())) == 2


def test_a_changed_or_missing_file_is_an_error(store: FileRawStore, tmp_path: Path) -> None:
    raw = store.land(payload())
    (path,) = tmp_path.rglob("*.bin")
    content = path.read_bytes()
    path.chmod(0o644)
    path.write_bytes(b"X" + content[1:])
    with pytest.raises(DataIntegrityError, match="changed on disk"):
        store.open(raw)
    with pytest.raises(DataIntegrityError, match="changed on disk"):
        store.land(payload())  # a second landing does not repair it silently
    path.unlink()
    with pytest.raises(DataIntegrityError, match="missing"):
        store.open(raw)


def test_metadata_of_another_file_are_an_error(store: FileRawStore, tmp_path: Path) -> None:
    store.land(payload(b"one"))
    (about,) = tmp_path.rglob("*.json")
    wrong = store.land(payload(b"two"))
    target = next(p for p in tmp_path.rglob("*.json") if p.stem == wrong.sha256)
    target.chmod(0o644)
    target.write_bytes(about.read_bytes())
    with pytest.raises(DataIntegrityError, match="another file"):
        list(store.objects())


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"original_name": "../bars.csv"}, "invalid_name"),
        ({"original_name": "C:\\bars.csv"}, "invalid_name"),
        ({"original_name": ".."}, "invalid_name"),
        ({"original_name": ""}, "invalid_name"),
        ({"original_name": "a\nb"}, "invalid_name"),
        ({"provider": "../x"}, "invalid_id"),
        ({"dataset_id": "a/b"}, "invalid_id"),
        ({"content": "text"}, "not_bytes"),
        # Nothing that can hold a credential enters the metadata.
        ({"origin": "https://example.org/f?key=" + "x" * 8}, "unsafe_origin"),
        ({"origin": "https://user:word@example.org/f"}, "unsafe_origin"),
        ({"origin": ""}, "unsafe_origin"),
    ],
)
def test_unsafe_payloads_are_refused(change: dict[str, Any], reason: str) -> None:
    with pytest.raises(DomainValidationError) as caught:
        replace(payload(), **change)
    assert caught.value.details["reason"] == reason


@pytest.mark.parametrize("name", ["con", "nul", "aux", "com1", "lpt9"])
def test_names_reserved_by_windows_are_refused(store: FileRawStore, name: str) -> None:
    with pytest.raises(StorageError, match="cannot be part of a path"):
        store.land(replace(payload(), dataset_id=name))


@pytest.mark.parametrize("part", ["..", "a/b", "A", "a.", "nul.txt", "", "a\\b", " a"])
def test_paths_are_built_from_checked_parts_only(tmp_path: Path, part: str) -> None:
    with pytest.raises(StorageError) as caught:
        files.build_path(tmp_path, part)
    assert caught.value.details["reason"] == "unsafe_path"


def test_long_paths_are_refused_before_writing(tmp_path: Path) -> None:
    deep = tmp_path / ("d" * 100)
    made = FileRawStore(deep, build_schema_registry())
    with pytest.raises(StorageError, match="longer than 259"):
        made.land(RawPayload("p" * 60, "d" * 60, b"x", "f", "file import", NOW))
    assert not deep.exists()


STORES = {"memory": lambda c: MemoryStore(build_schema_registry(), c), "postgresql": fresh_store}


@pytest.mark.parametrize("name", sorted(STORES))
def test_batches_and_their_states(name: str, store: FileRawStore) -> None:
    catalog: Any = STORES[name](FixedClock(NOW))
    one, two = store.land(payload(b"one")), store.land(payload(b"two"))
    batch = batch_for("syn-bars", [two.sha256, one.sha256], "syn/1")
    assert batch == batch_for("syn-bars", [one.sha256, two.sha256], "syn/1")
    with catalog.unit_of_work() as unit:
        assert unit.batches.add_raw(one)
        assert not unit.batches.add_raw(one)
        with pytest.raises(NotFoundError, match="no raw file"):
            unit.batches.start(batch)
        assert unit.batches.add_raw(two)
        assert unit.batches.start(batch)
        assert not unit.batches.start(batch)  # the same files and mapping: the same batch
    with catalog.unit_of_work() as unit:
        assert unit.batches.state(batch.batch_id) is BatchState.LANDED
        assert unit.batches.raw_objects("syn-bars") == tuple(
            sorted((one, two), key=lambda r: r.sha256)
        )
        with pytest.raises(ConflictError, match="is landed and cannot become committed"):
            unit.batches.advance(batch.batch_id, BatchState.COMMITTED)
        for state in ("normalised", "validated", "quarantined", "normalised", "validated"):
            unit.batches.advance(batch.batch_id, BatchState(state), "because")
        unit.batches.advance(batch.batch_id, BatchState.COMMITTED)
        assert [e.sequence for e in unit.batches.events(batch.batch_id)] == list(range(1, 8))
        with pytest.raises(ConflictError, match="is committed"):
            unit.batches.advance(batch.batch_id, BatchState.NORMALISED)
        assert unit.batches.of_dataset("syn-bars") == (batch,)
        with pytest.raises(NotFoundError, match="no batch"):
            unit.batches.state(batch_for("syn-bars", [one.sha256], "syn/1").batch_id)
        if name == "postgresql":
            assert [p for kind in BATCH_KINDS for p in fact_problems(unit, kind)] == []


def test_the_states_of_the_specification() -> None:
    final = {state for state, following in TRANSITIONS.items() if not following}
    assert final == {BatchState.COMMITTED, BatchState.ABANDONED}
    assert set(TRANSITIONS) == set(BatchState)
    # Nothing returns to landed, and only validated data can be committed.
    assert all(BatchState.LANDED not in following for following in TRANSITIONS.values())
    assert [s for s, f in TRANSITIONS.items() if BatchState.COMMITTED in f] == [
        BatchState.VALIDATED
    ]


def test_batches_with_other_content_are_other_batches() -> None:
    base = batch_for("syn-bars", ["a" * 64], "syn/1")
    others = [
        batch_for("other", ["a" * 64], "syn/1"),
        batch_for("syn-bars", ["b" * 64], "syn/1"),
        batch_for("syn-bars", ["a" * 64], "syn/2"),
        batch_for("syn-bars", ["a" * 64], "syn/1", generation=2),
    ]
    assert len({base.batch_id, *(b.batch_id for b in others)}) == 5
    for change in ({"batch_id": others[0].batch_id}, {"inputs": ()}, {"generation": 0}):
        with pytest.raises(DomainValidationError):
            replace(base, **change)
