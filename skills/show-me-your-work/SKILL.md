---
name: show-me-your-work
description: "Keep an append-only TSV decision trail for long-running, multi-phase, or unattended work (what was decided, why, evidence pointer, and result). Use for autonomous runs, /goal or /swarm work, or changes a human will audit after stepping away."
---

# Show Me Your Work

Keep one canonical, append-only decision log so a reviewer can audit long-running or unattended work at a glance.

## Format
Single TSV file, one row per decision, single-line cells. Start from `references/decision-log-template.tsv`:
- **ts**: ISO8601 timestamp.
- **phase**: Phase or workstream.
- **decision**: What was chosen or done, one line.
- **why**: Plain-language reason.
- **evidence**: Concrete pointer (`commit SHA`, `file:line`, test/command log, artifact path) — never a paragraph.
- **result**: Outcome state (`tests green`, `reverted`, `INCONCLUSIVE`, `open`, etc.).

## Logging a Row
Use `python scripts/log.py <logfile> <phase> <decision> <why> <evidence> <result>` (Python 3, cross-process locking) or `scripts/log.sh` (POSIX shell). Both flatten tabs/newlines and prefix leading (or whitespace-indented) `=`, `+`, `-`, `@`, `|` with `'` to prevent spreadsheet formula injection.

Log real decision points and checkpoints (design fork, verifiable unit done, pivot/revert, blocker, gate fix) — not trivial commands. On resume in a new conversation, append a `start` row naming the conversation ID and prior timestamp range.

## Where It Lives & Rules
- Keep out of git by default (conversation artifact/scratch dir or gitignored `.audit/<task-slug>.tsv`).
- **Append-only**: never edit or delete prior rows; supersede wrong decisions by appending a new row pointing to new evidence.
- **End-of-run reconciliation**: verify rows against the active transcript log, confirm every evidence pointer resolves, and append any missing fork or correction row.
- For high-stakes runs, have an independent read-only subagent audit the TSV trail against the transcript and end with an **Attention** section (`No flags` if clean).

## Boundary & Stop Conditions
- **Out of boundary**: An append-only TSV log records decisions and evidence pointers; it does not verify that referenced tests or designs are themselves correct.
- **Forbidden wrong defaults**: Never fabricate rows, rewrite/delete prior entries to hide mistakes, or insert prose paragraphs/unresolvable paths into `evidence`.
- **Fail-closed stop**: Flag missing or unresolvable transcript/log pointers as **`[BLOCKED_SPEC_UNANCHORED]`** / **Attention** instead of claiming a clean audit.
