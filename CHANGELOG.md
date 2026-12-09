# Changelog

## Infer-a-thon entry (9 Dec 2026)

- Read five inbound formats (WhatsApp text, voice note, slip photo, UPI CSV, bank statement PDF) in Hindi, Marathi, Hinglish and
  English with SIE transcription, OCR and document parsing, into typed records.
- Ledger matching with confidence (identifiers, cross-script names, SIE encode + rerank); ask when unsure.
- Rule-based decisions (accept / partial / hold / ask) with written reasons; money actions queued as pending approvals.
- Replies in the sender's language, checked by SIE Qwen3Guard and a policy layer; rewrite once, then hold.
- Live demo run, static bilingual approval desk (`site/`), frozen synthetic eval split and evidence in `docs/evidence/`.
