# 0001: References, licences and languages

Status: accepted, 2026-12-03

## Context
Munim is a Track 1 ("Agentic Businesses in India") entry for the Superlinked x Geek Room Infer-a-Thon. The organisers ask
for a public repository under Apache-2.0 or MIT, a README that opens with Workflow / Input / Action / Proof, and use of SIE.

## Decision
- Licence: **Apache-2.0** for all code in this repository.
- Python >= 3.12 (sie-sdk 0.11.3 requires it), managed with uv; dependencies pinned in `uv.lock`.
- The SIE client wrapper (`munim/sie.py`) is adapted from the author's own earlier hackathon project (Apache-2.0): config-named
  models, one JSONL log line per call, a spend cap. Nothing is imported from that project at runtime.
- Prior art reviewed with `gh search repos` (receivables agent, UPI reconciliation, WhatsApp ordering agent): no maintained
  open-source project does receivables reconciliation for Indian distributors; the closest repos have <= 15 stars. Their ideas
  were read as background only; **no code was copied**.

## Dependencies (licence and last push checked 2026-12-03 with the GitHub API)

| Component | Use | Licence | Last push |
|---|---|---|---|
| `superlinked/sie` / `sie-sdk==0.11.3` | transcription, OCR, extraction, embeddings, reranking, guard | Apache-2.0 | 2026-12-03 |
| `anthropics/claude-agent-sdk-python` 0.2.189 | reply drafting (Claude via an existing login, no paid API key) | MIT | 2026-12-03 |
| `rapidfuzz` | lexical candidate generation for ledger matching | MIT | 2026-12-01 |
| `indic-transliteration` | Devanagari <-> Latin for customer names | MIT | 2026-12-03 |
| Kalam font (Google Fonts) | rendering synthetic handwritten slips (generator only) | SIL OFL 1.1 | 2026-12-03 |
| `edge-tts` | synthesising voice notes for the synthetic data set (generator only, not shipped or imported) | LGPL-3.0 (one file MIT) | 2026-12-01 |
| `pytest`, `ruff` | tests and lint (dev only) | MIT | - |

Generated audio and images are synthetic and labelled `synthetic` in their file names or metadata. No real customer data.

## Languages
- README and code comments: **English** (international judges). A short `README.ms.md` summary is kept as well.
- Approval inbox UI text: **English + Hindi** from `locales/en.json` and `locales/hi.json`. The target users are Indian
  distributors, so Hindi replaces the house default of Malay for the second UI language.
- Customer-facing replies follow the sender's language (Hindi, Marathi, English or Hinglish).

## Rollback
Revert the commit; nothing is deployed.
