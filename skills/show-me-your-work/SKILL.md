---
name: show-me-your-work
description: "Keep an append-only TSV decision trail for long-running, multi-phase, or unattended work (what was decided, why, evidence pointer, and result). Use for autonomous runs, /goal or /swarm work, or changes a human will audit after stepping away."
---

# Show me your work

Keep one canonical, append-only decision log so a reviewer can audit long-running or unattended work at a glance.

## Format

Use a single TSV file with one row per decision. Keep every cell single-line. Evidence must be a pointer (commit SHA, `file:line`, test/command log, artifact path), never a paragraph.

Start from `references/decision-log-template.tsv`. Columns:

- **ts**: ISO8601 timestamp.
- **phase**: Phase or workstream.
- **decision**: What was chosen or done, one line.
- **why**: Plain-language reason.
- **evidence**: Concrete pointer (`commit SHA`, `file:line`, artifact/log path).
- **result**: Outcome state (`tests green`, `reverted`, `INCONCLUSIVE`, `open`, etc.).

## Logging a row

Write entries plainly, the way you would brief a teammate.

You can append via `python scripts/log.py <logfile> <phase> <decision> <why> <evidence> <result>` (Python 3, OS-agnostic with cross-process locking) or `scripts/log.sh` (POSIX shell), both of which flatten tabs/newlines and prefix leading (or whitespace-indented) `=`, `+`, `-`, `@`, `|` with `'` to prevent spreadsheet formula injection.

Log real decision points and checkpoints — not every trivial command: a design fork chosen, a verifiable unit completed, a pivot or revert with its trigger, a blocker surfaced, or a gate fixed.

When a new conversation resumes an existing log, record a `start` row whose `evidence` names the current conversation ID and whose `decision` notes the prior timestamp range.

## Where it lives

By default keep the log out of git (for example in the conversation's artifact/scratch directory or a gitignored `.audit/<task-slug>.tsv`). Commit it into the repo only when the work is large enough that reviewers need the permanent audit trail.

## Rules

- **Append-only.** Never edit or delete prior rows. Supersede a wrong decision by appending a new row explaining what changed and pointing to the new evidence.
- Prefer reproducible script/test evidence over manual one-off claims.

## End-of-run self-audit against the transcript

Before handing back a long unattended run, verify the log matches reality by checking the active session transcript log:

- Confirm every logged row corresponds to a real decision or action.
- Confirm every evidence pointer resolves and supports the claim.
- Append any missing fork, pivot, or abandoned approach, or supersede any inaccurate claim (never rewrite history).

## Independent review of the trail

For high-stakes or overnight runs, launch an independent read-only subagent to audit the TSV trail against the transcript and flag weak evidence, skipped verification, or risky choices. End your final reply with a brief **Attention** section listing any flags (or `No flags`).

## Boundary & Stop Conditions

- **Out of boundary**: An append-only TSV log records decisions and evidence pointers; it does not verify that referenced tests or designs are themselves correct.
- **Forbidden wrong defaults**: Never fabricate rows, rewrite/delete prior entries to hide mistakes, or insert prose paragraphs/unresolvable paths into `evidence`.
- **Fail-closed stop**: If transcript/log reconciliation finds missing or unresolvable evidence, append a correction row or stop and flag **`[BLOCKED_SPEC_UNANCHORED]`** / **Attention** instead of claiming clean audit.
