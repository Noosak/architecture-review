# Engineering Principles

- Omit empty praise; anchor `[Committed]` claims to `file:line`, spec, or dynamic `X/Y` stdout. Disclose gaps as `[Unverified]`.
- Never guess unanchored specs/ABIs or ship fake `exit 0` shims; stop with `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, or `[BLOCKED_MISSING_PREREQ]`.
- Run all builds, tests, lints, formal solvers, and pre-commit checks via each project's own native toolchain and git hooks.
- Never delete, skip, or weaken tests, assertions, or formal specs alongside production changes without explicit approval.
- Delegate large or cross-module changes to read-only `gate-auditor` with the full `git diff` path, latest post-edit native tool log paths, and matching `SKILL.md` (never summaries or stale logs), and close all reported defects.
- Keep project-specific paths, rules, and constraints inside each project repo, never hardcoded globally.
- Before building helper/gate tools, falsify local trust/privilege premises (no same-domain anti-cheat arms race); stop and question the premise if a helper nears 500 L or needs heavy parsers.
