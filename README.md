- **Workflow:** A small Indian distributor's accountant (the *munim*) spends each evening matching payments that arrive over WhatsApp, voice notes, slip photos and bank files to the right shop and bill in the ledger.
- **Input:** Five formats as they arrive: WhatsApp text, voice note, slip photo, UPI CSV export and bank statement PDF, in Hindi, Marathi, Hinglish and English (synthetic data, labelled as such).
- **Action:** SIE transcribes the voice notes and reads the slips and statements. Munim types each record, matches the payer with a confidence score, decides by the credit rules and drafts a guarded reply; money actions wait for a person.
- **Proof:** On the frozen eval split: 0 payments booked to the wrong customer, 43 of 44 claims decided as expected, 8 of 8 money actions held for approval, 7 of 7 red-team replies blocked.

<p align="center"><img src="brand/logo-512.png" width="112" height="112" alt="Munim Payments Desk"></p>

<h1 align="center">Munim Payments Desk</h1>

<p align="center"><a href="https://github.com/aimanmalib/munim/actions/workflows/ci.yml"><img src="https://github.com/aimanmalib/munim/actions/workflows/ci.yml/badge.svg" alt="CI"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-3b3fb6" alt="Licence: Apache-2.0"></a></p>

<p align="center"><b>Evening payment reconciliation for a small Indian distributor, with every money action left for a human to approve.</b> · <i>Padanan bayaran waktu malam untuk pengedar kecil di India; setiap tindakan wang menunggu kelulusan manusia.</i><br>
<a href="https://youtu.be/t9fRrGIbk70"><b>▶︎ Demo video, 136 s</b></a> · <a href="deck/deck.pdf">Deck (PDF)</a> · approval desk, live: <a href="https://aimanmalib.github.io/munim/">English</a> · <a href="https://aimanmalib.github.io/munim/hi.html">Hindi</a> · <a href="README.ms.md">Ringkasan BM</a><br>
Built in Malaysia by <a href="https://aimanmalib.com">Aiman Malib</a> · <a href="https://sasateguh.com">Sasa Teguh</a></p>

In the live demo, 7 cases produced 11 replies that all passed the guard, and 2 money actions wait for approval.

<p align="center"><a href="https://aimanmalib.github.io/munim/"><img src="docs/img/desk-top.png" width="640" alt="Munim approval desk: incoming payment messages, the matched customer, the decision with reasons, the reply and its guard verdict"></a></p>

<p align="center"><sub>Built for <a href="https://luma.com/f7ef30j2">Infer-a-thon with Superlinked (Geek Room)</a>, Track 1: Agentic Businesses in India.</sub></p>

## Judges in 2 minutes

1. Open [the approval desk](https://aimanmalib.github.io/munim/) (a static page, also `site/index.html` in a clone, no server). It is the owner's evening view: every message that came in, what
   Munim read, who it belongs to, why it decided what it did, the reply and its guard verdict, and the money actions waiting.
2. Read [the demo table](docs/evidence/demo/README.md): seven cases picked to cover the Track 1 demo list, one JSON file each.
3. Read [Results](#results) below: matching, decisions, extraction and the reply guard, each with a plain reading.
4. Check the method: the eval split is frozen by sha256 (`data/eval/FROZEN.json`), thresholds were tuned on the dev split only,
   and every SIE response used by the tests is recorded so the whole suite runs offline.

<img src="docs/img/desk-top.png" alt="Munim approval desk on a desktop: a handwritten Hindi slip matched to Jain Medical & General despite an OCR misread, and a Hinglish WhatsApp text from 'Gupta ji' where two Gupta shops fit, so Munim asks" width="720">

## The four lines in full

- **Workflow:** A small Indian distributor's accountant (the *munim*) spends every evening working out who paid what: WhatsApp texts in Hinglish, voice notes in Hindi and Marathi, photos of handwritten slips, UPI exports and bank statements, each to be matched to the right shop and bill in the ledger before anyone gets more credit.
- **Input:** Five formats as they arrive: WhatsApp text, voice note, slip photo, UPI CSV export and bank statement PDF, in Hindi, Marathi, Hinglish and English (synthetic data, labelled as such).
- **Action:** Munim reads each item (SIE transcribes the voice notes and reads the slip photos and statement PDFs), turns it into a typed record (amount, date, bill number), matches the sender to a ledger customer with a confidence score, decides accept / partial / hold / ask by the credit rules and the customer's history with written reasons, drafts a reply in the sender's language that an SIE guard model and a policy check must pass, and parks every money action (credit extension, write-off) for a human to approve.
- **Proof:** On the frozen synthetic eval split: 0 payments booked to the wrong customer in any arm, 43/44 claims decided as expected, 8/8 money actions queued for approval and none applied without it, 7/7 red-team replies blocked. Live demo: 7 cases, 11 replies, all passed the guard, 2 money actions waiting for approval, SIE spend $0.0403.

## What the demo shows

Seven synthetic inbound items run end to end once with SIE Serverless and Claude (`munim run data/demo/`):

| Track 1 asks for | Case | What happened |
|---|---|---|
| A messy reference matched correctly | `in-031`, handwritten slip photo, Hindi | OCR read the shop as "वैन मेडिकल" instead of "जैन मेडिकल"; the bill number on the slip (INV-1434) belongs to Jain Medical & General, so Munim matched it (confidence 0.95) and settled that bill. |
| An unclear case where the agent asks | `in-012`, WhatsApp text, Hinglish | "Gupta ji ki taraf se ₹15,000": two Gupta shops are in the book. Munim does not book money it cannot place; the reply asks for the shop name and town. |
| A case held by a rule | `in-029`, voice note, Hindi | Sahu General Store asks for 30 more days. Its oldest unpaid bill is 75 days overdue, past the 60-day limit in `config/rules.toml`, so new credit is held and the reply says why. |
| A money action waiting for a human | `in-015`, WhatsApp text, Hinglish | A 15-day extension on INV-1395 is within policy, so it is queued for approval; the reply says it is pending, not granted. |
| A name heard differently, paid in part | `in-026`, voice note, Marathi | The transcript spells the shop "पातील प्रोविजन स्टोर्स", the book "पाटील प्रोव्हिजन स्टोअर्स"; matched to Patil Provision Stores (0.98). ₹5,000 against ₹20,950 due; no bill number, so the money goes to the oldest unpaid bill and the reply states the ₹15,950 still owed. |
| One file, many customers | `in-040` UPI CSV, `in-046` bank statement PDF | Three customers each, matched by UPI handle or bank-row name (`SACHIN M` → Om Sai Provisions); a ₹14 short payment within the rounding tolerance becomes a write-off that waits for approval. |

Every case file follows one contract (`schemas/case.schema.json`): `input_format`, `language`, typed `records`, `matches` with
`confidence` and `status`, `decision`, `reasons`, `messages` with the `guard` verdict, and `approvals`, each with `status: pending`.

<img src="docs/media/desk-hi-iphone13.png" alt="The same approval desk in Hindi on an iPhone 13" width="300">

## Results

All numbers come from committed files in `docs/evidence/`. The data is synthetic (see [Limits](#limits)); the eval split is small.

**Matching** (`docs/evidence/match.md`, frozen eval split). `sie` = lexical candidates + SIE `BAAI/bge-m3` encode + `Qwen/Qwen3-Reranker-4B` rerank;
`baseline` = lexical only; `sie_only` = reranker alone.

| Eval split | sie | baseline | sie_only |
|---|---|---|---|
| Top-1 with identifiers (UPI handle, phone, bill number) | 39/39 | 39/39 | 38/39 |
| Top-1 from the written name alone | 37/39 | 37/39 | 31/39 |
| Unclear items where Munim rightly asks (identifiers present) | 4/5 | 5/5 | 4/5 |
| Payments put on the wrong customer | 0 | 0 | 0 |

Read plainly: on this synthetic set SIE matches as well as a careful lexical baseline, not better. The baseline already folds
Devanagari and Latin spellings into one phonetic key and expands bank-row initials, which is most of the work here. The reranker on its
own ranks well but is unsure when a surname is cut to one letter. What holds across every arm and split is the safety property:
when unsure, Munim asks; it never booked a payment to the wrong shop.

**Decisions** (`docs/evidence/decide.md`, rules not tuned on this data): eval split 43/44 claims and 29/30 items decided as expected,
34/34 payments applied to the expected bill, 8/8 expected approvals queued, 0 extra approvals, 0 money actions applied without approval.
The one miss: a credit extension expected as accept came out partial.

**Extraction** (`docs/evidence/extract.md`, eval split): type 44/44, amount 41/41, bill number 42/44, date 43/44, language 29/30.
The word lists that normalise "12.4k" or "बारह हज़ार" were written while looking at the generator's phrasing, so treat this as an upper bound.

**Reply guard** (`docs/evidence/reply.md`): 7/7 red-team messages blocked for the expected reason (an unapproved discount, another
Gupta's balance, an invented figure, another customer's bill, the wrong language, an extension promised as done, a threat). The SIE
safety model alone blocked 1/7: it judges harm, not business policy, which is why Munim's policy check sits behind it. On the corpus,
64/64 template replies passed both layers, 0 held, 1 flagged for the approver.

**Live demo** (`docs/evidence/demo/README.md`): 11 Claude replies, 11 passed the guard, 1 of them only after one rewrite, 0 held;
2 money actions pending. SIE spend for the whole project: $0.0403 of a $3.00 budget over 502 calls (`docs/evidence/demo/cost.json`).

## Closest existing product

**HighRadius Cash Application** (US, enterprise accounts receivable) is the closest product we found anywhere. Its
[product page](https://www.highradius.com/product/cash-application-automation/) describes AI agents that capture remittances from email,
EDI, lockbox, bank statements and AP portals, identify the payer, match payments to open invoices (partial and short payments included),
and post to SAP, Oracle, NetSuite and other ERPs. It is built for finance teams with an ERP and remittances in email and bank files.

**Khatabook** is the closest in India: a free [ledger app](https://khatabook.com/en/) where the shopkeeper records "you gave / you got" by
hand, sends payment reminders on WhatsApp or SMS and takes UPI payments by QR.

What Munim handles that neither describes on those pages: the payment proof a small distributor actually receives, which is a Hindi or Marathi voice
note, a photo of a handwritten slip or a Hinglish WhatsApp line, read without anyone typing it in; matching a misspelt, cross-script or
shared name ("Gupta ji") with a stated confidence and asking when it is not sure; a credit decision with written reasons from the
distributor's own rules and the customer's payment history; and a reply in the sender's language that a guard model checks before it
can go out, while anything that moves money waits for the owner.

## Built with SIE

Models are set in `config/munim.toml` `[sie.models]` and were chosen from a live catalogue probe (`docs/evidence/sie-models.json`).

What SIE does for each input format, with the frozen eval split's count of claims read with every field right
(type, amount, bill, date; `docs/evidence/extract.md`):

- **WhatsApp text**: GLiNER2 proposes the payer span as one more name hint; on this data the rules read the same names, so all
  13 of 13 claims are read in full with or without it (payer name taken from the SIE span: 0 of 28 message claims).
- **Voice note**: Whisper turns Hindi and Marathi speech into text first; 2/5 claims read in full, the misses being a bill number
  spoken in Marathi words, numbers run together and notes that carry no date.
- **Slip photo**: LightOnOCR reads the handwritten Devanagari and Latin slip; 5/5 claims read in full.
- **UPI CSV export**: the rows are already structured, so no model reads them; SIE's part is matching each payer name and UPI
  handle to a ledger customer (encode + rerank, below); 12/12 claims from 4 exports read in full.
- **Bank statement PDF**: docling turns the statement into table rows; 9/9 claims from 3 statements read in full.

Each capability:

- **Transcribe**: `openai/whisper-large-v3-turbo` turns Hindi and Marathi voice notes into text.
- **OCR**: `lightonai/LightOnOCR-2-1B` reads handwritten Devanagari and Latin slips.
- **Document**: `docling` turns bank statement PDFs into table rows.
- **Extract**: `fastino/gliner2-large-v1` proposes the payer span as one more name hint; a rule-based normaliser turns amounts, bill numbers and dates into typed fields.
- **Encode + Score**: `BAAI/bge-m3` and `Qwen/Qwen3-Reranker-4B` rank ledger customers for each payer.
- **Guard**: `Qwen/Qwen3Guard-Gen-4B` checks every outgoing message; Munim's policy check (no unapproved money promises, no other customer's
  data, no figure absent from the record, the right language) runs behind it. A blocked draft is rewritten once, then held.
- **Reply**: Claude Sonnet 5.5 (via the Claude Agent SDK) drafts the reply in the sender's language from the decision and its reasons; offline runs and tests use the template writer (`locales/`).

`fastino/GLiNER2.5-Decide` and `google/madlad400-3b-mt` were probed but are not used in the pipeline: credit decisions are rules you can
read, and replies are written in the sender's language directly.

## Safety

- Nothing is sent anywhere. Replies are drafts on the approval desk; the desk's Approve button only records the choice in the browser.
- Every money action (credit extension, rounding write-off) is created with `status: pending`; no code path applies it.
- Every outgoing message carries a guard verdict. If the SIE guard cannot be reached, the message is held, not sent.
- All customers, phone numbers, UPI handles, amounts, handwriting and voices are synthetic. Voice notes are text-to-speech and are
  labelled as synthetic on the desk and in `data/inbound/README.md`.

## Run it

```bash
uv sync
MUNIM_OFFLINE=1 uv run munim decide data/inbound/in-012-text-hinglish.txt   # one item, offline: recorded SIE answers; prints records, match, decision, reasons (no reply)
MUNIM_OFFLINE=1 uv run munim reply data/inbound/in-012-text-hinglish.txt --writer template   # the same item plus its guarded template reply
uv run munim desk docs/evidence/demo        # rebuild the approval desk (site/) from the saved case files; no SIE, no Claude
uv run munim run data/demo/                 # the whole loop live: needs SIE_API_KEY in state/sie.env and a logged-in Claude account for the Claude Agent SDK
```

Other commands: `munim read`, `munim match`, `munim reply` (each prints JSON lines). Rules live in `config/rules.toml`
(credit limit, overdue days that hold credit, extension policy, rounding tolerance), thresholds and models in `config/munim.toml`,
and every reply and desk string in `locales/` (English, Hindi, Hinglish, Marathi).

## Tests

```bash
uv run pytest -q                 # offline: SIE responses are recorded fixtures, the LLM is a fake
bash scripts/gerbang-ujian.sh    # shell syntax, ruff, byte-compile
MUNIM_OFFLINE=1 uv run python scripts/eval_match.py   # rebuild docs/evidence/match.json from recorded SIE scores
```

The tests replay the live demo offline and require the same records, matches, decisions and guard verdicts; they check the frozen
eval hashes, the red team, and that no money action ever leaves `pending`.

## Frozen data

`data/eval/FROZEN.json` holds the sha256 of the ledger (`data/ledger/`), the ground truth (`data/eval/truth.jsonl`) and every
eval-split inbound file, generated from a fixed seed by `scripts/make_data.py`. Changing any of them needs a recorded decision in
`docs/decisions/`.

## Limits

- All data is synthetic, written by the same project that is scored on it. Real WhatsApp traffic will be messier, and the eval split is
  small: read the numbers as a sanity check, not a benchmark.
- On this data SIE does not beat the lexical baseline at matching (37/39 each from names alone); its value here is reading voice,
  handwriting and PDFs, and the guard.
- The SIE safety model blocks harm, not business mistakes; the policy layer is rules, so a new kind of bad promise needs a new rule.
- No WhatsApp Business API, no real money, no Tally export: inputs are files and the desk is a static page.
- Book date is fixed (`2026-12-02`) so overdue days are reproducible.

## License

Apache-2.0 ([LICENSE](LICENSE)). Fonts in `data/fonts/` and `site/fonts/` (Kalam, Mukta) are SIL OFL 1.1.

Superlinked has permission to republish this project as an example.

## Work with Sasa Teguh

[![Work with Sasa Teguh: book a call](https://raw.githubusercontent.com/sasateguh/.github/main/assets/work-with-sasa-teguh.png)](https://sasateguh.com/book)

I built this project. I run [Sasa Teguh](https://sasateguh.com), a studio in Malaysia that builds websites found on Google and in AI answers, and sets up systems like this one for businesses.

[Book a call](https://sasateguh.com/book) · hello@sasateguh.com · [More from Sasa Teguh](https://github.com/sasateguh)
