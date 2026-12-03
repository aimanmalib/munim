# AI use

## In the product (what runs when you use Munim)

| Model | Where | What it does |
|---|---|---|
| Claude Sonnet 5.5 (`claude-sonnet-5-5`, Claude Agent SDK) | `munim/writers.py`, `munim/reply.py` | Drafts the reply to each sender in their language from the decision and its reasons. Offline runs and tests use the template writer (`locales/`). |
| SIE `openai/whisper-large-v3-turbo` (Transcribe) | `munim/ingest/audio.py` | Hindi and Marathi voice notes to text. |
| SIE `lightonai/LightOnOCR-2-1B` (OCR) | `munim/ingest/image.py` | Handwritten slip photos to text. |
| SIE `docling` (Document) | `munim/ingest/pdf.py` | Bank statement PDFs to table rows. |
| SIE `fastino/gliner2-large-v1` (Extract) | `munim/extract.py` | Payer span and fields; a rule-based normaliser types amounts, bill numbers and dates. |
| SIE `BAAI/bge-m3` (Encode) + `Qwen/Qwen3-Reranker-4B` (Score) | `munim/semantic.py`, `munim/match.py` | Rank ledger customers for each payer, combined with lexical and identifier evidence into a confidence. |
| SIE `Qwen/Qwen3Guard-Gen-4B` (Guard) | `munim/guard.py` | Safety verdict on every outgoing message; Munim's policy check runs behind it. |

Model output never moves money: credit decisions are rules in `config/rules.toml`, every money action is created as `pending`,
and a reply without a passing guard verdict is held. Nothing is sent to anyone; replies are drafts on the approval desk.

## In building it

- Code, tests, synthetic data generators, documentation and the approval desk were written with Claude Code (Claude Opus 5.5),
  directed and reviewed by the author. Technical decisions and their reasons: `docs/decisions/`.
- The synthetic voice notes are text-to-speech, not real people, and are labelled synthetic. Slip images are drawn with the Kalam
  font (SIL OFL 1.1).
- The demo video (`video/demo.mp4`) is narrated by an AI clone of the author's own voice and shows captures of the real approval
  desk; the deck (`deck/deck.pdf`) is rendered from `deck/kandungan.json`, whose numbers must exist in `docs/evidence/`.
- Every number in the README comes from committed files in `docs/evidence/`; none is written by hand.
