"""Approval queue: only money actions, only pending from Munim, a named person decides; and the case document follows the
schema. The evidence file (docs/evidence/decide.json) must equal a fresh offline run."""

import importlib.util
import json
from pathlib import Path

import jsonschema
import pytest

from munim import approvals, case, config, ingest
from munim.book import Book

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setenv("MUNIM_OFFLINE", "1")


def test_request_is_pending_and_idempotent():
    a = approvals.request("write_off", 12.5, "C1", "in.txt", invoice="I1")
    assert a["status"] == "pending" and a["decided_by"] is None
    assert a["id"] == approvals.request("write_off", 12.5, "C1", "in.txt", invoice="I1")["id"]


def test_only_configured_money_actions_are_accepted():
    with pytest.raises(approvals.NotAMoneyAction):
        approvals.request("send_refund", 100, "C1", "in.txt")


def test_queue_dedupes_and_a_person_must_decide(tmp_path):
    q = tmp_path / "queue.jsonl"
    a = approvals.request("discount", 600, "C1", "in.txt", invoice="I1")
    assert approvals.enqueue(q, [a]) == 1 and approvals.enqueue(q, [a]) == 0
    with pytest.raises(ValueError):
        approvals.resolve(q, a["id"], "approved", by=" ")
    row = approvals.resolve(q, a["id"], "approved", by="Owner")
    assert row["status"] == "approved" and row["decided_by"] == "Owner"
    with pytest.raises(ValueError):
        approvals.resolve(q, a["id"], "rejected", by="Owner")


def _case(name: str) -> dict:
    path = next((ROOT / "data/inbound").glob(f"{name}-*"))
    doc, recs, ms, ds = case.run(path, Book.load())
    msg = [{"language": doc.language, "text": "placeholder", "guard": {"model": "test", "verdict": "pass"}}]
    return case.build(doc, recs, ms, ds, messages=msg)


@pytest.mark.parametrize("name,decision", [("in-011", "accept"), ("in-008", "partial"), ("in-012", "ask"), ("in-017", "hold")])
def test_case_document_follows_the_schema(name, decision):
    schema = json.loads((ROOT / "schemas/case.schema.json").read_text())
    c = _case(name)
    jsonschema.validate(c, schema)
    assert c["decision"] == decision and all(a["status"] == "pending" for a in c["approvals"])


def test_schema_rejects_an_executed_money_action():
    schema = json.loads((ROOT / "schemas/case.schema.json").read_text())
    c = _case("in-011")
    c["approvals"][0]["status"] = "approved"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(c, schema)


def test_decide_evidence_matches_a_fresh_run():
    spec = importlib.util.spec_from_file_location("eval_decide", ROOT / "scripts/eval_decide.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fresh = mod.report(mod.run())
    assert fresh == json.loads((ROOT / "docs/evidence/decide.json").read_text())
    for split in fresh["results"].values():
        assert split["not_pending"] == 0
    assert config.load()["ledger"]["as_of"] == config.load()["synth"]["today"]
    assert ingest.FORMATS


def test_cli_decide_prints_cases_and_fills_the_queue(tmp_path, capsys):
    from munim import cli

    q = tmp_path / "q.jsonl"
    path = next((ROOT / "data/inbound").glob("in-011-*"))
    assert cli.main(["decide", str(path), "--queue", str(q), "--lang", "hi"]) == 0
    out = json.loads(capsys.readouterr().out.splitlines()[0])
    assert out["decision"] == "accept" and [r["action"] for r in approvals.load(q)] == ["discount"]
