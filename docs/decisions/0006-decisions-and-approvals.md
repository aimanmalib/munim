# 0006 — Decisions and the approval queue

Status: accepted (P4)

## Context
Track 1 asks the agent to decide by rules and history, explain why, and hold every money commitment for a person.
P3 already says *who* paid (matched / ambiguous / no_match). P4 says *what to do*.

## Decision
- `munim/decide.py` maps one record + its match to `accept | partial | hold | ask` with structured reasons
  (`{"code", …}`, rendered from `locales/{en,hi}.json` "decide"). Every threshold comes from `config/rules.toml`
  (credit, payment, approval) or `config/munim.toml [decide]`; the book date is `[ledger] as_of`.
- Unsure payer → `ask`, never a best guess. Payments go to the referenced open bill, else oldest-first (FIFO). A payment
  larger than everything owed → `ask` (advance or mistake is a human call). Payments are never held: receiving money is safe;
  holds apply to new credit (extension, order on credit).
- An extension asked for more days than policy is `partial`: Munim offers the policy maximum, pending approval.
- History (`Book.history`: settled bills, on time, average days late; oldest overdue; balance vs limit) is quoted as a
  reason on every credit decision. It does not gate decisions yet: the rules file is the policy, history is the evidence.
- `munim/book.py` is a deep copy of the ledger for one run. Allocations move balances in memory so two payments in one batch
  see each other; the ledger files are never written (test).
- `munim/approvals.py`: only `money_actions` from the rules file; Munim writes `pending` rows with a content-hash id
  (re-runs do not duplicate); only `resolve(…, by=<person>)` changes status. The case schema (`schemas/case.schema.json`)
  accepts approvals with status `pending` only.
- `jsonschema` (MIT) added as a dev dependency to validate case documents in tests.

## Evidence
`scripts/eval_decide.py` → `docs/evidence/decide.{json,md}` (full pipeline offline: read → extract → match → decide).
The one miss on the frozen split is a voice note where transcription turned "bill 1432 … 7 days" into "14-32-67 days" (no bill number, 67 days), so the extension is capped
instead of accepted. Recorded, not patched around.

## Rollback
Revert the P4 commit; P3 matching is untouched.
