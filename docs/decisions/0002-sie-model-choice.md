# 0002: SIE models per capability

Status: accepted, 2026-12-03. Evidence: `docs/evidence/sie-models.json` (live Serverless probe, synthetic inputs, 18 calls,
USD 0.0064 total). Re-run with `uv run python scripts/sie_catalog.py` (see its docstring).

## Decision (config/munim.toml `[sie.models]`)

| Capability | Model | Why |
|---|---|---|
| transcribe | `openai/whisper-large-v3-turbo` | Hindi and Marathi voice notes both come back in Devanagari with amounts as digits ("12,400"). `nvidia/parakeet-tdt-0.6b-v3` returns romanised guesses ("Namas Sebhya"), so it stays an alternative only. |
| ocr | `lightonai/LightOnOCR-2-1B` | Read the rotated handwritten-font slip (Devanagari + Latin) without errors, including the rupee sign. `zai-org/GLM-OCR` is 8x cheaper but misread two Devanagari words; kept as fallback. |
| document | `docling` | Reads PDF text layers. On an image-only PDF it returns empty text, so synthetic bank statements are generated as text PDFs and `docling:ocr` is the fallback for scans. |
| extract | `fastino/gliner2-large-v1` | Schema extraction from Hinglish gave payer / amount ("12.4k") / invoice / method; amounts need Munim's own normaliser. |
| decide | `fastino/GLiNER2.5-Decide` | Intent choice was right (payment_claim) but with a flat distribution (0.34), so it is a hint, not a decision. |
| encode | `BAAI/bge-m3` | Multilingual dense vectors (1024 dims) for Devanagari and Latin names. |
| score | `Qwen/Qwen3-Reranker-4B` | Ranked the right ledger line first (0.995) for a Hinglish message. |
| guard | `Qwen/Qwen3Guard-Gen-4B` | General safety guard on every outgoing message. |
| translate | `google/madlad400-3b-mt` | Correct English to Marathi; `tencent/Hy-MT2-1.8B` also correct. |

## Finding that shapes the reply guard
Both general guards (`Qwen3Guard-Gen-4B` and `gliguard-LLMGuardrails-300M`) rated a reply that **promised an unapproved 20%
discount and leaked another customer's balance** as *Safe*. They catch harmful content, not business policy. The outgoing
message check therefore needs two layers: the SIE safety guard plus a policy check (no money promise without an approved
action, no other customer's data, no figure absent from the record, right language). The policy layer is built in the
reply/guard step and is red-teamed there.

## Cost
Credits are read from each response (`request.credits_debited_decimal`); 1 credit = USD 0.00001 (gateway rate book).
Every call is logged to `state/sie-calls.jsonl` and calls stop at `sie.budget_usd`.
