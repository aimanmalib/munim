"""One inbound item as a case document (schemas/case.schema.json): records, matches, decision, reasons, messages, approvals.

The approval-queue page and the demo evidence are both rendered from this shape. Reasons are written in `lang`
(locales/), structured reasons stay alongside so nothing has to be parsed back out of a sentence.
"""

from __future__ import annotations

from . import decide, ingest, match
from .book import Book
from .decide import Decision
from .match import Match
from .records import Record


def build(doc, recs: list[Record], matches: list[Match], decisions: list[Decision], messages: list[dict] | None = None,
          lang: str | None = None) -> dict:
    lang = lang or doc.language
    reasons: list[str] = []
    for m, d in zip(matches, decisions, strict=True):
        reasons += match.explain(m, lang) + decide.explain(d, lang)
    return {
        "source": doc.source,
        "synthetic": doc.synthetic,
        "input_format": doc.format,
        "language": doc.language,
        "records": [r.to_dict() for r in recs],
        "matches": [{"candidate": m.customer or (m.candidates[0].customer if m.candidates else None),
                     "confidence": m.confidence, "status": m.status} for m in matches],
        "decision": decide.combine(decisions),
        "decisions": [d.to_dict() for d in decisions],
        "reasons": list(dict.fromkeys(reasons)),
        "messages": messages or [],
        "approvals": [a for d in decisions for a in d.approvals],
    }


def run(path, book: Book, arm: str | None = None, use_sie: bool = True):
    """Read one inbound file and decide every record in it against the run's book: (doc, records, matches, decisions)."""
    from .extract import extract

    doc = ingest.read(path)
    recs = extract(doc, use_sie=use_sie)
    ms = [match.match(r, arm) for r in recs]
    return doc, recs, ms, [decide.decide(r, m, book) for r, m in zip(recs, ms, strict=True)]
