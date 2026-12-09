"""README numbers must come from docs/evidence/: every count "N/M" and dollar figure in README.md is found in an evidence file."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRACTION = re.compile(r"(?<![\w/.])(\d+/\d+)(?![\w/])")
DOLLARS = re.compile(r"\$\d+(?:\.\d+)?")


def _evidence() -> str:
    files = sorted((ROOT / "docs" / "evidence").rglob("*.md"))
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def _claims(text: str) -> set[str]:
    return set(FRACTION.findall(text)) | set(DOLLARS.findall(text))


def test_readme_numbers_are_in_evidence():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    evidence = _evidence()
    claims = _claims(readme)
    assert claims, "README states no measured counts"
    missing = sorted(c for c in claims if not re.search(rf"(?<![\d/.]){re.escape(c)}(?![\d/])", evidence))
    assert not missing, f"README numbers not in docs/evidence/: {missing}"


def test_readme_opens_with_track_lines():
    lines = [ln for ln in (ROOT / "README.md").read_text(encoding="utf-8").splitlines() if ln.strip()]
    # Event guide: «Start your README with four lines» — the four track lines come first, the title follows in the hero block.
    assert [ln.split(":**")[0] for ln in lines[0:4]] == ["- **Workflow", "- **Input", "- **Action", "- **Proof"]
    assert '<h1 align="center">Munim Payments Desk</h1>' in lines
    assert "Superlinked has permission to republish this project as an example." in lines


def test_claim_finder_sees_a_fake_number():
    assert "99/100" in _claims("blocked 99/100 and spent $9.99")
    assert "$9.99" in _claims("spent $9.99")
