"""Smoke test for P1-I01: the package imports and reports its version."""

import re
import sys
from importlib.metadata import version

import qeq

_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def test_package_imports_and_has_version() -> None:
    assert isinstance(qeq.__version__, str)
    assert _SEMVER.match(qeq.__version__)


def test_version_matches_installed_metadata() -> None:
    assert version("qeq") == qeq.__version__


def test_running_on_python_313() -> None:
    assert sys.version_info[:2] == (3, 13)
