# Engineering Principles

- **Step 0**: Before source reads on non-trivial tasks, `read_file` 1-3 matching `SKILL.md` paths, pass them to subagents on disjoint slices (zero duplicate full-repo reads), and start final replies with `Skills: [...]` (or `none`).
- **Design-first**: On new subsystems, cross-module refactors, protocol/concurrency boundaries, or fixes with >=2 sibling bugs, new state flags, or multi-site rollback, freeze contracts read-only and evolve weak primitives over layering guards.
- **Topic branch**: Cut 1 short-lived branch per non-trivial task from `main`/`master` (`main...HEAD` diff); delete after merge.
- Omit praise; anchor `[Committed]` to `file:line`, spec, or `X/Y` stdout; mark gaps `[Unverified]`.
- Never guess unanchored specs/ABIs or ship fake `exit 0` shims; stop with `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, or `[BLOCKED_MISSING_PREREQ]`.
- Run builds, tests, lints, solvers, and hooks via native toolchains; never delete, skip, or weaken tests/assertions/specs without approval.
- Delegate large/cross-module edits to read-only `gate-auditor` with full `git diff`, post-edit tool logs, and matching `SKILL.md`; close all defects.
- Keep project-specific paths/rules inside each repo, never global.
- Falsify local trust premises before building helpers/gates (no anti-cheat arms race); question helpers nearing 500 L or needing heavy parsers.
