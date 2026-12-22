"""A pytest hook that keeps the test database's password out of test reports (P1-D20).

When an assertion fails, pytest prints the values in it, and these can hold the value of
``QEQ_TEST_DATABASE_URL``. The hook removes the value and its password from the report before
the terminal and the JUnit file get it.
"""

from __future__ import annotations

import os
from collections.abc import Generator

import check_database
import pytest


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport() -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    value = os.environ.get(check_database.VARIABLE, "")
    text = report.longreprtext
    if (clean := check_database.redact(text, value)) != text:
        report.longrepr = clean
    report.sections = [
        (name, check_database.redact(content, value)) for name, content in report.sections
    ]
    return report
