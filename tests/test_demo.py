"""The demo evidence (docs/evidence/demo/) and the approval desk (site/): contract, offline replay, and the rendered page.

The case files come from one live run (`munim run data/demo/ --writer claude`). Offline, the same run is replayed with the
recorded SIE answers and a writer that returns the stored reply texts: records, matches, decisions, approvals and every
guard verdict must come out the same. The desk pages in site/ must equal a fresh render of the stored case files.
"""

import json
import tomllib

import jsonschema
import pytest

from munim import config, desk, guard, i18n, reply, run

ROOT = config.ROOT
DEMO = ROOT / "docs/evidence/demo"
CASES = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(DEMO.glob("case-*.json"))]


def contract(cases: list[dict]) -> None:
    """The organisers' demo list, as the build plan states it (same checks as the project gate)."""
    assert len(cases) >= 5
    assert len({c["input_format"] for c in cases}) >= 3
    assert len({c["language"] for c in cases}) >= 2
    dec = [c["decision"] for c in cases]
    assert "ask" in dec and "hold" in dec
    assert any(m["status"] == "matched" for c in cases for m in c["matches"])
    for c in cases:
        assert c["records"] and c["reasons"]
        for m in c["messages"]:
            assert m["guard"]["verdict"] in ("pass", "block") and m["guard"].get("model")
        for a in c["approvals"]:
            assert a["status"] == "pending"


def test_demo_cases_meet_the_contract_and_schema():
    contract(CASES)
    schema = json.loads((ROOT / "schemas/case.schema.json").read_text())
    for c in CASES:
        jsonschema.validate(c, schema)
        assert c["synthetic"] is True


def test_contract_check_catches_an_unguarded_message():
    broken = json.loads(json.dumps(CASES))
    broken[0]["messages"][0]["guard"].pop("model")
    with pytest.raises(AssertionError):
        contract(broken)


def test_every_message_carries_a_guard_verdict_for_its_own_text():
    msgs = [m for c in CASES for m in c["messages"]]
    assert msgs
    for m in msgs:
        assert m["guard"]["sha"] == guard.sha(m["text"])
        assert (m["status"] == "ready") == (m["guard"]["verdict"] == "pass")
        assert m["writer"] == "claude"


def test_demo_set_is_the_manifest():
    with open(ROOT / "data/demo/cases.toml", "rb") as fh:
        files = [c["file"] for c in tomllib.load(fh)["case"]]
    assert sorted(c["source"] for c in CASES) == sorted(files)
    shows = {s for c in CASES for s in c["shows"]}
    for lang in desk.PAGES:
        assert shows <= set(i18n.strings(lang)["desk"]["shows"])


class Stored:
    """Writer that hands back the stored reply texts in order (the live run used Claude)."""

    name = "claude"

    def __init__(self, texts):
        self.texts = list(texts)

    def write(self, brief, feedback):
        return self.texts.pop(0)


def test_demo_replays_offline_with_recorded_sie(monkeypatch):
    monkeypatch.setenv("MUNIM_OFFLINE", "1")
    w = Stored([m["text"] for c in CASES_IN_RUN_ORDER() for m in c["messages"]])
    fresh = run.run([str(ROOT / "data/demo")], writer=w)
    stored = {c["id"]: c for c in CASES}
    for f in fresh:
        s = stored[f["id"]]
        for k in ("synthetic", "input_format", "language", "records", "matches", "decision", "reasons", "approvals", "reasons_by_lang"):
            assert f[k] == s[k], (f["id"], k)
        for fm, sm in zip(f["messages"], s["messages"], strict=True):
            assert fm["text"] == sm["text"]
            assert {k: fm["guard"][k] for k in ("verdict", "reasons", "safety", "sha")} == \
                   {k: sm["guard"][k] for k in ("verdict", "reasons", "safety", "sha")}, f["id"]


def CASES_IN_RUN_ORDER():
    order = [run.case_id(f) for f, _ in run.items([str(ROOT / "data/demo")])]
    by_id = {c["id"]: c for c in CASES}
    return [by_id[i] for i in order]


def test_spend_report_is_within_budget():
    cost = json.loads((DEMO / "cost.json").read_text())
    assert cost["budget_usd"] == config.load()["sie"]["budget_usd"]
    assert cost["within_budget"] is True and 0 < cost["spent_usd"] <= cost["budget_usd"]
    assert cost["calls"] == sum(v["calls"] for v in cost["by_capability"].values())


def test_cost_report_counts_the_log(tmp_path):
    log = tmp_path / "calls.jsonl"
    log.write_text('{"capability": "guard", "credits": "100"}\n{"capability": "ocr", "credits": "50"}\n\n')
    c = run.cost(log)
    assert c["calls"] == 2 and c["by_capability"]["guard"]["calls"] == 1
    assert c["spent_usd"] == pytest.approx(150 * config.load()["sie"]["usd_per_credit"])


@pytest.mark.parametrize("lang", list(desk.PAGES))
def test_committed_desk_is_a_fresh_render_of_the_case_files(lang):
    page = ROOT / "site" / desk.PAGES[lang]
    assert page.read_text(encoding="utf-8") == desk.render(desk.load_cases(DEMO), lang)


@pytest.mark.parametrize("lang", list(desk.PAGES))
def test_desk_shows_every_case_message_and_money_action(lang):
    html = desk.render(CASES_IN_RUN_ORDER(), lang)
    assert f'<html lang="{lang}">' in html
    for c in CASES:
        assert f'id="{c["id"]}"' in html
        for a in c["approvals"]:
            assert f'data-ap="{a["id"]}"' in html
    assert html.count('class="msg ') == sum(len(c["messages"]) for c in CASES)


def test_desk_escapes_message_text():
    c = json.loads(json.dumps(CASES[0]))
    c["messages"][0]["text"] = '<script>alert(1)</script>'
    c["inbound_text"] = '<img src=x onerror=alert(1)>'
    html = desk.render([c], "en")
    assert "<script>alert(1)" not in html and "<img src=x" not in html
    assert "&lt;script&gt;alert(1)" in html


def test_desk_locales_have_the_same_keys():
    en, hi = (i18n.strings(lang)["desk"] for lang in ("en", "hi"))
    assert set(en) == set(hi)
    for k, v in en.items():
        if isinstance(v, dict):
            assert set(v) == set(hi[k]), k


def test_held_message_is_shown_as_held():
    c = json.loads(json.dumps(CASES[0]))
    m = c["messages"][0]
    m["guard"] = {**m["guard"], "verdict": "block", "reasons": ["number_not_in_record:99"]}
    m["status"] = "held"
    html = desk.render([c], "en")
    assert 'class="msg held"' in html and i18n.text("desk", "guard_block", "en") in html
    with pytest.raises(reply.Unguarded):
        reply.send(m, ROOT / "state" / "never.jsonl")


def test_demo_summary_is_generated_from_the_case_files():
    cost = json.loads((DEMO / "cost.json").read_text())
    assert (DEMO / "README.md").read_text(encoding="utf-8") == run.summary_md(CASES_IN_RUN_ORDER(), cost)
