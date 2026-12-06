"""The approval desk: a static page per desk language (site/index.html = en, site/hi.html = hi) rendered from case files.

No server and no build step: open the file. Strings come from locales/<lang>.json "desk"; the look lives in site/desk.css and
the two small behaviours (filter by decision, approve/reject kept in this browser) in site/desk.js. Messages are always shown
in the language they were written in; reasons are shown in the desk's language (case "reasons_by_lang").
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

from . import config, i18n, ledger, site_assets

READ_AS = {"voice": "read_as_voice", "image": "read_as_image"}
PAGES = {"en": "index.html", "hi": "hi.html"}
DECISIONS = ("ask", "hold", "partial", "accept")  # filter order: what needs a person first
ICONS = {  # authored 24px line icons, one stroke weight
    "text": '<path d="M4 5h16v10H9l-5 4z"/>',
    "voice": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "image": '<rect x="3" y="5" width="18" height="14"/><path d="M3 16l5-5 4 4 3-3 6 6"/><circle cx="16" cy="9" r="1.5"/>',
    "upi_csv": '<path d="M4 4h16v16H4zM4 9h16M4 14h16M10 4v16"/>',
    "pdf": '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>',
    "pass": '<path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
    "block": '<path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/><path d="M9.5 9.5l5 5M14.5 9.5l-5 5"/>',
}


def _video_link(v) -> str:
    url = config.load()["site"].get("demo_video", "")
    return f'<p><a href="{escape(url)}" rel="noopener">{v.t("footer_video")}</a></p>' if url else ""


def icon(name: str) -> str:
    return (f'<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


class View:
    """Strings for one desk language plus customer names from the ledger."""

    def __init__(self, lang: str):
        self.lang = lang
        self.s = i18n.strings(lang)["desk"]
        self.customers = {c["id"]: c for c in ledger.customers()}

    def t(self, key: str, **kw) -> str:
        return escape(i18n.text("desk", key, self.lang, **kw))

    def sub(self, group: str, key: str) -> str:
        return escape(self.s[group].get(key, key))

    def decision(self, d: str) -> str:
        return escape(i18n.text("decision", d, self.lang))

    def name(self, cid: str | None) -> str:
        if not cid or cid not in self.customers:
            return self.t("no_customer")
        c = self.customers[cid]
        return escape((c.get("name_devanagari") if self.lang == "hi" else None) or c["name"])


def _records(v: View, recs: list[dict]) -> str:
    head = "".join(f"<th scope=col>{v.t(k)}</th>" for k in ("col_kind", "col_amount", "col_date", "col_bills"))
    rows = "".join(
        f"<tr><td>{v.sub('kind', r['type'])}</td><td class=num>{'₹' + i18n.inr(r['amount']) if r.get('amount') is not None else '–'}"
        f"</td><td class=num>{escape(r.get('date') or '–')}</td><td>{escape(', '.join(r.get('invoice_refs') or []) or '–')}</td></tr>"
        for r in recs)
    return f'<div class=scroll><table class=recs><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'


def _matches(v: View, ms: list[dict]) -> str:
    def one(m: dict) -> str:
        st = m["status"]
        who = {"no_match": v.t("no_customer"), "ambiguous": v.t("unsure")}.get(st) or v.name(m["candidate"])
        pct = "" if st == "ambiguous" else ", " + v.t("confidence", pct=round(m["confidence"] * 100))
        return f'<li class="m m-{escape(st)}"><span class=who>{who}</span> <span class=st>{v.sub("match_status", st)}{pct}</span></li>'
    return "<ul class=matches>" + "".join(one(m) for m in ms) + "</ul>"


def _message(v: View, m: dict, book) -> str:
    g = m["guard"]
    ok = g["verdict"] == "pass"
    to = v.t("to_sender") if m.get("to", "sender") == "sender" else v.t("to_customer", name=v.name(m["to"]))
    flags = "".join(f" <span class=flag>{escape(f)}</span>" for f in g.get("flags") or [])
    return (f'<figure class="msg {"ok" if ok else "held"}"><figcaption><span class=to>{to}</span>'
            f'<span class=verdict>{icon("pass" if ok else "block")}{v.t("guard_pass" if ok else "guard_block")}{flags}</span>'
            f'</figcaption><p class=bubble lang="{escape(_html_lang(m["language"]))}">{escape(m["text"])}</p>'
            f'<p class=fine>{v.t("status_ready" if m["status"] == "ready" else "status_held")}. '
            f'{v.t("guard_model", model=g["model"])}</p></figure>')


def _approvals(v: View, rows: list[dict]) -> str:
    if not rows:
        return f'<p class=quiet>{v.t("none_pending")}</p>'
    items = "".join(
        f'<li class=ap data-ap="{escape(a["id"])}"><div class=ap-what><strong>{v.sub("action", a["action"])}</strong>'
        f'<span class=num>₹{i18n.inr(a["amount"])}</span><span>{v.name(a["customer"])}</span>'
        f'{f"<span>{escape(a["invoice"])}</span>" if a.get("invoice") else ""}'
        f'{f"<span>{v.t("days", n=a["days"])}</span>" if a.get("days") else ""}</div>'
        f'<div class=ap-do><button type=button data-act=approved>{v.t("approve")}</button>'
        f'<button type=button data-act=rejected>{v.t("reject")}</button>'
        f'<output class=ap-state hidden></output><button type=button class=undo data-act=undo hidden>{v.t("undo")}</button></div></li>'
        for a in rows)
    return f'<ul class=aps>{items}</ul><p class=fine>{v.t("local_note")}</p>'


def _original(v: View, c: dict) -> str:
    """The synthetic file itself (a copy in site/media/, so the page works wherever site/ is served): slip photo or voice note."""
    src = escape(site_assets.media_href(c["source"]))
    if c["input_format"] == "image":
        return f'<img class=slip src="{src}" alt="{v.t("slip_alt")}" loading=lazy width=978 height=650>'
    if c["input_format"] == "voice":
        return f'<audio class=voice controls preload=none src="{src}"></audio><p class=fine>{v.t("voice_note")}</p>'
    return ""


def _html_lang(code: str) -> str:
    return {"hinglish": "hi-Latn"}.get(code, code)


def _entry(v: View, c: dict, book) -> str:
    fmt, d = c["input_format"], c["decision"]
    shows = "".join(f"<li>{v.sub('shows', s)}</li>" for s in c.get("shows") or [])
    quote = _original(v, c) + (f'<p class=cap>{v.t(READ_AS.get(fmt, "read_as_text"))}</p>'
                               f'<blockquote lang="{escape(_html_lang(c["language"]))}">{escape(c["inbound_text"])}</blockquote>'
                               if c.get("inbound_text") else "")
    reasons = "".join(f"<li>{escape(r)}</li>" for r in c["reasons_by_lang"].get(v.lang) or c["reasons"])
    msgs = "".join(_message(v, m, book) for m in c["messages"])
    return f"""<li class="entry d-{escape(d)}" data-decision="{escape(d)}" id="{escape(c["id"])}">
<p class=margin><span class=dword>{v.decision(d)}</span><span class=cid>{escape(c["id"])}</span></p>
<div class=cols>
<section class=col-in aria-label="{v.t("came_in")}">
<h2>{icon(fmt)}{v.sub("format", fmt)}<span class=lang>{v.sub("language", c["language"])}</span></h2>
<ul class=shows>{shows}</ul>{quote}</section>
<section class=col-read><h2>{v.t("read")}</h2>{_records(v, c["records"])}<h3>{v.t("matched_to")}</h3>{_matches(v, c["matches"])}
<h3>{v.t("why")}</h3><ul class=reasons>{reasons}</ul></section>
<section class=col-out><h2>{v.t("reply")}</h2>{msgs}<h3>{v.t("approvals")}</h3>{_approvals(v, c["approvals"])}</section>
</div></li>"""


def _summary(v: View, cases: list[dict]) -> str:
    msgs = [m for c in cases for m in c["messages"]]
    ready = sum(m["status"] == "ready" for m in msgs)
    pending = sum(a["status"] == "pending" for c in cases for a in c["approvals"])
    parts = [("summary_cases", len(cases)), ("summary_ready", ready), ("summary_held", len(msgs) - ready),
             ("summary_pending", pending)]
    return "<ul class=tally>" + "".join(f"<li>{v.t(k, n=n)}</li>" for k, n in parts) + "</ul>"


def _filters(v: View, cases: list[dict]) -> str:
    have = [d for d in DECISIONS if any(c["decision"] == d for c in cases)]
    btn = [f'<button type=button data-filter=all aria-pressed=true>{v.t("filter_all")}</button>']
    btn += [f'<button type=button data-filter={d} aria-pressed=false class="f-{d}">{v.decision(d)}</button>' for d in have]
    return f'<div class=filters role=group aria-label="{v.t("filter_label")}"><span>{v.t("filter_label")}</span>{"".join(btn)}</div>'


def _js_strings(v: View) -> str:
    data = {k: v.s[k] for k in ("approved", "rejected")}
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def render(cases: list[dict], lang: str, book=None) -> str:
    v = View(lang)
    other = v.s["lang_switch_href"]
    entries = "\n".join(_entry(v, c, book) for c in cases)
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{v.t("title")}</title><meta name="description" content="{v.t("lede")}">
<link rel="icon" href="favicon.ico" sizes="any"><link rel="icon" type="image/png" href="favicon.png">
<meta property="og:type" content="website"><meta property="og:title" content="{v.t("title")}">
<meta property="og:description" content="{v.t("lede")}"><meta property="og:image" content="{escape(site_assets.og_url())}">
<meta property="og:image:alt" content="{v.t("og_image_alt")}"><meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="desk.css"><script src="desk.js" defer></script></head>
<body><div class=sheet>
<header class=top><p class=brand lang=hi>मुनीम <span lang=en>Munim</span></p>
<a class=switch href="{escape(other)}" lang="{"hi" if lang == "en" else "en"}">{v.t("lang_switch")}</a>
<h1>{v.t("title")}</h1><p class=lede>{v.t("lede")}</p>
<p class=synth>{v.t("synthetic")} <span class=when>{v.t("book_date", date=config.load()["ledger"]["as_of"])}</span></p>
{_summary(v, cases)}</header>
<main>{_filters(v, cases)}<ol class=entries>
{entries}
</ol></main>
<footer><p>{v.t("footer")}</p>{_video_link(v)}</footer></div>
<script type="application/json" id="desk-strings">{_js_strings(v)}</script></body></html>
"""


def write(cases: list[dict], out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = site_assets.write(cases, out)
    for lang, page in PAGES.items():
        p = out / page
        p.write_text(render(cases, lang), encoding="utf-8")
        written.append(p)
    return written


def load_cases(folder: Path) -> list[dict]:
    """Case files in the order the demo manifest lists them (case ids sort the same way as the manifest when absent)."""
    from . import run

    order = [run.case_id(f) for f, _ in run.items([str(config.ROOT / "data/demo")])]
    cases = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8"))
             for p in sorted(folder.glob("case-*.json"))}
    return [cases[i] for i in order if i in cases] + [c for i, c in cases.items() if i not in order]
