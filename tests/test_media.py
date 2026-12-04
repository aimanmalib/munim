"""Deck and video stay tied to what was rendered and to docs/evidence/.

- deck/JANA.json and video/JANA.json pin the sha256 of the PDF and the MP4 that are committed.
- Every count "N/M" in the deck text, the video (narration and text cards) and the form draft is found in docs/evidence/.
- The README's "Demo video, N s" matches the rendered length.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from test_readme import _claims, _evidence

ROOT = Path(__file__).resolve().parents[1]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _missing(text: str) -> list[str]:
    evidence = _evidence()
    return sorted(c for c in _claims(text) if not re.search(rf"(?<![\d/.]){re.escape(c)}(?![\d/])", evidence))


def test_deck_pdf_is_the_rendered_one():
    jana = json.loads((ROOT / "deck" / "JANA.json").read_text(encoding="utf-8"))
    assert jana["sha256_pdf"] == _sha(ROOT / jana["pdf"])
    assert jana["kandungan"]["sha256"] == _sha(ROOT / jana["kandungan"]["fail"])


def test_video_is_the_rendered_one():
    jana = json.loads((ROOT / "video" / "JANA.json").read_text(encoding="utf-8"))
    mp4 = ROOT / "video" / "demo.mp4"
    assert jana["sha256_mp4"] == _sha(mp4)


def test_readme_video_length_matches_render():
    jana = json.loads((ROOT / "video" / "JANA.json").read_text(encoding="utf-8"))
    head = "\n".join((ROOT / "README.md").read_text(encoding="utf-8").splitlines()[:25])
    m = re.search(r"Demo video, (\d+) s", head)
    assert m, "README head has no 'Demo video, N s' link"
    assert abs(int(m.group(1)) - float(jana["ukur"]["tempoh_video"])) <= 1


def test_deck_video_and_form_numbers_are_in_evidence():
    deck = (ROOT / "deck" / "kandungan.json").read_text(encoding="utf-8")
    narration = " ".join(b["sari"] for b in json.loads((ROOT / "video" / "skrip.json").read_text(encoding="utf-8"))["baris"])
    narration += "\n" + (ROOT / "video" / "index.tmpl").read_text(encoding="utf-8")  # text cards
    form = (ROOT / "docs" / "hantar" / "FORM.md").read_text(encoding="utf-8")
    assert _claims(deck) and _claims(narration) and _claims(form)
    assert not _missing(deck + "\n" + narration + "\n" + form)


def test_number_check_catches_a_fake_figure():
    assert _missing("blocked 6/7 replies") == ["6/7"]


def test_video_v2_plays_the_voice_note_and_closes_on_the_measured_zero():
    """v2: the original Hindi voice note is heard (with its transcript on screen), the film closes on '0 payments booked to the
    wrong customer', and the self-graded 'not better' line is gone from the narration and the cards."""
    skrip = json.loads((ROOT / "video" / "skrip.json").read_text(encoding="utf-8"))
    tmpl = (ROOT / "video" / "index.tmpl").read_text(encoding="utf-8")
    filem = json.loads((ROOT / "video" / "filem.json").read_text(encoding="utf-8"))
    spoken = " ".join(b["sari"] + " " + b.get("baca", "") for b in skrip["baris"])
    assert "not better" not in spoken and "not better" not in tmpl
    clip = re.search(r'<audio id="in-[a-z0-9]+" class="clip" src="(assets/[^"]+\.mp3)"', tmpl)
    assert clip and (ROOT / "video" / clip.group(1)).is_file()
    assert "{{dengar}}" in tmpl and "1296" in filem["teks"]["dengar"]
    assert "{{hasil}}" in tmpl and filem["teks"]["hasil"].startswith("0 payments booked to the wrong customer")
