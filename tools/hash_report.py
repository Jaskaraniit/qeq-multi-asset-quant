"""Hash report for the reproducibility gate (P1-I16; AC-P1-08, NFR-003).

Collects every value QEQ must produce byte for byte on every platform and in every
run:

* ``schema:<name>``: SHA-256 of the canonical envelope of each P1 schema's canonical
  instance (``qeq.schema_catalog``; the same values as golden cases H001-H020);
* ``config:default``: the resolved-configuration hash with no file and no environment
  (the same value as golden case S009);
* ``ids:seed-42``: the first three UUIDs of ``DeterministicIdGenerator(42)`` (derived
  by hand in ``tests/unit/core/test_ids.py``);
* ``analytics:<decimal>``: the IEEE 754 bytes (big-endian hex) of the float64 that
  ``to_analytics_float`` gives for a few decimals.

``--out FILE`` writes the report (sorted JSON). ``--check FILE`` compares it with a
committed report and lists every difference. CI runs the check on Windows and Linux
against the same committed file (``tests/golden/hash_report.json``), so the two
platforms are compared with each other through it; each platform's report is also
uploaded as an artifact. ``--same A B`` compares two report files byte for byte.

Exit status: 0 = written or identical, 1 = differences, 2 = usage error.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

ANALYTICS_SAMPLES = ("0.1", "1.10", "-2.5", "9007199254740993", "1.7976931348623157E+308", "5E-324")


def report() -> dict[str, str]:
    """``{key: value}`` of every reproducible value (sorted by key when written)."""
    from qeq.core.analytics import to_analytics_float
    from qeq.core.ids import DeterministicIdGenerator
    from qeq.infra.config import resolved_config
    from qeq.schema_catalog import build_schema_registry, instances

    registry = build_schema_registry()
    values: dict[str, str] = {}
    for (name, version), (canonical, _) in instances().items():
        key = f"schema:{name}" if version == 1 else f"schema:{name}:v{version}"
        values[key] = registry.encode(name, version, canonical).content_hash()
    values["config:default"] = resolved_config(None, environ={}).config_hash
    generator = DeterministicIdGenerator(42)
    values["ids:seed-42"] = ",".join(str(generator.next_uuid()) for _ in range(3))
    for text in ANALYTICS_SAMPLES:
        number = to_analytics_float(Decimal(text), purpose="repro")
        values[f"analytics:{text}"] = struct.pack(">d", number).hex()
    return values


def render(values: dict[str, str]) -> str:
    return json.dumps(values, indent=2, sort_keys=True) + "\n"


def compare(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    problems = [f"missing: {k}" for k in sorted(expected.keys() - actual.keys())]
    problems += [f"extra: {k}" for k in sorted(actual.keys() - expected.keys())]
    problems += [
        f"differs: {k}: expected {expected[k]}, got {actual[k]}"
        for k in sorted(expected.keys() & actual.keys())
        if expected[k] != actual[k]
    ]
    return problems


def _load(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError(f"{path} is not a hash report")
    return {str(k): str(v) for k, v in data.items()}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="write the report here")
    mode.add_argument("--check", type=Path, help="compare with this committed report")
    mode.add_argument(
        "--same", type=Path, nargs=2, metavar=("A", "B"), help="compare two report files"
    )
    args = parser.parse_args(argv)
    try:
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(render(report()), encoding="utf-8", newline="\n")
            print(f"wrote {args.out}")
            return 0
        if args.check is not None:
            problems = compare(_load(args.check), report())
            label = f"against {args.check}"
        else:
            first, second = args.same
            problems = compare(_load(first), _load(second))
            if not problems and first.read_bytes() != second.read_bytes():
                problems = ["the files hold the same values but differ in bytes"]
            label = f"{first} vs {second}"
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(problem)
    print(f"{len(problems)} difference(s) {label}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
