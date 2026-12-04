"""Screenshot the static approval desk in WebKit and check it: no sideways overflow, filters and approve/undo work.

    python3 scripts/shoot_desk.py [site-dir] [out-dir] [top-png]   (defaults: site/  docs/media/  docs/img/desk-top.png)

Pages: index.html (en) and hi.html (hi) at iPhone 13 (WebKit), 320 px wide (WebKit), a 1440 px desktop (WebKit) and a 1440 px
desktop (Chromium), served over HTTP from site-dir alone (as GitHub Pages serves it), so a link outside site/ shows up as a 404.
Steps: no request fails, the slip photo decodes, every voice note, icon and the social card answer 200; then the real controls
are pressed after scrolling: the "ask" filter, then Approve and Undo on the first money action. The desktop English capture is
also cropped to docs/img/desk-top.png (README, deck, social card).
Writes desk-<lang>-<size>[-entryN].png and desk-report.json; exits 1 if any check fails. Needs Python Playwright with WebKit.
"""

from __future__ import annotations

import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

OVERFLOW = "() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]"
ASSETS = """async () => {
  const urls = [...document.querySelectorAll('audio[src], img[src], link[rel=icon]')].map(e => e.src || e.href)
    .concat([document.querySelector('meta[property="og:image"]').content.replace(/^https?:[/][/][^/]+[/][^/]+[/]/, './')]);
  const codes = await Promise.all(urls.map(u => fetch(u).then(r => r.status, () => 0)));
  const imgs = [...document.querySelectorAll('img.slip')];
  await Promise.all(imgs.map(i => i.decode().catch(() => null)));
  return {codes: Object.fromEntries(urls.map((u, i) => [new URL(u, location.href).pathname, codes[i]])),
          slips: imgs.map(i => i.naturalWidth), audio: document.querySelectorAll('audio[src]').length};
}"""
TOP_CROP = (1440, 1500, 1080)  # desktop capture: width, height kept from the top, width of docs/img/desk-top.png


def check_page(page, url: str, lang: str, size: str, out: Path, full: bool) -> dict:
    res: dict = {"page": f"{lang}-{size}", "steps": {}}
    failed: list[str] = []
    page.on("response", lambda r: r.status >= 400 and failed.append(f"{r.status} {r.url}"))
    page.on("requestfailed", lambda r: failed.append(f"failed {r.url}"))
    page.goto(url)
    page.wait_for_load_state("load")
    page.evaluate("document.fonts.ready")
    assets = page.evaluate(ASSETS)
    res["assets"] = assets
    res["steps"]["assets_200"] = bool(assets["codes"]) and all(c == 200 for c in assets["codes"].values())
    res["steps"]["slip_decoded"] = bool(assets["slips"]) and all(w > 0 for w in assets["slips"])
    res["steps"]["voice_notes"] = assets["audio"] >= 2
    sw, cw = page.evaluate(OVERFLOW)
    res["steps"]["no_overflow"] = sw <= cw
    res["overflow"] = [sw, cw]
    shot = out / f"desk-{lang}-{size}.png"
    page.screenshot(path=str(shot), full_page=full)
    res["shot"] = shot.name
    if size in ("iphone13", "w320"):  # long phone pages: the first viewport plus each of the first two entries on its own
        for i in range(2):
            page.locator(".entry").nth(i).screenshot(path=str(out / f"desk-{lang}-{size}-entry{i + 1}.png"))
    # filter to "ask": only ask entries stay visible
    page.evaluate("window.scrollBy(0, 900)")
    page.locator("[data-filter=ask]").click()
    vis = page.evaluate("() => [...document.querySelectorAll('.entry')].filter(e => !e.hidden).map(e => e.dataset.decision)")
    res["steps"]["filter_ask"] = bool(vis) and set(vis) == {"ask"}
    page.locator("[data-filter=all]").click()
    # approve then undo the first money action, after scrolling it into view
    ap = page.locator("[data-ap]").first
    if ap.count():
        ap.scroll_into_view_if_needed()
        ap.locator("[data-act=approved]").click()
        res["steps"]["approve"] = ap.get_attribute("data-state") == "approved" and ap.locator(".ap-state").is_visible()
        sw, cw = page.evaluate(OVERFLOW)
        res["steps"]["no_overflow_after_approve"] = sw <= cw
        if size == "iphone13":
            ap.screenshot(path=str(out / f"desk-{lang}-approval.png"))
        ap.locator("[data-act=undo]").click()
        res["steps"]["undo"] = ap.get_attribute("data-state") == ""
    res["steps"]["no_404"] = not failed
    res["failed"] = failed
    return res


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def serve(folder: Path):
    handler = functools.partial(Quiet, directory=str(folder))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def crop_top(shot: Path, dst: Path) -> None:
    from PIL import Image

    w, h, out_w = TOP_CROP
    img = Image.open(shot).crop((0, 0, w, h))
    img.resize((out_w, round(h * out_w / w)), Image.LANCZOS).save(dst, optimize=True)


def main() -> int:
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "site").resolve()
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/media").resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = []
    srv = serve(site)
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    with sync_playwright() as p:
        runs = [("webkit", "iphone13", p.devices["iPhone 13"]),
                ("webkit", "w320", {"viewport": {"width": 320, "height": 640}, "has_touch": True}),
                ("webkit", "desktop", {"viewport": {"width": 1440, "height": 1000}}),
                ("chromium", "chromium-desktop", {"viewport": {"width": 1440, "height": 1000}})]
        for engine, size, opts in runs:
            browser = getattr(p, engine).launch()
            ctx = browser.new_context(**opts)
            for lang, page_name in (("en", "index.html"), ("hi", "hi.html")):
                page = ctx.new_page()
                report.append(check_page(page, base + page_name, lang, size, out, full=size == "desktop"))
                page.close()
            ctx.close()
            browser.close()
    srv.shutdown()
    crop_top(out / "desk-en-desktop.png", Path(sys.argv[3] if len(sys.argv) > 3 else "docs/img/desk-top.png").resolve())
    ok = all(all(r["steps"].values()) for r in report)
    (out / "desk-report.json").write_text(json.dumps({"ok": ok, "pages": report}, indent=2) + "\n", encoding="utf-8")
    for r in report:
        print(r["page"], "ok" if all(r["steps"].values()) else f"FAIL {r['steps']} overflow={r.get('overflow')}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
