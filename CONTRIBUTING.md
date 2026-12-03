# Contributing

Issues and pull requests are welcome.

- `uv sync`, then `uv run pytest -q` and `bash scripts/gerbang-ujian.sh` must pass. Tests run offline: SIE answers are recorded
  fixtures and the reply writer is a fake.
- Credit rules go in `config/rules.toml`, thresholds and models in `config/munim.toml`, every reply and desk string in `locales/`,
  not in code.
- Record each technical decision as a short file in `docs/decisions/`.
- Test data stays synthetic. Never add a real customer's name, phone number, UPI handle or voice.
- Never add code that sends a message or applies a money action without a human approval step.
