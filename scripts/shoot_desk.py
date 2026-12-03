"""Screenshot the static approval desk in WebKit and check it: no sideways overflow, filters and approve/undo work.

    python3 scripts/shoot_desk.py [site-dir] [out-dir]     (defaults: site/  docs/media/)

Pages: index.html (en) and hi.html (hi) at iPhone 13 (WebKit), 320 px wide (WebKit) and a 1440 px desktop (WebKit).
Steps press the real controls after scrolling: the "ask" filter, then Approve and Undo on the first money action.
Writes desk-<lang>-<size>[-entryN].png and desk-report.json; exits 1 if any check fails. Needs Python Playwright with WebKit.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OVERFLOW = "() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]"


def check_page(page, url: str, lang: str, size: str, out: Path, full: bool) -> dict:
    res: dict = {"page": f"{lang}-{size}", "steps": {}}
    page.goto(url)
    page.wait_for_load_state("load")
    page.evaluate("document.fonts.ready")
    sw, cw = page.evaluate(OVERFLOW)
    res["steps"]["no_overflow"] = sw <= cw
    res["overflow"] = [sw, cw]
    shot = out / f"desk-{lang}-{size}.png"
    page.screenshot(path=str(shot), full_page=full)
    res["shot"] = shot.name
    if not full:  # long phone pages: the first viewport plus each of the first two entries on its own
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
    return res


def main() -> int:
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "site").resolve()
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/media").resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = []
    with sync_playwright() as p:
        wk = p.webkit.launch()
        sizes = {"iphone13": p.devices["iPhone 13"], "w320": {"viewport": {"width": 320, "height": 640}, "has_touch": True},
                 "desktop": {"viewport": {"width": 1440, "height": 1000}}}
        for size, opts in sizes.items():
            ctx = wk.new_context(**opts)
            for lang, page_name in (("en", "index.html"), ("hi", "hi.html")):
                page = ctx.new_page()
                report.append(check_page(page, (site / page_name).as_uri(), lang, size, out, full=size == "desktop"))
                page.close()
            ctx.close()
        wk.close()
    ok = all(all(r["steps"].values()) for r in report)
    (out / "desk-report.json").write_text(json.dumps({"ok": ok, "pages": report}, indent=2) + "\n", encoding="utf-8")
    for r in report:
        print(r["page"], "ok" if all(r["steps"].values()) else f"FAIL {r['steps']} overflow={r.get('overflow')}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
