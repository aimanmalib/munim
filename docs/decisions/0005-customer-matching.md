# 0005: Matching a record to a ledger customer

Status: accepted, 2026-12-03. Evidence: `docs/evidence/match.md` (`scripts/eval_match.py`).

## Decision
- **Identifiers first** (`munim/match.py`): a UPI handle or phone on file is the customer (score 1.0); an invoice number
  points to its owner (0.95). When any customer is pinned this way, customers that only match by name are scaled by
  `match.unidentified_factor` (0.8), so a shared nickname ("Sunil ji" is two shops) cannot outvote an invoice number.
- **Cross-script names** (`munim/names.py`): every payer hint is compared with every way the book writes the customer (firm
  and owner, Latin and Devanagari, nicknames). Devanagari is transliterated (Harvard-Kyoto, `indic-transliteration`) and
  both scripts go through one phonetic fold from `config/lexicon.toml [names]`; `rapidfuzz` scores the keys. Bank rows cut
  surnames to an initial ("RAHUL S"); an initial expands only when the spelled-out words already match
  (`names.initial_anchor`), otherwise "SAMEER P" read as "Singh Provision". Per customer, hint scores are averaged.
- **SIE** (`munim/semantic.py`): `BAAI/bge-m3` vectors add the nearest names to the shortlist (cross-script recall);
  `Qwen/Qwen3-Reranker-4B` reads the shortlist once per hint. Its scores are well ordered but not calibrated ("SACHIN M"
  tops the list at 0.25), so they are divided by the shortlist's best score, never by less than `match.sie.rel_floor`
  (0.2), which keeps an all-unlikely shortlist (unknown sender) low. Name evidence in the `sie` arm = 0.5 lexical + 0.5
  relative rerank.
- **Reranker input** (probe on four names, recorded in this ADR, not in fixtures): the bare name as written separated
  shops cleanly; a yes/no instruction or "find the shop whose name matches…" made the reranker call most shops relevant.
  Bank/UPI rows get a one-line hint that surnames may be cut to an initial (lifted "SACHIN M" from 0.01 to 0.25 at rank 1).
  Shop profiles lead with the owner's name; a firm-first profile was tried and produced one wrong match, so it was dropped.
- **Status** = `matched` when the top confidence ≥ `matched_min` and leads the runner-up by ≥ `margin_min`; `ambiguous` when
  the top is ≥ `ambiguous_min` but not clear; else `no_match`. Thresholds per arm are tuned on the **dev split only**
  (`scripts/eval_match.py --tune`): the dev split is small, so many triples tie; the tuner takes the optimal triple nearest
  the per-parameter median of all optimal triples. A test re-runs the tuner and fails if config drifts from it.
- **Arm Munim runs** = `sie` (`match.arm`). It ties the lexical baseline on dev (56/56 correct each) and on the frozen eval
  it matches the baseline on top-1, while labelling one OCR-damaged "Gupta" slip `no_match` where the baseline says
  `ambiguous` (both make Munim ask). It is kept as the default because the reranker is the safety net for spellings the
  fold rules do not cover; `baseline` is one config line away.
- **Explanations**: reasons are structured (`{"code": ..., params}`) and rendered from `locales/en.json` / `locales/hi.json`
  (`munim/i18n.py`; other languages fall back to `languages.fallback_locale`).

## Honest limits
- Design iterations looked at misses on both splits before thresholds were tuned on dev. The corpus is synthetic and
  small; the eval table is a sanity check, not a benchmark.
- On this corpus SIE does not beat the cross-script lexical baseline; `sie_only` (reranker alone) is weaker on truncated
  bank names. The evidence file says so.
- SIE spend for recording (encode + rerank for every dev/eval record, probes included): about USD 0.009.

## Re-recording
Online (no `MUNIM_OFFLINE`), `uv run python scripts/eval_match.py --tune` calls SIE for every record that has no fixture yet
and stores the answers under `tests/fixtures/sie/{encode,score}`; offline runs replay them.

## Rollback
Set `match.arm = "baseline"` (no SIE calls for matching), or revert the commit.
