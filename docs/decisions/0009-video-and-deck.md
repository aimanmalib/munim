# 0009: Demo video and deck

Status: accepted, 2026-12-03

## Context
The submission needs a short demo video and a deck. Both must show the real product and carry only numbers that exist in
`docs/evidence/`.

## Decision
- **Deck**: `deck/kandungan.json` is the only content file; a deck engine renders it to `deck/index.html` and `deck/deck.pdf`
  (vector PDF, fonts and images embedded, network blocked while printing). The engine refuses any number that is absent from the
  listed source files (README and `docs/evidence/*.md`). `deck/JANA.json` pins the sha256 of the content and of the PDF. Colours and
  type come from the approval desk (`site/desk.css`); `deck/tema.css` only maps the desk's tokens to the names the engine reads
  (accent = the bahi's red margin rule, one family: Mukta).
- **Video**: every picture is a capture of the real approval desk (`video/tangkap.py`, Playwright, 2x device scale); text cards are
  used only for the list of inbound formats, the seven red-team replies and the measured numbers. `video/skrip.json` holds the
  narration (`sari` = caption, `baca` = spoken form of numbers and acronyms); `video/susun.py` times each scene from the real voice
  length and writes `video/filem.json` + `video/index.tmpl`; the page is rendered with Hyperframes off the build host and
  loudness-normalised. `video/JANA.json` pins the sha256 of the final file; `video/demo.srt` repeats the burned-in captions.
- **Voice**: an AI clone of the author's own voice, labelled as such on the closing card and in the README.
- The capture and layout scripts are adapted from the author's BrokenSince entry (same author, Apache-2.0).

## Consequences
Changing a number means changing `docs/evidence/` first; the deck build then fails until the deck text matches. Re-rendering the
video needs the narration cache (`video/work/`, not committed); the committed `video/JANA.json` records what was rendered.
