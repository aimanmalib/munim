import json
from decimal import Decimal

import pytest

from munim import cli, config, sie


def test_config_names_a_model_for_every_capability():
    models = config.load()["sie"]["models"]
    for cap in ("transcribe", "ocr", "document", "extract", "encode", "score", "guard"):
        assert models[cap] == "docling" or "/" in models[cap]
    assert config.load()["sie"]["budget_usd"] > 0


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "munim" in capsys.readouterr().out


def test_credits_are_read_from_gateway_metadata():
    one = {"request": {"credits_debited_decimal": "1.500000"}}
    two = {"request": {"usage": {"credits_charged_decimal": "2"}}}
    assert sie.credits_of([one, two]) == Decimal("3.5")
    assert sie.credits_of(None) == Decimal(0)


def test_budget_stops_calls_before_reaching_the_network(tmp_path, monkeypatch):
    log = tmp_path / "calls.jsonl"
    rate = config.load()["sie"]["usd_per_credit"]
    over = config.load()["sie"]["budget_usd"] / rate + 1
    log.write_text(json.dumps({"credits": str(over)}) + "\n")
    monkeypatch.setattr(sie, "log_path", lambda: log)
    assert sie.spent_usd() > config.load()["sie"]["budget_usd"]
    with pytest.raises(sie.BudgetExceeded):
        sie.call("encode", "encode", [])


def test_offline_mode_refuses_the_network(monkeypatch, tmp_path):
    monkeypatch.setenv("MUNIM_OFFLINE", "1")
    monkeypatch.setattr(sie, "log_path", lambda: tmp_path / "calls.jsonl")
    sie.client.cache_clear()
    with pytest.raises(sie.OfflineError):
        sie.call("encode", "encode", [])
    sie.client.cache_clear()
