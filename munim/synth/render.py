"""Writes inbound items to disk: WhatsApp text, UPI CSV, text-layer bank statement PDF, handwritten slip PNG, TTS voice note.

Every artefact carries a visible or embedded "synthetic" label. Text, CSV, PDF and PNG are byte-deterministic for a seed;
voice notes come from an external TTS tool and are cached by the hash of (voice, script).
"""

from __future__ import annotations

import csv
import hashlib
import io
import random
import shutil
import subprocess
from pathlib import Path

from munim.synth.scenarios import indian

LABEL = "SYNTHETIC - generated test data"
CSV_HEAD = ["Date", "Time", "Transaction ID", "UTR", "Payer Name", "Payer VPA", "Amount (INR)", "Status", "Remarks"]
DEBITS = [("UPI/DR/{n}/SHOP RENT/HDFC/rent", 18000), ("NEFT DR-TRANSPORT CO-freight", 6400), ("BIL/ELECTRICITY BOARD/{n}", 3120)]


def write_text(path: Path, content: dict) -> None:
    path.write_text(f"# WhatsApp chat export ({LABEL})\n" + content["body"], encoding="utf-8")


def write_csv(path: Path, content: dict, seller_vpa: str) -> None:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([f"# UPI collections export for {seller_vpa} ({LABEL})"])
    w.writerow(CSV_HEAD)
    for r in content["rows"]:
        w.writerow([r["date"], r["time"], r["txn"], r["utr"], r["payer"], r["vpa"], f"{r['amount']:.2f}", "SUCCESS", r["remark"]])
    path.write_text(buf.getvalue(), encoding="utf-8")


def _narration(r: dict, rng: random.Random) -> str:
    bank = r["vpa"].split("@")[1].upper()
    if rng.random() < 0.6:
        return f"UPI/CR/{r['utr']}/{r['payer']}/{bank}/{r['remark'] or 'NA'}"
    return f"NEFT CR-{bank[:4]}0{rng.randint(100000, 999999)}-{r['payer']}-{r['remark'] or 'PAYMENT'}"


def _dmy(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}-{m}-{y}"


def statement_rows(content: dict, seed: int) -> list[list[str]]:
    rng = random.Random(seed)
    balance = rng.randint(40000, 160000)
    out = []
    debits = list(DEBITS)
    rng.shuffle(debits)
    for r in content["rows"]:
        if debits and rng.random() < 0.5:
            text, amt = debits.pop()
            balance -= amt
            out.append([_dmy(r["date"]), text.format(n=rng.randint(10**9, 10**10 - 1)), indian(amt) + ".00", "", indian(balance) + ".00"])
        balance += r["amount"]
        out.append([_dmy(r["date"]), _narration(r, rng), "", indian(r["amount"]) + ".00", indian(balance) + ".00"])
    return out


def write_pdf(path: Path, content: dict, seed: int, holder: str) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    st = getSampleStyleSheet()
    small = st["BodyText"].clone("small", fontSize=7.5, leading=9)
    rows = statement_rows(content, seed)
    body = [[Paragraph(c, small) if i == 1 else c for i, c in enumerate(row)] for row in rows]
    table = Table([["Date", "Narration", "Debit", "Credit", "Balance"], *body], colWidths=[58, 270, 60, 60, 66], repeatRows=1)
    table.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 7.5), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    doc = SimpleDocTemplate(str(path), pagesize=A4, invariant=1, title="Statement of account (synthetic)", author="munim synth")
    doc.build([Paragraph("Demo Co-operative Bank - Statement of Account", st["Title"]),
               Paragraph(f"Account holder: {holder} &nbsp; A/c: XXXXXX{seed % 10000:04d}", st["BodyText"]),
               Paragraph(LABEL, st["Italic"]), Spacer(1, 8), table])


def write_slip(path: Path, content: dict, font: Path, seed: int) -> None:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    rng = random.Random(seed)
    paper = (248, 244, 228)
    img = Image.new("RGB", (960, 120 + 84 * len(content["lines"])), paper)
    d = ImageDraw.Draw(img)
    for y in range(110, img.height, 84):
        d.line([(30, y), (930, y)], fill=(200, 210, 230), width=2)
    face = ImageFont.truetype(str(font), 46)
    ink = rng.choice([(28, 40, 120), (35, 35, 40), (20, 70, 140)])
    for i, line in enumerate(content["lines"]):
        d.text((50 + rng.randint(-8, 14), 40 + i * 84 + rng.randint(-5, 5)), line, fill=ink, font=face)
    d.text((660, img.height - 30), LABEL, fill=(150, 150, 150), font=ImageFont.truetype(str(font), 16))
    for _ in range(img.width * img.height // 60):
        x, y = rng.randrange(img.width), rng.randrange(img.height)
        g = rng.randint(150, 235)
        img.putpixel((x, y), (g, g, g - 10))
    img = img.filter(ImageFilter.GaussianBlur(0.6)).rotate(rng.uniform(-3.5, 3.5), expand=True, fillcolor=paper, resample=Image.BICUBIC)
    img.save(path, "JPEG", quality=82, optimize=False, progressive=False)  # phone photos arrive as JPEG


def voice_key(content: dict) -> str:
    return hashlib.sha256(f"{content['voice']}\n{content['script']}".encode()).hexdigest()


def write_voice(path: Path, content: dict, manifest: dict, allow_tts: bool) -> str:
    """Reuse the committed MP3 when its (voice, script) hash is unchanged; otherwise synthesise with edge-tts."""
    key = voice_key(content)
    if path.exists() and manifest.get(path.name) == key:
        return "cached"
    if not allow_tts:
        raise RuntimeError(f"{path.name}: voice note missing or stale and TTS disabled (run scripts/make_data.py --tts)")
    tool = shutil.which("edge-tts")
    cmd = [tool] if tool else ["uvx", "edge-tts"]
    subprocess.run([*cmd, "--voice", content["voice"], "--text", content["script"], "--write-media", str(path)],
                   check=True, capture_output=True, timeout=120)
    manifest[path.name] = key
    return "generated"
