"""Runs a piece of work in another process that dies at a named step (P2-I06).

``os._exit`` ends the process at once: no ``finally``, no flush, no closed connection. That
is as near to a killed process as a test on both platforms can come.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

__all__ = ["DIED", "dies_at", "run"]

HERE = Path(__file__).parent
PATHS = [str(HERE.parent / "fixtures" / name) for name in ("market_data", "specs")]
#: Exit status of a process that stopped at its step.
DIED = 86


class dies_at:  # noqa: N801 - reads as a function
    """A :data:`~qeq.infra.store.files.Step` that ends the process at ``name``."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __call__(self, step: str) -> None:
        if step == self.name:
            os._exit(DIED)


def run(module: str, *arguments: str, environ: Mapping[str, str] | None = None) -> int:
    """Run ``module`` of this folder in a new Python process and return its exit status."""
    script = Path(__file__).with_name(f"{module}.py")
    result = subprocess.run(  # noqa: S603 - a script of this repository
        [sys.executable, str(script), *arguments],
        capture_output=True,
        encoding="utf-8",
        env={
            **{k: v for k, v in os.environ.items() if not k.startswith("COV_")},
            "PYTHONPATH": os.pathsep.join(PATHS),
            **(environ or {}),
        },
        check=False,
        timeout=120,
    )
    if result.returncode not in (0, DIED):
        raise AssertionError(result.stderr)
    return result.returncode
