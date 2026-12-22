"""pytest hooks that keep the test database's password out of every test report (P1-D20).

When a test fails, pytest prints values from it, and these can hold the value of
``QEQ_TEST_DATABASE_URL``. The hooks clean the report (traceback, local variables, captured
output and log) before the terminal and the JUnit file get it. ``tests/conftest.py`` loads
them for all tests, because the variable can be set during any of them.
"""

from __future__ import annotations

import os
from collections.abc import Generator

import check_database
import pytest


def _clean(report: pytest.TestReport | pytest.CollectReport) -> None:
    value = os.environ.get(check_database.VARIABLE, "")
    text = report.longreprtext
    if (clean := check_database.redact(text, value)) != text:
        report.longrepr = clean
    report.sections = [
        (name, check_database.redact(content, value)) for name, content in report.sections
    ]


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport() -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    _clean(report)
    return report


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report() -> Generator[None, pytest.CollectReport, pytest.CollectReport]:
    report = yield
    _clean(report)
    return report
