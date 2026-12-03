"""Lay out the film from the real voice lengths: writes video/filem.json (timings, titles) and video/index.tmpl (scenes).

    python3 video/susun.py && python3 -P -E <house kit>/pakej video bina <repo>

Scene order = skrip.json order. A scene shows video/assets/<id>.png (real desk capture from tangkap.py) or, for the ids in
CARDS, a text card. Titles and card text live here and in filem.json "teks", so they change without touching the layout code.
Adapted from the author's BrokenSince video tooling (Apache-2.0, ADR 0009).
"""
import html
import json
import pathlib
import subprocess

from PIL import Image

V = pathlib.Path(__file__).resolve().parent
HOLD, INTRO, OUTRO = 1.4, 3.2, 4.0  # seconds the picture stays after the voice; title card; extra on the last scene
FRAME_W, FRAME_H, PAD, SCALE = 1444, 744, 28, 2  # widest shown image, visible height, inner padding, capture device scale
TITLES = {
    "buka": "What arrives every evening", "apa": "Munim, the approval desk", "sie": "SIE reads the voice note",
    "kes1": "Messy reference, matched", "kes2": "Not sure? It asks", "kes3": "Held by a credit rule",
    "kes4": "Marathi voice note, paid in part", "kes5": "One UPI file, three customers", "guard": "Every reply is checked",
    "lulus": "Money waits for the owner", "angka": "Measured on a frozen split", "tutup": "Munim",
}
CARDS = {
    "buka": ("daftar", [("WhatsApp text", "Hinglish"), ("Voice note", "Hindi or Marathi"), ("Photo of a handwritten slip", "Devanagari"),
                        ("UPI export", "CSV"), ("Bank statement", "PDF")]),
    "guard": ("blok", ["An unapproved discount", "Another Gupta's balance", "An invented figure", "Another customer's bill",
                       "The wrong language", "An extension promised as done", "A threat"]),
    "angka": ("angka", [("0", "payments booked to the wrong customer"), ("43/44", "claims decided as expected"),
                        ("8/8", "money actions queued for approval"), ("7/7", "red-team replies blocked")]),
}
HONEST = "SIE matches as well as a careful lexical baseline here (37/39 both), not better. Synthetic data."
TEXT = {"tajuk": "Munim", "slogan": "Who paid what, read from WhatsApp, voice notes and slips. Money waits for the owner.",
        "url": "github.com/aimanmalib/munim",
        "label_ai": "Voice: AI clone of the author's own voice. Synthetic demo data. Built with Claude Code; the agent uses SIE + Claude."}


def dur(scene: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          str(V / "work" / "suara" / f"{scene}.mp3")], capture_output=True, text=True, check=True)
    return float(out.stdout)


def tween(sel: str, start: str, end: str, at: float | str) -> str:
    return f'tl.fromTo("{sel}", {start}, {end}, {at});'


def card(sid: str, st: float) -> tuple[str, list[str]]:
    kind, items = CARDS[sid]
    e, tw = html.escape, []
    if kind == "angka":
        cells = "".join(f'<div id="a{i}"><b>{e(n)}</b><span>{e(lab)}</span></div>' for i, (n, lab) in enumerate(items))
        body = f'<div class="angka">{cells}</div><p class="jujur">{e(HONEST)}</p>'
        ids = [f"#a{i}" for i in range(len(items))] + [f"#s-{sid} .jujur"]
    else:
        lis = "".join(f'<li id="{sid}{i}">{e(x[0])}<small>{e(x[1])}</small></li>' if isinstance(x, tuple)
                      else f'<li id="{sid}{i}">{e(x)}</li>' for i, x in enumerate(items))
        body = f'<ul class="daftar {kind}">{lis}</ul>'
        ids = [f"#{sid}{i}" for i in range(len(items))]
    step = 0.55 if kind == "blok" else 0.9
    for i, sel in enumerate(ids):
        tw.append(tween(sel, "{y: 24, opacity: 0}", "{y: 0, opacity: 1, duration: 0.5, ease: \"expo.out\"}", f"{st + 0.4 + i * step:.2f}"))
    return body, tw


def main() -> None:
    lines = [b["id"] for b in json.loads((V / "skrip.json").read_text())["baris"]]
    t, plan = INTRO, []
    for sid in lines:
        length = dur(sid) + HOLD + (OUTRO if sid == lines[-1] else 0)
        plan.append((sid, round(t, 2), round(length, 2)))
        t += length
    total = round(t, 2)
    filem = json.loads((V / "filem.json").read_text())
    filem.update({"tempoh": total, "suara": [{"id": s, "mula": round(st + 0.3, 2)} for s, st, _ in plan]})
    filem["sari"] = {"maks_perkataan": 7, "tanpa": ["tutup"]}
    filem["teks"] = {**TEXT, **{f"t_{k}": v for k, v in TITLES.items()}}
    (V / "filem.json").write_text(json.dumps(filem, indent=1, ensure_ascii=False) + "\n")

    clip = 'data-track-index="1" data-track-kind="graphics"'
    scenes = [f'<div id="s-intro" class="clip scene card" data-start="0" data-duration="{INTRO}" {clip}><div class="bahi"></div>'
              f'<div class="garis-aksen"></div><div class="tajuk">{{{{tajuk}}}}</div><div class="slogan">{{{{slogan}}}}</div></div>']
    tweens = ['tl.fromTo("#s-intro .garis-aksen", {width: 0}, {width: 160, duration: 0.8, ease: "expo.out"}, 0.1);',
              'tl.fromTo("#s-intro .slogan", {y: 24, opacity: 0}, {y: 0, opacity: 1, duration: 0.8, ease: "expo.out"}, 0.6);']
    for sid, st, ln in plan:
        head = f'<div id="s-{sid}" class="clip scene {{kind}}" data-start="{st}" data-duration="{ln}" {clip}><div class="bahi"></div>'
        if sid == "tutup":
            scenes.append(head.format(kind="card") + '<div class="garis-aksen"></div><div id="tutup-tajuk" class="tajuk">{{tajuk}}</div>'
                          '<div id="tutup-url" class="url">{{url}}</div><div class="halus">{{label_ai}}</div></div>')
            tweens.append(tween("#tutup-tajuk", '{clipPath: "inset(0 100% 0 0)"}',
                                '{clipPath: "inset(0 0% 0 0)", duration: 0.6, ease: "power3.out"}', st + 0.1))
            continue
        if sid in CARDS:
            body, tw = card(sid, st)
            scenes.append(head.format(kind="card") + f'<div class="label">{{{{t_{sid}}}}}</div>{body}</div>')
            tweens += tw
            continue
        w, h = Image.open(V / "assets" / f"{sid}.png").size
        shown_w = min(FRAME_W, w)
        shown_h = shown_w * h / w
        pan = max(0.0, shown_h - FRAME_H)
        left = 210 if shown_w == FRAME_W else round((1920 - shown_w - 2 * PAD) / 2)
        narrow = "" if shown_w == FRAME_W else " narrow"
        style = f"height: {round(min(FRAME_H, shown_h) + 2 * PAD)}px; width: {shown_w + 2 * PAD}px; left: {left}px"
        scenes.append(head.format(kind="shot") + f'<div class="label" style="left: {left}px">{{{{t_{sid}}}}}</div>'
                      f'<div class="frame{narrow}" style="{style}"><img id="i-{sid}" src="assets/{sid}.png" alt=""'
                      f' style="width: {shown_w}px"></div></div>')
        if pan:
            move = f'{{y: -{pan:.0f}, duration: {max(ln - 2.5, 1):.2f}, ease: "sine.inOut"}}'
            tweens.append(tween(f"#i-{sid}", "{y: 0}", move, st + 1.2))
        tweens.append(tween(f"#s-{sid} .frame", "{y: 14, opacity: 0.6}", '{y: 0, opacity: 1, duration: 0.6, ease: "expo.out"}', st))
        tweens.append(tween(f"#s-{sid} .label", "{y: 18, opacity: 0}", '{y: 0, opacity: 1, duration: 0.5, ease: "expo.out"}', st + 0.05))
    tmpl = (V / "rangka.tmpl").read_text()
    tmpl = tmpl.replace("<!--ADEGAN-->", "\n      ".join(scenes)).replace("/*TWEEN*/", "\n      ".join(tweens))
    (V / "index.tmpl").write_text(tmpl)
    print(f"{len(plan)} scenes, {total} s")


if __name__ == "__main__":
    main()
