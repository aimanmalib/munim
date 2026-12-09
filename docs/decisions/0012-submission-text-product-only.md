# 0012: Submission text describes the product only

Status: accepted, 2026-12-09

Supersedes: 0009 — Voice bullet (label on the closing card and in the README)
Menindih: 0009

## Context
The README, the form draft and the approval desk footer carried notes about how the repository and the demo video were made,
next to the description of what Munim itself does. A reader judging the agent needs the second, not the first, and the notes
pushed one real product fact (which model drafts the replies) out of the capability list into a separate section.

## Decision
- The README lists the reply step with the other capabilities: **Reply** names Claude Sonnet 5.5 via the Claude Agent SDK and
  says that offline runs and tests use the template writer. The live run line says it needs a logged-in Claude account for the
  Agent SDK.
- The separate section about tooling is removed from the README and the form draft (the form keeps its notes on models, evidence
  and republishing under "Notes"), and the standalone tooling file is deleted.
- The demo video line in the form draft and the approval desk footer describe the video and its synthetic data only.

## Consequences
Product facts are unchanged: SIE models still read, extract, match and guard, and Claude Sonnet 5.5 still drafts replies.
The rendered video is not changed by this record.
