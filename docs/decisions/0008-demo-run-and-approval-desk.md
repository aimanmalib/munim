# 0008 — Demo run, case files and the static approval desk

Status: accepted (P6)

## Context
Track 1 asks the demo to show 5 cases across 3 input formats and 2 languages, one messy reference matched, one unclear
case where the agent asks, one case held by a rule, and the final records plus the message. Money actions must wait for
a person. There is no server to deploy: the approval desk has to work as files in the repository.

## Decision
- **Demo set = a manifest, not copies.** `data/demo/cases.toml` lists seven synthetic inbound files (slip photo, WhatsApp
  text ×2, voice ×2, UPI export, bank PDF; Hindi, Hinglish, Marathi, English) and what each one shows. The files stay in
  `data/inbound/`, so the frozen eval hashes (`data/eval/FROZEN.json`) are untouched. A Marathi voice note asking for more
  days (in-028) was left out: speech to text heard «67 days», and the demo should not lead with a transcription slip
  (it remains in the eval set, where it counts against us).
- **`munim run`** (`munim/run.py`): every item goes read → extract → match → decide → guarded reply against one working
  copy of the book, and is written as `docs/evidence/demo/case-<id>.json` (the contract in `schemas/case.schema.json`,
  plus `id`, `shows`, `reasons_by_lang` for the desk and `inbound_text`). `cost.json` totals the SIE call log (state/,
  untracked) against `sie.budget_usd`; `README.md` beside them is generated from the same files.
- **Live once, replay forever.** The demo was run live once (SIE Serverless + Claude writer). Guard answers for the new
  reply texts were recorded as fixtures (`tests/fixtures/sie/guard`). `tests/test_demo.py` replays the run offline with
  a writer that returns the stored texts: records, matches, decisions, approvals and every guard verdict must come out
  identical, so the evidence cannot drift from the code.
- **Approval desk = two static pages** (`munim/desk.py` → `site/index.html` English, `site/hi.html` Hindi; `munim desk
  docs/evidence/demo` re-renders without network). Strings in `locales/{en,hi}.json` "desk"; look in `site/desk.css`;
  `site/desk.js` only filters by decision and keeps approve/reject in the browser (localStorage). Nothing is sent or
  posted from the page, and it says so. Messages are shown in the language they were written in; reasons in the desk's.
  The slip photo and voice note are linked from `data/inbound/` (`../data/...`), labelled synthetic.
- **Look.** A bahi-khata page: cool ledger paper, blue-black ink, the bahi's red double margin rule, the decision written
  sideways in that margin. Mukta (Latin + Devanagari) for the desk, Kalam for what customers wrote; both SIL OFL 1.1,
  self-hosted WOFF2 in `site/fonts/` with their licences. No backdrop-filter, no animation beyond control state colours.
- **Checked in WebKit** (`scripts/shoot_desk.py`): iPhone 13, 320 px and 1440 px, both languages; no sideways overflow,
  the filter and approve/undo pressed after scrolling. Report and screenshots in `docs/media/`.
- **Live eval rerun skipped** (plan's cut line «5 cases without live eval»): `docs/evidence/match.json` is already from
  recorded live SIE scores (ADR 0005); rerunning it would spend budget for the same numbers.

## Result (docs/evidence/demo/README.md)
Seven cases, five formats, four languages; decisions accept ×2, ask, hold, partial ×3. Eleven Claude replies, all passed the
guard; one (in-029, Hindi hold) passed only on the rewrite after the first draft was blocked. Two money actions wait for
approval (a 15-day extension, a ₹14 rounding write-off). SIE spend for the whole project after the run: see `cost.json`.

## Fix found on the way
The generated voice notes reported `synthetic: false`: MP3s carry no text label, and ingest only looked for one. Ingest
now also marks a voice note synthetic when the generator's manifest (`config [synth] voice_manifest`) names it and it sits
in `data/inbound/` (regression test in `tests/test_ingest.py`).

## Rollback
`git revert` the P6 commit; P1–P5 do not depend on `run.py`, `desk.py` or `site/`.
