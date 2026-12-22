"""DC-04: bars on a day that the calendar does not know."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import examined
import pytest
import synthetic_market as market
from synthetic_market import ALPHA, BETA, row

from qeq.data.model.quality import Severity
from qeq.data.validate import Candidate, RuleSet, Validated
from qeq.data.validate.rules import BLOCKING

SATURDAY = date(2024, 3, 2)
THIRD = market.Company(4, "DELTA", "XNSE")
FILE = [row(company, SATURDAY) for company in (ALPHA, BETA, THIRD)]


def verdict(rules: RuleSet = BLOCKING, *, known: bool = False) -> Validated:
    calendar = market.calendar("xnse", without=() if known else (SATURDAY,))
    store = examined.memory(companies=(ALPHA, BETA, THIRD), calendars=(calendar,))
    return examined.check(store, FILE, rule_set=rules)


def caught(found: Validated) -> None:
    assert found.accepted == ()  # 0 bars can be stored for that day
    assert set(examined.broken(found).values()) == {("V04/1",)}
    assert len(found.rejections) == 3
    (issue,) = found.issues
    assert issue.finding.reason == "possible missing session: bars of 3 listings"
    assert (issue.venue, issue.session_date) == ("XNSE", SATURDAY)
    assert issue.severity is Severity.WARNING


def test_the_bars_are_rejected_and_one_missing_session_is_suspected() -> None:
    caught(verdict())


def test_with_the_session_on_record_the_same_file_is_accepted() -> None:
    found = verdict(known=True)
    assert (len(found.accepted), found.rejections, found.issues) == (3, (), ())


def test_one_listing_alone_is_no_sign_of_a_session() -> None:
    calendar = market.calendar("xnse", without=(SATURDAY,))
    store = examined.memory(calendars=(calendar,))
    assert examined.check(store, [row(ALPHA, SATURDAY)]).issues == ()


def test_the_canary_catches_a_missing_calendar_rule() -> None:
    """Wrong variant: without V04 the bars of an unknown day would be stored."""
    wrong = RuleSet("wrong/1", tuple(r for r in BLOCKING.rules if r.rule_id != "V04"))
    found = verdict(wrong)
    accepted: Sequence[Candidate] = found.accepted
    assert len(accepted) == 3
    with pytest.raises(AssertionError):
        caught(found)
