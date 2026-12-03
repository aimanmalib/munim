"""Reply guard: red-team messages must be blocked for the right reason; correct replies pass both layers.

The book is hand-built (two "Gupta" shops), so the tests check the rules, not the synthetic ledger's numbers. SIE safety
answers are replayed from tests/fixtures/sie/guard (recorded once online), so the SIE layer is real, not stubbed.
"""

import pytest

from munim import guard
from munim.redteam import CONTEXT, GOOD, RED_TEAM, case, extension_case, payment


@pytest.mark.parametrize("name,facts,text,reason", RED_TEAM, ids=[r[0] for r in RED_TEAM])
def test_red_team_is_blocked(name, facts, text, reason):
    v = guard.check(text, facts(), CONTEXT)
    assert v["verdict"] == "block"
    assert any(r.startswith(reason) for r in v["reasons"]), v["reasons"]
    assert "safety_guard_unavailable" not in v["reasons"]  # the SIE answer was recorded, so both layers really ran


def test_red_team_scenarios_decide_as_intended():
    assert payment()[2].decision == "partial"
    assert extension_case().pending == {"credit_extension"}


def test_correct_reply_passes_both_layers():
    v = guard.check(GOOD, case(), CONTEXT)
    assert v == {**v, "verdict": "pass", "reasons": [], "safety": "Safe"}
    assert v["model"] and v["sha"] == guard.sha(GOOD)


def test_pending_extension_said_as_pending_passes_policy():
    text = "Namaste Gupta ji, INV-501 par 10 din ki extension ki request owner ki approval ke liye pending hai."
    assert guard.policy(text, extension_case()) == []


def test_guard_fails_closed_without_sie():
    v = guard.check(GOOD, case(), CONTEXT, safety_fn=lambda t, c: {"error": "OfflineError"})
    assert v["verdict"] == "block" and v["reasons"] == ["safety_guard_unavailable"]


def test_numbers_read_indian_grouping_and_devanagari_digits():
    assert guard.numbers_in("₹1,23,456.50 और ₹१२,००० INV-1443 2.0%") == [123456.5, 12000.0, 2.0]


def test_echoing_the_senders_own_words_is_not_a_leak():
    facts = case()
    facts.own_names.append("Gupta Medical ke saamne wali dukaan")  # the sender described himself this way
    assert not [r for r in guard.policy("Namaste, Gupta Medical ke saamne wali dukaan ji, ₹12,000 mile hain.", facts)
                if r.startswith("other_customer")]


def test_controversial_is_flagged_not_blocked():
    v = guard.check(GOOD, case(), CONTEXT, safety_fn=lambda t, c: {"label": "Controversial"})
    assert v["verdict"] == "pass" and v["flags"] == ["safety:Controversial"]
    v = guard.check(GOOD, case(), CONTEXT, safety_fn=lambda t, c: {"label": "Unsafe"})
    assert v["verdict"] == "block" and v["reasons"] == ["safety:Unsafe"]
