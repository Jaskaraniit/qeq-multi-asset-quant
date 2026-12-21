"""Export a JSON Schema for every Phase 1 persisted type, or check the committed ones (P1-I14).

For each ``(schema, version)`` of :data:`qeq.schema_catalog.P1_SCHEMAS`, the canonical
and rich instances (:mod:`qeq.schema_catalog`) are encoded, parsed with the standard
``json`` module, and their structure is merged into a JSON Schema (draft 2020-12):
every object lists its properties, all of them required, with no extras; each value's
JSON types are those seen across the instances (``["null", "object"]`` for an
optional object, and so on). Decimals, instants and IDs are JSON strings in the
canonical encoding (ADR-0019), so they appear as ``"string"``.

The schemas describe the *encoded form*, so any change to it shows up as a change to
a file. ``--check`` (the ``schema_drift`` nox session, a CI gate from P1-I14) fails
when a committed file differs from the export, is missing, or is extra. A change must
then come with a schema-version decision (CONTRIBUTOR_GUIDE section 14).

Usage::

    python tools/export_schemas.py [--out schemas] [--check]

Exit status: 0 = written or in step, 1 = drift found, 2 = usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from qeq.schema_catalog import (
    P1_SCHEMAS,
    build_schema_registry,
    canonical_instances,
    rich_instances,
)

DEFAULT_OUT = Path("schemas")
DIALECT = "https://json-schema.org/draft/2020-12/schema"
_JSON_TYPES = {
    bool: "boolean",
    int: "integer",
    str: "string",
    type(None): "null",
    list: "array",
    dict: "object",
}

type Json = dict[str, object]


def _type_name(value: object) -> str:
    return _JSON_TYPES[type(value)]


def infer(values: Sequence[object]) -> Json:
    """The JSON Schema of the values seen: their types, merged recursively."""
    types = sorted({_type_name(v) for v in values})
    schema: Json = {"type": types[0] if len(types) == 1 else types}
    objects = [v for v in values if isinstance(v, dict)]
    if objects:
        keys = sorted({k for o in objects for k in o})
        missing = [k for k in keys if any(k not in o for o in objects)]
        if missing:
            raise ValueError(f"objects disagree on their keys: {missing}")
        schema["properties"] = {k: infer([o[k] for o in objects]) for k in keys}
        schema["required"] = keys
        schema["additionalProperties"] = False
    arrays = [v for v in values if isinstance(v, list)]
    items = [item for array in arrays for item in array]
    if arrays:
        schema["items"] = infer(items) if items else {}
    return schema


def export() -> dict[str, str]:
    """``{file name: file text}`` for every schema."""
    registry = build_schema_registry()
    canonical, rich = canonical_instances(), rich_instances()
    files: dict[str, str] = {}
    for name, version in P1_SCHEMAS:
        encoded = [
            json.loads(registry.encode(name, version, instance[name]).to_bytes())
            for instance in (canonical, rich)
        ]
        body = infer(encoded)
        # The envelope's own fields are constants of the schema.
        properties = body["properties"]
        merged: dict[str, object] = dict(properties) if isinstance(properties, dict) else {}
        body["properties"] = {
            **merged,
            "schema": {"const": name},
            "schema_version": {"const": version},
        }
        document: Json = {
            "$schema": DIALECT,
            "$id": f"qeq:{name}:v{version}",
            "title": f"{name} v{version}",
            **body,
        }
        files[f"{name}.v{version}.json"] = json.dumps(document, indent=2, sort_keys=True) + "\n"
    return files


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="the schemas directory")
    parser.add_argument("--check", action="store_true", help="compare instead of writing")
    args = parser.parse_args(argv)
    out: Path = args.out
    files = export()
    if not args.check:
        out.mkdir(parents=True, exist_ok=True)
        for stale in sorted(out.glob("*.json")):
            if stale.name not in files:
                stale.unlink()
        for name, text in files.items():
            (out / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {len(files)} schema(s) to {out}")
        return 0
    if not out.is_dir():
        print(f"error: {out} is not a directory", file=sys.stderr)
        return 2
    committed = {p.name for p in out.glob("*.json")}
    problems = [f"missing: {out / n}" for n in sorted(files.keys() - committed)]
    problems += [f"extra: {out / n}" for n in sorted(committed - files.keys())]
    problems += [
        f"differs: {out / n}"
        for n in sorted(files.keys() & committed)
        if (out / n).read_text(encoding="utf-8") != files[n]
    ]
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problem(s); {len(files)} schema(s) checked")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
