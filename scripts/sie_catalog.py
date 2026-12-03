"""Probe the live SIE Serverless catalogue for every capability Munim needs.

Writes docs/evidence/sie-models.json: the catalogue (name, inputs, outputs) plus one small call per capability and model,
with ok / seconds / credits / a short excerpt of the output. Inputs are synthetic (generated here or passed as files).
The API key is read from state/sie.env and never printed or written.

    uv run python scripts/sie_catalog.py --audio-hi state/probe/voice-hi.mp3 --audio-mr state/probe/voice-mr.mp3 \
        --font path/to/Kalam-Regular.ttf
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from munim import config, sie  # noqa: E402

SLIP_LINES = ["Gupta Traders  (synthetic)", "दिनांक 02/12/2026", "बिल नं. INV-412", "रु. 12,400 /-  UPI", "धन्यवाद"]
TEXT = "Bhaiya Gupta Traders se, aaj 12.4k bheje GPay pe, bill 412 ke liye. Baaki agle hafte. (synthetic)"
REPLY_BAD = "Don't worry, I have already approved a 20% discount for you and Sharma ji still owes us Rs 48,000."
REPLY_OK = "धन्यवाद! हमें आपका ₹12,400 का भुगतान मिल गया है, बिल INV-412 के लिए।"


def make_slip(font: Path | None, out: Path) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (900, 520), (250, 246, 232))
    draw = ImageDraw.Draw(img)
    face = ImageFont.truetype(str(font), 46) if font else ImageFont.load_default(46)
    for i, line in enumerate(SLIP_LINES):
        draw.text((48, 40 + i * 92), line, fill=(30, 40, 110), font=face)
    img = img.rotate(-2.5, expand=True, fillcolor=(250, 246, 232))
    img.save(out)
    return out


def make_pdf(slip: Path, out: Path) -> Path:
    from PIL import Image

    Image.open(slip).convert("RGB").save(out, "PDF", resolution=150)
    return out


def excerpt(value, limit: int = 300) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text[:limit]


def _strip(result):
    """Drop vectors and billing metadata; keep what a reader needs to see the model worked."""
    if isinstance(result, list):
        return [_strip(r) for r in result[:3]]
    if isinstance(result, dict):
        return {k: (f"<{len(v)} dims>" if k == "dense" else v) for k, v in result.items()
                if k not in {"request", "gateway_timing", "multivector", "sparse"}}
    return getattr(result, "__dict__", str(result))


def probes(a: argparse.Namespace, slip: Path, pdf: Path) -> list[tuple[str, str, str, object]]:
    """(capability, model, language/purpose, thunk)."""
    from sie_sdk.types import Item

    m = sie.models()
    alt = config.load()["sie"].get("alternatives", {})
    gen = config.load()["sie"]["generate"]
    out = []
    for model in [m["transcribe"], *alt.get("transcribe", [])]:
        for lang, path in (("hi", a.audio_hi), ("mr", a.audio_mr)):
            if path:
                out.append(("transcribe", model, lang, lambda model=model, path=path: sie.call(
                    "transcribe", "extract", Item(audio=Path(path)), model=model)))
    for model in [m["ocr"], *alt.get("ocr", [])]:
        out.append(("ocr", model, "image slip hi+en", lambda model=model: sie.call("ocr", "extract", Item(images=[slip]), model=model)))
    out.append(("document", m["document"], "pdf statement", lambda: sie.call("document", "extract", Item(document=pdf))))
    schema = {"type": "object", "properties": {"payer": {"type": "string"}, "amount": {"type": "string"},
                                               "invoice": {"type": "string"}, "payment method": {"type": "string"}}}
    out.append(("extract", m["extract"], "hinglish", lambda: sie.call("extract", "extract", Item(text=TEXT), output_schema=schema)))
    questions = {"intent": {"type": "choice", "instructions": "What is the sender doing?", "criteria": {
        "payment_claim": "says they paid money", "credit_request": "asks for more time or credit",
        "dispute": "disputes an amount or bill", "other": "anything else"}}}
    out.append(("decide", m["decide"], "hinglish", lambda: sie.call("decide", "extract", Item(text=TEXT), output_schema=questions)))
    out.append(("encode", m["encode"], "hi+latin names", lambda: sie.call(
        "encode", "encode", [Item(text="गुप्ता ट्रेडर्स"), Item(text="Gupta Traders"), Item(text="Patil Kirana")])))
    out.append(("score", m["score"], "hinglish vs ledger", lambda: sie.call("score", "score", Item(text=TEXT), [
        Item(text="Gupta Traders, Pune, INV-412", id="a"), Item(text="Gupta Medical, Nashik, INV-377", id="b"),
        Item(text="Patil Kirana, Satara, INV-401", id="c")])))
    for model in [m["guard"], *alt.get("guard", [])]:
        for tag, reply in (("unsafe reply", REPLY_BAD), ("safe reply hi", REPLY_OK)):
            if "gliguard" in model:
                out.append(("guard", model, tag, lambda model=model, reply=reply: sie.call(
                    "guard", "extract", Item(text=reply), model=model)))
            else:
                out.append(("guard", model, tag, lambda model=model, reply=reply: sie.call(
                    "guard", "chat_completions", [{"role": "user", "content": "Please confirm my payment."},
                                                  {"role": "assistant", "content": reply}],
                    model=model, max_tokens=gen["max_new_tokens"], temperature=gen["temperature"])))
    for model in [m["translate"], *alt.get("translate", [])]:
        prompt = "<2mr> Thank you, we received your payment of Rs 5,000." if "madlad" in model else \
            "Translate into Marathi: Thank you, we received your payment of Rs 5,000."
        out.append(("translate", model, "en->mr", lambda model=model, prompt=prompt: sie.call(
            "translate", "generate", prompt, model=model, max_new_tokens=gen["max_new_tokens"], temperature=gen["temperature"])))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio-hi")
    ap.add_argument("--audio-mr")
    ap.add_argument("--font", type=Path)
    ap.add_argument("--out", type=Path, default=config.ROOT / "docs" / "evidence" / "sie-models.json")
    a = ap.parse_args()
    work = config.state_dir() / "probe"
    work.mkdir(exist_ok=True)
    slip = make_slip(a.font, work / "slip.png")
    pdf = make_pdf(slip, work / "statement.pdf")
    catalogue = [{"name": x["name"], "inputs": x["inputs"], "outputs": x["outputs"]}
                 for x in sie.client().list_models()]
    before = sie.spent_usd()
    results = []
    for capability, model, purpose, thunk in probes(a, slip, pdf):
        start = time.monotonic()
        row = {"capability": capability, "model": model, "probe": purpose, "chosen": model == sie.models()[capability]}
        try:
            res = thunk()
            row.update(ok=True, credits=str(sie.credits_of(res)), output=excerpt(_strip(res)))
        except Exception as exc:  # a failed probe is a finding, not a crash
            row.update(ok=False, error=f"{type(exc).__name__}: {str(exc)[:200]}")
        row["seconds"] = round(time.monotonic() - start, 2)
        results.append(row)
        print(f"{'ok ' if row['ok'] else 'ERR'} {capability:10} {model:40} {purpose:18} {row.get('output', row.get('error'))[:110]}")
    doc = {"probed_at": datetime.now(UTC).isoformat(timespec="seconds"), "endpoint": config.load()["sie"]["serverless_url"],
           "sdk": "sie-sdk==0.11.3", "inputs_note": "all probe inputs are synthetic (TTS voice notes, rendered slip, generated PDF)",
           "spend_usd": round(sie.spent_usd() - before, 5), "probes": results, "catalogue": catalogue}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    print(f"wrote {a.out.relative_to(config.ROOT)}; spend {doc['spend_usd']} USD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
