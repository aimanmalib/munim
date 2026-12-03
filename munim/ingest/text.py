"""WhatsApp chat export (.txt): '[dd/mm/yy, hh:mm] Sender: message' lines; header comments start with '#'."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from . import Document

LINE = re.compile(r"^\[(\d{1,2})/(\d{1,2})/(\d{2,4}),\s*(\d{1,2}):(\d{2})\]\s*([^:]+?):\s*(.*)$")


def parse(raw: str) -> tuple[str, str | None, str | None]:
    """Return (message body, ISO date of the last message, sender). Lines without a stamp continue the previous message."""
    bodies, sent_on, sender = [], None, None
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = LINE.match(line.strip())
        if not m:
            bodies.append(line.strip())
            continue
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        y = y + 2000 if y < 100 else y
        sent_on = datetime(y, mo, d).date().isoformat()
        sender = m[6].strip()
        bodies.append(m[7].strip())
    return "\n".join(bodies), sent_on, sender


def read(path: Path) -> Document:
    body, sent_on, sender = parse(path.read_text(encoding="utf-8"))
    return Document(source=str(path), format="text", text=body, sent_on=sent_on, sender=sender, via="whatsapp")
