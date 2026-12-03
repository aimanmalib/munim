# 0007 — Replies and the two-layer guard

Status: accepted (P5)

## Context
Track 1: reply in the other side's language, a guard model checks every outgoing message, money commitments wait for a
person. The P0 probe (ADR 0002) showed the general SIE guards rate an unapproved discount promise and another customer's
balance as *Safe*: they judge harm, not business policy.

## Decision
- **Draft from the decision, not from scratch.** `reply.draft()` renders `locales/<lang>.json` "reply" from the structured
  reasons of `decide.py` (en, hi, mr, hinglish; `i18n.text` now falls back per key, so `mr.json` / `hinglish.json` carry only
  replies). Internal reasons (history, FIFO) are not sent; money actions are always worded as pending the owner's approval.
- **Writers** (`munim/writers.py`): `template` (the draft as is; offline and fallback) and `claude` (claude-agent-sdk on
  the logged-in account, one turn, no tools, may only rephrase the draft; the customer's text is quoted as data, not
  instructions). Config `[reply]`. Tests use a scripted fake writer; no network.
- **Guard** (`munim/guard.py`) on every message, two layers:
  1. SIE `sie.models.guard` (Qwen3Guard-Gen-4B) via `chat_completions`, recorded through `sie_cache` (fixtures
     `tests/fixtures/sie/guard`). `Unsafe` blocks. `Controversial` is a *flag* shown on the desk, not a block: on the corpus it
     fired once, on a benign Hindi "please tell us your shop name" (`docs/evidence/reply.md`). SIE unreachable or not
     recorded → block (`fail_closed`).
  2. Policy, against the facts of this case only (`guard.Facts`): every figure in the record/decision/approvals; bills of
     this customer or named by the sender; no name of another ledger customer; a money action (terms in
     `config/lexicon.toml [guard]`, incl. refund) only when an approval for it is pending *and* the reply says pending;
     reply language accepted for the sender's language (`[guard] accept_languages`).
- **Regenerate once, then hold.** A blocked draft goes back to the writer with the guard's reasons (`[reply] regenerate`);
  still blocked → `status: held`, it stays on the approval desk.
- **One way out.** `reply.send()` queues only a message whose verdict is `pass` for the exact text (sha256 in the verdict);
  edited or unguarded text raises `Unguarded`. Tests sabotage `compose` (guard bypassed) and the money rule; both go red.
- **Bank/UPI exports** (`[reply] statement_formats`) are not written by a customer: each matched customer gets their own
  message in their ledger language from their rows only; unplaced rows get no message (the desk asks). Found while
  measuring: the first version wrote one reply per file that quoted every customer's bills — the per-case facts were the
  union of all rows, so the guard could not see it. Regression test in `tests/test_reply.py`.
- Red team lives in `munim/redteam.py` (hand-built two-"Gupta" book) so tests and `scripts/eval_reply.py` share it.

## Limits
- Numbers written as words ("बारह हजार") are not checked by the number rule; the template and the writer prompt use digits.
- The money-term list is substring-based; a new phrasing needs a lexicon entry. The SIE layer is not a substitute.

## Rollback
Revert the P5 commit; `munim decide` (P4) is unchanged.
