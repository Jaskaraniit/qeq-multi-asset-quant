"""The raw store: provider bytes exactly as received (P2-I06; DATA §6.4).

``raw/<provider>/<dataset>/<first two digits>/<sha256>.bin`` holds the bytes and
``<sha256>.json`` beside it what is known about their arrival. The name is the checksum, so
the same bytes are stored once per dataset and a changed file is noticed on reading. No
method replaces or deletes a file.
"""

from __future__ import annotations

from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

from qeq.core.errors import DataIntegrityError
from qeq.core.serialization import SchemaRegistry
from qeq.data.model.batch import RAW_OBJECT_SCHEMA, RawObject, RawPayload
from qeq.infra.store.files import Step, build_path, no_step, write_new

__all__ = ["FileRawStore"]


class FileRawStore:
    """Implements :class:`~qeq.data.ports.RawStore` on a folder."""

    def __init__(self, root: Path, registry: SchemaRegistry, step: Step = no_step) -> None:
        self._root = root
        self._registry = registry
        self._step = step

    def _path(self, provider: str, dataset_id: str, digest: str, ending: str) -> Path:
        return build_path(self._root, "raw", provider, dataset_id, digest[:2], f"{digest}.{ending}")

    def land(self, payload: RawPayload) -> RawObject:
        """Store the bytes, or find that they are stored already. The first arrival's
        metadata stay: they say when QEQ first had these bytes."""
        digest = sha256(payload.content).hexdigest()
        data = self._path(payload.provider, payload.dataset_id, digest, "bin")
        about = self._path(payload.provider, payload.dataset_id, digest, "json")
        made = RawObject(
            payload.provider,
            payload.dataset_id,
            digest,
            len(payload.content),
            payload.original_name,
            payload.origin,
            payload.received_at,
        )
        if not write_new(data, payload.content, self._step):
            self._read(data, digest)
        self._step("raw stored")
        envelope = self._registry.encode(RAW_OBJECT_SCHEMA, 1, made)
        if not write_new(about, envelope.to_bytes()):
            return self._about(about)
        return made

    def _about(self, path: Path) -> RawObject:
        found = self._registry.decode(path.read_bytes())
        if not isinstance(found, RawObject) or found.sha256 != path.stem:
            raise DataIntegrityError(
                f"{path.name} describes another file", details={"file": path.name}
            )
        return found

    def _read(self, path: Path, digest: str) -> bytes:
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            raise DataIntegrityError(
                f"the raw file {digest} is missing", details={"file": path.name}
            ) from None
        if sha256(content).hexdigest() != digest:
            raise DataIntegrityError(
                f"the raw file {digest} was changed on disk", details={"file": path.name}
            )
        return content

    def open(self, raw: RawObject) -> bytes:
        """The bytes of ``raw``, checked against its checksum."""
        return self._read(self._path(raw.provider, raw.dataset_id, raw.sha256, "bin"), raw.sha256)

    def objects(self) -> Iterator[RawObject]:
        """Every raw object on disk, for the integrity check."""
        for path in sorted((self._root / "raw").glob("*/*/*/*.json")):
            yield self._about(path)
