# 0004: Reading inbound items and extracting typed records

Status: accepted, 2026-12-03. Evidence: `docs/evidence/extract.md` (`scripts/eval_extract.py`).

## Decision
- **One reader per format** (`munim/ingest/`): WhatsApp text is parsed locally (stamp → message date, sender); voice notes go
  to SIE Whisper, slip photos to SIE LightOnOCR, bank-statement PDFs to SIE docling (markdown table → credit rows); UPI CSV is
  read locally with header aliases from `config/lexicon.toml`. Every reader returns the same `Document`.
- **Record/replay for SIE** (`munim/sie_cache.py`): each answer is keyed by capability + model + input bytes and stored under
  `tests/fixtures/sie/`. Offline (`MUNIM_OFFLINE=1`, the gate and CI) only replays; a missing answer is an error, never a
  silent fallback. `scripts/record_sie.py --extract` records the corpus (USD 0.022 for the 21 media files, < 0.001 for
  extraction). Billing metadata and docling's layout tree are dropped from fixtures; text and markdown are kept.
- **Typed records** (`munim/records.py`): `PaymentClaim`, `CreditRequest`, `Dispute` dataclasses; amounts are float rupees,
  dates ISO, invoice refs canonical `INV-NNNN`, with per-field provenance (`sie` / `rule` / `row`).
- **SIE proposes, the normaliser decides** (`munim/extract.py`, `munim/normalize.py`): GLiNER2 schema extraction gives spans;
  money is taken from currency-marked or spoken amounts first, then GLiNER2's span if it parses and is not an invoice number.
  Hindi/Marathi/romanised number words, `12.4k`, `1,04,495.00`, Devanagari digits, relative days (`kal`, `परसों`) and all
  reference styles (`INV-1443`, `inv 1443`, `#1443`, `बिल क्र.`, Whisper's `नमबर`) are handled from word lists in config.
- **Payer hints** (`munim/payer.py`): self-introductions ("X से बोल रहा हूँ", "this is A from B"), signatures, chat sender, the
  slip heading and GLiNER2's payer span are all kept, most specific first; ledger matching (next step) scores every hint.
- **OCR clean-up**: LaTeX `$\text{…}$` wrappers removed; a Marathi slip that OCR returned in Gurmukhi is transliterated back
  to Devanagari (`indic-transliteration`); the synthetic-data label line becomes a `synthetic` flag.

## Findings
- On this corpus the `sie` and `rules` arms score the same for money, refs and dates. GLiNER2 alone mislabels payment modes
  ("UPI", "नकद") as payers and returned a server error (three retries) for three Hindi/Marathi voice transcripts. The error is
  recorded in the fixture so offline runs take the same path. SIE's value in this step is upstream: transcription, OCR and
  PDF tables.
- The word lists were written against the generator's phrasing and the dev split, so the accuracy is an upper bound.
- Known misses: a Marathi invoice number spoken in words (`चवदाशे एकतिस`), two numbers run together by Whisper, and voice
  notes that carry no date.

## Undo
Revert the commit; no data or frozen file changed (`data/eval/FROZEN.json` untouched).
