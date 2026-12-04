# 0011: Demo video v2 (legible zoom, the voice note is heard)

Status: accepted, 2026-12-04

## Context
An outside read of video v1 found that each scene showed a whole case card, so the text was too small to read at 1080p; the Hindi
voice note was described but never heard; and the numbers scene ended on a self-graded sentence instead of the measured result.

## Decision
- **One case, one column.** `video/tangkap.py` frames a single column of the real desk per scene ("What Munim read" for the five
  cases, "What came in" for the voice note, the reply for the approval scene) at device scale 3, about 3x zoom with no downscaling.
  Empty paper below a column's last line is trimmed so the pan never drifts into blank space.
- **The voice note is played.** `video/susun.py` (`PLAY`) opens the voice-note scene with 4.6 s cut from the case's own synthetic
  file (`data/inbound/in-029-voice-hi.mp3`, 5.1 to 9.65 s: the "bill 1296, after 30 days" sentence), labelled synthetic, with an
  English gloss; the picture scrolls to the speech-to-text transcript while it plays and the narration starts after it.
- **Closing on the measured zero.** The closing card reads "0 payments booked to the wrong customer" (`docs/evidence/match.json`);
  the "not better" sentence is dropped from the film. The README, the deck and the form draft keep the plain comparison with the
  lexical baseline, so nothing is hidden.
- Rendering stays off the build host: `video/render-jauh.sh` (Hyperframes via `berat`, then loudness-normalised and pinned).

## Consequences
`tests/test_media.py` pins the clip, the closing line and the absence of the dropped sentence. Re-rendering still needs the local
narration cache (`video/work/`); only changed narration lines are re-voiced.
