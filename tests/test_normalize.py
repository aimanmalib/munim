"""Normaliser: money, invoice refs, dates and days from messy Indian business text."""

import pytest

from munim import normalize as n


@pytest.mark.parametrize("span,value", [
    ("₹44,490", 44490), ("Rs. 45450", 45450), ("12.4k", 12400), ("59.1k", 59100), ("1,04,495.00", 104495),
    ("रु. 20,000 /-", 20000), ("पाच हजार", 5000), ("आठ हज़ार", 8000), ("बारह हजार पांच सौ", 12500), ("dedh lakh", 150000),
    ("1.2 lakh", 120000), ("दस हज़ार", 10000),
])
def test_parse_amount(span, value):
    assert n.parse_amount(span) == value


def test_number_words_need_a_multiplier():
    assert n.words_to_number(["de", "do"]) is None
    assert n.words_to_number(["do", "hazar"]) == 2000


@pytest.mark.parametrize("text,amount", [
    ("Bhaiya bill inv 1443 ka payment 30020 GPay kar diya hai", 30020),
    ("बिल INV-1427 मध्ये ५ बॉक्स कमी आले, 2,300 रुपयांची क्रेडिट नोट द्या.", 2300),
    ("Bill inv 1366 me 5 carton kam aaye the, 500 ka credit note bana do.", 500),
    ("Bhaiya bill 1395 ke liye 15 din aur de do please", None),
    ("Paid ₹30,253 for 1449 within 7 days, deducted 2% early payment discount", 30253),
    ("आत्ता पाच हजार पाठवले आहेद", 5000),
])
def test_best_amount_skips_refs_counts_and_rates(text, amount):
    refs = [(s, e) for _, s, e in n.find_refs(text)]
    cands = n.find_amounts(text, skip=refs)
    assert (cands[0][0] if cands else None) == amount


@pytest.mark.parametrize("text,ref", [
    ("bill inv 1443 ka payment", "INV-1443"), ("invoice #1441 today", "INV-1441"), ("बिल क्र. INV-1428 चे", "INV-1428"),
    ("बिल नमबर 1437 का", "INV-1437"), ("UPI/CR/814793232023/NARESH B/IBL/inv1406 pmt", "INV-1406"),
    ("Bill No #1433", "INV-1433"), ("बिल १३५७ का", "INV-1357"), ("Paid 30253 for 1449 within", "INV-1449"),
])
def test_find_refs_all_styles(text, ref):
    assert [r for r, _, _ in n.find_refs(text)] == [ref]


def test_no_ref_when_none_given():
    assert n.find_refs("₹34,240 रुपये पाठवले आहेत, जुन्या बिलात जमा करा.") == []


def test_dates_explicit_and_relative():
    from datetime import date

    base = date(2026, 12, 2)
    assert n.parse_date("02/12/26") == "2026-12-02"
    assert n.parse_date("29-11-2026") == "2026-11-29"
    assert n.parse_date("kal", base) == "2026-12-01"
    assert n.parse_date("परसों", base) == "2026-11-30"
    assert n.find_date("दिनांक 02/12/2026\nरु. 20,000", base)[0] == "2026-12-02"


def test_days_requested():
    assert n.find_days("15 din aur de do") == 15
    assert n.find_days("अजून 10 दिवस मुदत द्या") == 10
    assert n.find_days("payment next month") is None


def test_fold_unifies_spellings():
    assert n.fold("हज़ार") == n.fold("हजार")
    assert n.fold("पाँच") == n.fold("पांच")
    assert n.fold("१२३") == "123"
