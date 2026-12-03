"""video/index.html caption timings → video/demo.srt (same text and times as the burned-in captions)."""
import html
import pathlib
import re

V = pathlib.Path(__file__).resolve().parent


def ts(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main() -> None:
    page = (V / "index.html").read_text()
    cap, times, span = r'class="[^"]*\bcap\b[^"]*"', r'data-start="([\d.]+)"[^>]*data-duration="([\d.]+)"', r"[^>]*>\s*<span>(.*?)</span>"
    caps = re.findall(rf"<div[^>]*{cap}[^>]*{times}{span}", page, re.S)
    if not caps:
        caps = re.findall(rf"<div[^>]*{times}[^>]*{cap}{span}", page, re.S)
    out = [f"{i}\n{ts(float(s))} --> {ts(float(s) + float(d))}\n{html.unescape(t).strip()}\n" for i, (s, d, t) in enumerate(caps, 1)]
    (V / "demo.srt").write_text("\n".join(out))
    print(len(out), "captions")


if __name__ == "__main__":
    main()
