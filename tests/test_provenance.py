"""Payer provenance: the record says whether the payer name it uses came from the rules, from SIE's GLiNER2 span, or both."""

from __future__ import annotations

import re
from pathlib import Path

from munim import extract as ex
from munim import payer
from munim.ingest import Document

ROOT = Path(__file__).resolve().parents[1]


def _record(monkeypatch, text: str, sie_payer: str):
    monkeypatch.setattr(ex, "sie_fields", lambda _t: {"payer": sie_payer, "amount": "", "invoice": "", "payment method": ""})
    return ex.extract(Document(source="t.txt", format="text", text=text, language="hinglish", sent_on="2026-12-02"))[0]


def test_sie_span_only_is_marked_sie(monkeypatch):
    rec = _record(monkeypatch, "₹4,500 bhej diye, bill 1201 ka", "Sharma Kirana")
    assert rec.payer == "Sharma Kirana"
    assert rec.provenance["payer"] == "sie"


def test_rule_name_is_marked_rule(monkeypatch):
    rec = _record(monkeypatch, "Gupta ji ki taraf se ₹15,000 bheje hain", "")
    assert rec.payer == "Gupta" and rec.provenance["payer"] == "rule"


def test_same_name_from_both_is_marked_rule_and_sie():
    assert payer.hint_sources("Gupta ji ki taraf se ₹15,000 bheje hain", sie_payer="gupta") == [("Gupta", "rule+sie")]


def test_hints_keep_their_order_and_spelling():
    text = "Gupta ji ki taraf se ₹15,000 bheje hain"
    assert payer.hints(text, sie_payer="Gupta ji") == ["Gupta", "Gupta ji"]
    assert [h for h, _ in payer.hint_sources(text, sie_payer="Gupta ji")] == payer.hints(text, sie_payer="Gupta ji")


def test_recorded_fixture_case_is_rule():
    """Offline replay of the recorded SIE answer for a demo message: the rules found the name first."""
    from munim import ingest

    rec = ex.extract(ingest.read("data/inbound/in-012-text-hinglish.txt"))[0]
    assert rec.payer == "Gupta" and "Gupta ji" in rec.payer_hints and rec.provenance["payer"] == "rule"


def test_evidence_states_the_sie_payer_count_and_readme_matches_it():
    m = re.search(r"payer name taken from the SIE span: (\d+) of (\d+) claims",
                  (ROOT / "docs/evidence/extract.md").read_text(encoding="utf-8"))
    assert m, "extract.md lacks the payer-source line"
    if m[1] == "0":
        for f in ("README.md", "README.ms.md", "docs/hantar/FORM.md"):
            assert "picks out who is paying" not in (ROOT / f).read_text(encoding="utf-8"), f
