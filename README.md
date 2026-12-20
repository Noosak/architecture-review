# Systems Architecture & Engineering Review Plugin

A portable AI coding agent plugin (Agent Skills / Antigravity compatible) bundling:

- `systems-architecture`: First-principles modularity, parse-at-ingress, epoch fencing, drain-before-free teardown, monotonic timebases, Sans-I/O seams, canonical `completion-gate-checklist.md` (`CG-01`..`CG-18`), `skills/systems-architecture/scripts/diff_gate_triage.py`, and ADRs.
- `production-readiness`: Release build, monotonic clocks/bounds, hot-path determinism, crash consistency, threat alignment, and falsifiable gates (`CG-05`..`CG-18`).
- `interrogate`: Independent multi-reviewer adversarial code review (`Model: "inherit"`) with 4-bucket lead judgment synced with `CG-01`..`CG-18`.
- `blast-radius`: Cross-module impact analysis with a 5-level real-code proof ladder.
- `benchmark-checklist`: 7-question performance measurement vetting.
- `show-me-your-work`: Append-only atomic TSV decision trail (`scripts/log.py` + `scripts/log.sh`).
- `agents/gate-auditor.md`: Isolated clean-context read-only subagent for multi-skill pre-commit `CG-01`..`CG-18` verification.
- `rules/AGENTS.md`: Compact routing policy, Plan-Handoff Gate survivability, Two-Track Evidence Standard, Top-6 diff locks with mandatory Gate Receipt, and lifecycle chains.
- `CONTRIBUTING.md` & `scripts/verify_plugin.py`: Enforced bloat/LF budgets, self-tests (`tests/`), cross-plugin sanitization check, and `.githooks/pre-commit` hook setup (`--install-hooks`).

## Credits & Attribution

The `interrogate`, `blast-radius`, `benchmark-checklist`, and `show-me-your-work` skills are adapted from `pstack` essentials; preserve upstream attribution and license terms when redistributing.
