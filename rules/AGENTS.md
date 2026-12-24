# Engineering Principles

- **Step 0**: Before reading source files on non-trivial tasks, `read_file` 1-3 matching `SKILL.md` paths from `<skills>`, pass them to subagents on disjoint slices (no parent/child full-repo re-reads), and start your final reply with `Skills: [...]` (or `none`).
- **Design-first**: On new subsystems, cross-module refactors, protocol/concurrency boundaries, or fixes with >=2 sibling bugs, new state flags, or multi-site rollback, stay read-only to freeze contracts and evolve fragile primitives over layering guards.
- Omit empty praise; anchor `[Committed]` claims to `file:line`, spec, or dynamic `X/Y` stdout. Disclose gaps as `[Unverified]`.
- Never guess unanchored specs/ABIs or ship fake `exit 0` shims; stop with `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, or `[BLOCKED_MISSING_PREREQ]`.
- Run builds, tests, lints, solvers, and hooks via each project's native toolchain; never delete, skip, or weaken tests/assertions/specs without approval.
- Delegate large/cross-module edits to read-only `gate-auditor` with full `git diff`, latest post-edit tool logs, and matching `SKILL.md`, and close all defects.
- Keep project-specific paths and rules inside each repo, never hardcoded globally.
- Falsify local trust premises before building helper/gate tools (no anti-cheat arms race); question the premise if a helper nears 500 L or needs heavy parsers.
