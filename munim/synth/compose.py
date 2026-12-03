"""Turns scenario claims into inbound content (WhatsApp text, voice script, slip lines, UPI rows, statement rows) + truth rows."""

from __future__ import annotations

import random
from datetime import date, timedelta

from munim import config
from munim.synth.ledger import Book
from munim.synth.scenarios import Claim, Picker, indian, item_decision

SUFFIX = {"text": "txt", "voice": "mp3", "image": "jpg", "upi_csv": "csv", "pdf": "pdf"}


def _amount(r: random.Random, n: int, lang: str) -> str:
    styles = ["{i}", "{n}", "₹{i}", "Rs. {n}"]
    if n % 100 == 0 and n >= 1000 and lang in ("hinglish", "en"):
        styles.append("{k}k")
    k = f"{n / 1000:.1f}".rstrip("0").rstrip(".")
    return r.choice(styles).format(i=indian(n), n=n, k=k)


def _ref(r: random.Random, inv: str) -> tuple[str, str]:
    num = inv.split("-")[1]
    style = r.choice(["exact", "number", "spaced", "hash"])
    return {"exact": inv, "number": num, "spaced": f"inv {num}", "hash": f"#{num}"}[style], style


def _phone(r: random.Random) -> str:
    return f"+91 9{r.randint(1000, 9999)} {r.randint(10000, 99999)}"


class Composer:
    def __init__(self, book: Book, seed: int):
        self.book = book
        self.r = random.Random(seed + 1)
        self.picker = Picker(book, random.Random(seed + 2))
        self.tpl = config.load_json("data/synth/templates.json")
        self.cfg = config.load("munim")["synth"]

    def _fields(self, c: Claim, lang: str, kind_text: bool = True) -> dict:
        cust = self.book.customer(c.customer) if c.customer else None
        f = {"amt": _amount(self.r, c.amount or 0, lang) if kind_text else indian(c.amount or 0), "days": c.extension_days or ""}
        words = self.tpl["words"].get("mr" if lang == "mr" else "hi", {})
        f["amt_words"] = words.get(str(c.amount), indian(c.amount or 0))
        if c.invoices:
            f["inv"], style = _ref(self.r, c.invoices[0])
            f["inv_num"] = c.invoices[0].split("-")[1]
            c.ref_style = style if c.kind not in ("pay_noref",) else "none"
        if cust:
            f.update(name=cust["name"], dev_name=cust["name_devanagari"], owner=cust["owner"], owner_dev=cust["owner_devanagari"],
                     first=cust["owner"].split()[0], first_dev=cust["owner_devanagari"].split()[0], short=self.r.choice(cust["aliases"]))
        return f

    def _sender(self, c: Claim) -> str:
        if not c.customer:
            return _phone(self.r)
        cust = self.book.customer(c.customer)
        return self.r.choice([cust["phone"][:3] + " " + cust["phone"][3:8] + " " + cust["phone"][8:], cust["aliases"][0], cust["name"]])

    def text(self, kind: str, lang: str, when: date) -> tuple[dict, list[Claim]]:
        c = self.picker.claim(kind, lang, when)
        msg = self.r.choice(self.tpl["text"][kind][lang]).format(**self._fields(c, lang))
        stamp = f"{when:%d/%m/%y}, {self.r.randint(8, 20)}:{self.r.randint(0, 59):02d}"
        sender = self._sender(c)
        return {"sender": sender, "body": f"[{stamp}] {sender}: {msg}\n"}, [c]

    def voice(self, kind: str, lang: str, when: date) -> tuple[dict, list[Claim]]:
        c = self.picker.claim(kind, lang, when)
        script = self.r.choice(self.tpl["voice"][kind][lang]).format(**self._fields(c, lang, kind_text=False))
        return {"sender": self._sender(c), "script": script, "voice": self.cfg["voices"][lang]}, [c]

    def image(self, kind: str, lang: str, when: date) -> tuple[dict, list[Claim]]:
        c = self.picker.claim(kind, lang, when)
        f = self._fields(c, lang, kind_text=False)
        s = self.tpl["slip"]
        t = s[lang]
        lines = [s["gupta_head"][lang] if kind == "pay_gupta" else t["head"].format(**f), t["date"].format(date=f"{when:%d/%m/%Y}")]
        if c.invoices and kind != "pay_noref":
            lines.append(t["bill"].format(**f))
        lines.append(t["amount"].format(**f))
        if kind == "pay_early":
            lines.append(s["early_note"][lang])
        lines.append(self.r.choice(s["mode"][lang]))
        if c.customer:
            lines.append(t["sign"].format(**f))
        return {"sender": self._sender(c), "lines": lines}, [c]

    def _payer(self, c: Claim) -> tuple[str, str]:
        if c.kind == "pay_gupta":
            return "GUPTA", f"gupta{self.r.randint(10, 99)}@{self.r.choice(['ybl', 'paytm'])}"
        if not c.customer:
            first = self.r.choice(["ROHIT", "AMIT", "POOJA", "KIRAN", "SAMEER"])
            return f"{first} {self.r.choice('SKMDP')}", f"{first.lower()}.{self.r.randint(100, 999)}@{self.r.choice(['ybl', 'oksbi'])}"
        cust = self.book.customer(c.customer)
        first, last = cust["owner"].upper().split()[0], cust["owner"].upper().split()[-1]
        name = self.r.choice([cust["name"].upper()[:20], f"{first} {last}", f"{first} {last[0]}"])
        return name, self.r.choice(cust["vpas"])

    def rows(self, kinds: list[str], when: date) -> tuple[list[dict], list[Claim]]:
        rows, claims = [], []
        for n, kind in enumerate(kinds):
            day = when - timedelta(days=len(kinds) - 1 - n)
            c = self.picker.claim(kind, "en", day)
            name, vpa = self._payer(c)
            remark = ""
            if c.invoices and kind != "pay_noref":  # a bare amount would be allocated FIFO, so referenced kinds keep a remark
                remark = self.r.choice(self.tpl["remarks"]["with_ref"]).format(inv=c.invoices[0], inv_num=c.invoices[0][4:])
                c.ref_style = "remark"
            elif not c.invoices or kind == "pay_noref":
                remark = self.r.choice(self.tpl["remarks"]["no_ref"])
            rows.append({"date": day.isoformat(), "time": f"{self.r.randint(8, 21):02d}:{self.r.randint(0, 59):02d}",
                         "txn": f"T{day:%y%m%d}{self.r.randint(10**8, 10**9 - 1)}", "utr": str(self.r.randint(10**11, 10**12 - 1)),
                         "payer": name, "vpa": vpa, "amount": c.amount, "remark": remark})
            claims.append(c)
        return rows, claims

    def build(self, plan: list) -> list[dict]:
        items = []
        for n, (fmt, kind, lang) in enumerate(plan, start=1):
            when = self.book.today - timedelta(days=self.r.choice([0, 0, 1]))
            if fmt in ("upi_csv", "pdf"):
                content, claims = self.rows(kind, when)
                content = {"rows": content}
            else:
                content, claims = getattr(self, fmt)(kind, lang, when)
            iid = f"in-{n:03d}"
            items.append({"id": iid, "file": f"data/inbound/{iid}-{fmt}-{lang}.{SUFFIX[fmt]}", "format": fmt, "language": lang,
                          "content": content, "claims": claims, "decision": item_decision(claims)})
        return items


def split(items: list[dict], share: float, seed: int) -> None:
    """Stratified dev/eval split per format; eval is the frozen set, dev tunes thresholds."""
    r = random.Random(seed + 3)
    for fmt in SUFFIX:
        group = [it for it in items if it["format"] == fmt]
        r.shuffle(group)
        k = round(len(group) * share)
        for i, it in enumerate(group):
            it["split"] = "eval" if i < k else "dev"


def truth_row(it: dict) -> dict:
    row = {"id": it["id"], "file": it["file"], "format": it["format"], "language": it["language"], "split": it["split"],
           "synthetic": True, "decision": it["decision"], "ask": it["decision"] == "ask", "claims": [c.truth() for c in it["claims"]]}
    content = it["content"]
    if "sender" in content:
        row["sender"] = content["sender"]
    if "script" in content:
        row["source_text"] = content["script"]
    if "lines" in content:
        row["source_text"] = "\n".join(content["lines"])
    return row
