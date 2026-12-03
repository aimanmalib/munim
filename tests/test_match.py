"""Customer matching: identifiers, cross-script names, ambiguity, unknown senders, and the evidence file stays reproducible.
Runs offline: SIE encode/rerank answers replay from tests/fixtures/sie."""

import dataclasses
import hashlib
import importlib.util
import json
from functools import cache
from pathlib import Path

import pytest

from munim import config, ingest, match, names
from munim.extract import extract

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setenv("MUNIM_OFFLINE", "1")


@cache
def recs(name: str):
    return extract(ingest.read(next((ROOT / "data/inbound").glob(f"{name}-*"))))


def names_only(rec):
    return dataclasses.replace(rec, vpa=None, phone=None, invoice_refs=[])


@pytest.mark.parametrize("arm", match.ARMS)
def test_two_guptas_are_ambiguous_not_guessed(arm):
    m = match.match(recs("in-012")[0], arm)  # "Gupta ji" on WhatsApp, two Gupta shops in the book
    assert m.status == "ambiguous" and m.customer is None
    assert {c.customer for c in m.candidates[:2]} == {"C001", "C002"}
    assert m.reasons[0]["code"] == "ambiguous"


@pytest.mark.parametrize("arm", match.ARMS)
def test_unknown_upi_handle_is_no_match(arm):
    rec = recs("in-039")[2]  # SAMEER P, sameer.504@ybl: nobody in the ledger
    assert rec.vpa == "sameer.504@ybl"
    m = match.match(rec, arm)
    assert m.status == "no_match" and m.customer is None


def test_vpa_on_file_decides_even_with_a_truncated_name():
    m = match.match(recs("in-040")[2])  # "SACHIN M" + omsaiprovision@okicici
    assert (m.status, m.customer) == ("matched", "C019")
    assert m.reasons[0] == {"code": "vpa", "vpa": "omsaiprovision@okicici"}


def test_invoice_number_points_to_its_owner():
    rec = recs("in-030")[0]  # voice note, no name heard, only the invoice number
    assert not rec.payer_hints and rec.invoice_refs
    m = match.match(rec)
    assert (m.status, m.customer) == ("matched", "C019")
    assert m.reasons[0]["code"] == "invoice_ref"


def test_exact_identifier_outweighs_a_shared_nickname():
    # "Sunil ji" is a nickname of two shops; the invoice number settles which one.
    m = match.match(recs("in-021")[0])
    assert (m.status, m.customer) == ("matched", "C025")


@pytest.mark.parametrize("item,cid", [("in-028", "C014"), ("in-034", "C024"), ("in-003", "C008")])
def test_devanagari_names_match_latin_ledger_without_identifiers(item, cid):
    m = match.match(names_only(recs(item)[0]))
    assert (m.status, m.customer) == ("matched", cid)


def test_cross_script_keys_agree():
    assert names.key("गुप्ता") == names.key("Gupta")
    assert names.similarity("सचिन मोरे", "Sachin More") >= 0.9
    assert names.similarity("RAHUL S", "Rahul Shinde") == 1.0
    # an initial only expands when the spelled-out words already match: no "sameer p" -> "singh provision"
    assert names.similarity("SAMEER P", "Singh Provision Store") < 0.5


def test_explanations_render_in_english_and_hindi():
    m = match.match(recs("in-012")[0])
    en, hi = match.explain(m, "en")[0], match.explain(m, "hi")[0]
    assert "Gupta Traders" in en and "Gupta General Stores" in en
    assert "ग्राहक" in hi
    assert match.explain(m, "mr") == match.explain(m, config.load()["languages"]["fallback_locale"])


def test_frozen_eval_set_unchanged():
    frozen = json.loads((ROOT / "data/eval/FROZEN.json").read_text())["files"]
    for rel, sha in frozen.items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == sha, rel


def _eval_module():
    spec = importlib.util.spec_from_file_location("eval_match", ROOT / "scripts/eval_match.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def evaluation():
    mod = _eval_module()
    rows = mod.claims()
    ranks = {arm: {c: mod.ranked(rows, arm, c) for c in mod.CONDITIONS} for arm in match.ARMS}
    return mod, rows, ranks


def test_config_thresholds_are_the_dev_tuned_ones(evaluation):
    mod, rows, ranks = evaluation
    cfg = config.load()["match"]["thresholds"]
    for arm in match.ARMS:
        tuned = mod.tune(rows, ranks[arm])
        assert {k: tuned[k] for k in mod.GRID} == cfg[arm], arm


def test_evidence_file_matches_a_fresh_run(evaluation):
    mod, rows, ranks = evaluation
    doc = json.loads((ROOT / "docs/evidence/match.json").read_text())
    cfg = config.load()["match"]
    for arm in match.ARMS:
        for cond in mod.CONDITIONS:
            fresh = mod.score(rows, ranks[arm][cond], cfg["thresholds"][arm])
            assert fresh == doc["results"][arm][cond], (arm, cond)
    assert doc["arms"] == mod.headline(doc["results"])
    for arm in ("sie", "baseline"):
        assert {"top1", "abstain"} <= set(doc["arms"][arm])
        for split in ("dev", "eval"):
            assert {"top1", "abstain", "wrong"} <= set(doc["results"][arm]["full"][split])


def test_no_arm_matches_a_payment_to_the_wrong_shop(evaluation):
    mod, rows, ranks = evaluation
    cfg = config.load()["match"]["thresholds"]
    for arm in match.ARMS:
        for cond in mod.CONDITIONS:
            for split in mod.score(rows, ranks[arm][cond], cfg[arm]).values():
                assert split["wrong"] == 0, (arm, cond)
