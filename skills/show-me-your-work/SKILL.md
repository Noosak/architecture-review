---
name: show-me-your-work
description: "Short pitfall card for keeping an append-only TSV decision trail during long-running or unattended work."
---

## Pitfalls & Red Lines
- Keep the TSV trail strictly append-only; never edit or delete prior rows (append a superseding row instead).
- Log real forks, reverts, and gate fixes — not trivial shell commands.
- Put concrete pointers (`commit SHA`, `file:line`, log path) in `evidence`, never prose paragraphs or unresolvable paths.
- Keep logs out of git by default (artifact/scratch or gitignored `.audit/`).
- Prefix spreadsheet formula starters (`=`, `+`, `-`, `@`, `|`) via `scripts/log.py` to prevent injection.

## Native Tools & Authoritative Sources
- `scripts/log.py <logfile> <phase> <decision> <why> <evidence> <result>`, `scripts/log.sh`, `references/decision-log-template.tsv`.

## Stop Boundaries
- Flag missing or unresolvable transcript/log pointers as `[BLOCKED_SPEC_UNANCHORED]` instead of claiming a clean audit.
