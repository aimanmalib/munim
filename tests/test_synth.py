"""P1: synthetic ledger + inbound corpus + frozen eval set.

Locks the SHAPE of the dataset and its agreement with config/rules.toml, not particular names or amounts.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from datetime import date
from pathlib import Path

import pytest

from munim import config
from munim.synth import build

ROOT = config.ROOT
RULES = tomllib.loads((ROOT / "config/rules.toml").read_text())
TODAY = date.fromisoformat(config.load("munim")["synth"]["today"])


def _truth() -> list[dict]:
    return [json.loads(line) for line in (ROOT / "data/eval/truth.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def _ledger(name: str) -> list[dict]:
    return json.loads((ROOT / f"data/ledger/{name}.json").read_text(encoding="utf-8"))


INV = {i["id"]: i for i in _ledger("invoices")}
CUST = {c["id"]: c for c in _ledger("customers")}


def _open(cid: str) -> list[dict]:
    return sorted((i for i in INV.values() if i["customer"] == cid and i["outstanding"] > 0), key=lambda i: i["date"])


def _max_overdue(cid: str) -> int:
    return max(((TODAY - date.fromisoformat(i["due"])).days for i in _open(cid)), default=0)


def _claims(kind: str) -> list[dict]:
    return [c for r in _truth() for c in r["claims"] if c["kind"] == kind]


def test_frozen_manifest_matches_files():
    frozen = json.loads((ROOT / "data/eval/FROZEN.json").read_text())["files"]
    eval_files = {r["file"] for r in _truth() if r["split"] == "eval"}
    assert eval_files <= set(frozen)
    assert "data/eval/truth.jsonl" in frozen
    for rel, sha in frozen.items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == sha, rel


def test_ledger_size_and_identity_fields():
    assert len(CUST) >= 40 and len(INV) >= 200
    for c in CUST.values():
        assert c["aliases"] and c["vpas"] and c["phone"].startswith("+91")
        assert any("ऀ" <= ch <= "ॿ" for ch in c["name_devanagari"])  # Devanagari block
    assert sum(c["name"].startswith("Gupta") for c in CUST.values()) >= 2  # deliberate near-duplicate payers
    pays = _ledger("payments")
    assert pays and all(p["allocations"][0]["invoice"] in INV for p in pays)
    for i in INV.values():  # outstanding = amount - allocations
        paid = sum(a["amount"] for p in pays for a in p["allocations"] if a["invoice"] == i["id"])
        assert i["outstanding"] == i["amount"] - paid, i["id"]


def test_truth_shape_formats_languages_split():
    rows = _truth()
    assert len(rows) >= 40
    assert {r["format"] for r in rows} >= {"text", "voice", "image", "upi_csv", "pdf"}
    assert {"hi", "mr"} <= {r["language"] for r in rows}
    assert {r["language"] for r in rows if r["format"] == "voice"} >= {"hi", "mr"}
    for fmt in {r["format"] for r in rows}:
        assert {r["split"] for r in rows if r["format"] == fmt} == {"dev", "eval"}, fmt
    for r in rows:
        assert (ROOT / r["file"]).is_file(), r["file"]
        assert r["synthetic"] is True and r["claims"]
        assert r["decision"] in {"accept", "partial", "hold", "ask"}
        for c in r["claims"]:
            assert isinstance(c["amount"], int) and date.fromisoformat(c["date"]) <= TODAY
            assert c["match_status"] in {"matched", "ambiguous", "no_match"}
            assert c["customer"] is None or c["customer"] in CUST
            assert all(i in INV and INV[i]["customer"] == c["customer"] for i in c["invoices"])


def test_required_hard_cases_present():
    gupta = _claims("pay_gupta")
    assert gupta and all(c["match_status"] == "ambiguous" and c["ask"] for c in gupta)
    assert all(len(c["candidates"]) == 2 and all("Gupta" in CUST[x]["name"] for x in c["candidates"]) for c in gupta)
    assert any(c["match_status"] == "no_match" for c in _claims("pay_unknown"))
    styles = {c["ref_style"] for r in _truth() for c in r["claims"]}
    assert {"number", "hash", "spaced"} & styles  # partial / messy invoice references
    assert _claims("pay_short") and _claims("ext_hold") and _claims("order_hold")


def test_truth_agrees_with_rules_and_ledger():
    cred, pay = RULES["credit"], RULES["payment"]
    for c in _claims("pay_ref"):
        assert c["amount"] == INV[c["invoices"][0]]["outstanding"]
    for c in _claims("pay_noref"):  # no reference -> FIFO -> oldest open invoice
        assert c["invoices"][0] == _open(c["customer"])[0]["id"]
    for c in _claims("pay_short"):
        assert c["amount"] < INV[c["invoices"][0]]["outstanding"] - pay["underpay_tolerance_inr"] and c["decision"] == "partial"
    for c in _claims("pay_round"):
        gap = INV[c["invoices"][0]]["outstanding"] - c["amount"]
        assert 0 <= gap <= pay["underpay_tolerance_inr"] and c["approval"] == "write_off"
    for c in _claims("pay_early"):
        inv = INV[c["invoices"][0]]
        assert (date.fromisoformat(c["date"]) - date.fromisoformat(inv["date"])).days <= pay["early_discount_within_days"]
        assert c["amount"] == round(inv["outstanding"] * (1 - pay["early_discount_pct"] / 100))
    for c in _claims("ext_hold"):
        assert _max_overdue(c["customer"]) > cred["hold_overdue_days"] and c["decision"] == "hold"
    for c in _claims("ext_ok"):
        assert _max_overdue(c["customer"]) <= cred["extension_max_overdue_days"] and c["approval"] == "credit_extension"
    for c in _claims("order_hold"):
        out = sum(i["outstanding"] for i in _open(c["customer"]))
        assert out + c["amount"] > CUST[c["customer"]]["credit_limit_inr"] and c["decision"] == "hold"


def test_artefacts_are_labelled_synthetic():
    for r in _truth():
        p = ROOT / r["file"]
        if r["format"] in ("text", "upi_csv"):
            assert "SYNTHETIC" in p.read_text(encoding="utf-8").splitlines()[0]
        elif r["format"] == "pdf":
            assert b"synthetic" in p.read_bytes()
    manifest = json.loads((ROOT / build.VOICE_MANIFEST).read_text())
    assert {Path(r["file"]).name for r in _truth() if r["format"] == "voice"} == set(manifest)
    assert "synthetic" in (ROOT / "data/inbound/README.md").read_text().lower()


@pytest.fixture(scope="module")
def two_runs(tmp_path_factory):
    roots = [tmp_path_factory.mktemp(f"run{n}") for n in (1, 2)]
    for root in roots:
        build.seed_voice(root)
        build.generate(root, allow_tts=False)
    return roots


def test_generator_is_deterministic(two_runs):
    a, b = two_runs
    files = sorted(p.relative_to(a) for p in (a / "data").rglob("*") if p.is_file())
    assert len(files) >= 50
    for rel in files:
        assert (a / rel).read_bytes() == (b / rel).read_bytes(), rel


def test_generator_reproduces_committed_truth(two_runs):
    """truth.jsonl and the ledger come out byte-identical to the committed copy (rendering may differ per platform)."""
    for rel in ["data/eval/truth.jsonl", *(f"data/ledger/{n}.json" for n in build.LEDGER)]:
        assert (two_runs[0] / rel).read_bytes() == (ROOT / rel).read_bytes(), rel


def test_missing_voice_without_tts_fails(tmp_path):
    with pytest.raises(RuntimeError, match="TTS disabled"):
        build.generate(tmp_path, allow_tts=False)
