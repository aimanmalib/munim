# 0003 — Synthetic ledger, inbound corpus and frozen eval set

Date: 2026-12-03 · Status: accepted

## Context
Track 1 allows mock APIs and synthetic data. Munim needs a ledger to match against and an inbound corpus with ground truth
that covers every situation the demo must show (messy reference, ambiguous payer, rule hold, ask), in at least three formats
and two languages, plus a set that stays fixed while thresholds are tuned.

## Decision
- One seeded generator, `scripts/make_data.py` → `munim/synth/` (ledger, scenarios, compose, render, build). Seed, "today",
  ranges, TTS voices and font live in `config/munim.toml [synth]`; names in `data/synth/pools.json`, message templates in
  `data/synth/templates.json`, the corpus mix in `data/synth/plan.json`.
- Ground truth is **derived from `config/rules.toml` and the ledger state**, not hand-typed: an extension request is labelled
  `hold` only when the customer's oldest open invoice is overdue by more than `hold_overdue_days`; a payment without a reference
  is labelled with the oldest open invoice (FIFO); underpayment within tolerance is `accept` + `write_off` approval.
  `tests/test_synth.py` re-checks each label against the committed ledger and rules.
- UPI CSV and bank-statement PDF items carry several rows; each row is a claim in `truth.jsonl`, and the item decision is the
  most cautious of its claims (ask > hold > partial > accept). Referenced kinds always carry a remark in CSV/PDF so the label
  never relies on amount-guessing.
- Split: stratified per format, 60 % eval / 40 % dev (`eval_share`). `data/eval/FROZEN.json` holds sha256 of the eval inbound
  files, the ledger and `truth.jsonl`. Changing any of them later needs a new ADR that names FROZEN (the gate enforces this).
- Formats: WhatsApp export text (Hinglish, Hindi, Marathi, English), voice notes (Hindi, Marathi), handwritten slip photos
  (JPEG, Kalam font, noise + rotation), UPI collections CSV, text-layer statement PDF (ADR 0002: docling reads text-layer PDFs only).
- Every artefact is labelled synthetic: first line of text/CSV, PDF title + body line, a corner stamp on slips,
  `data/inbound/README.md`, and `data/synth/voice-manifest.json` for the TTS audio.

## Tools and licences
- reportlab 4.x (BSD) and Pillow (MIT-CMU) — dev dependencies, generator only; `invariant=1` keeps PDFs byte-stable.
- Kalam font (SIL OFL 1.1, Indian Type Foundry) bundled in `data/fonts/` with its licence text.
- edge-tts (LGPL-3.0, run via `uvx` only when `--tts` is passed) — not a dependency and not shipped; the generated MP3s are
  committed and reused (cache key = sha256 of voice + script), so tests and rebuilds are offline and deterministic.

## Consequences
- Rendering (JPEG, PDF) is deterministic per platform; tests compare two runs on the same machine, and compare truth + ledger
  byte-for-byte with the committed copy.
- Roll back = revert the commit; regenerate with `uv run python scripts/make_data.py`.
