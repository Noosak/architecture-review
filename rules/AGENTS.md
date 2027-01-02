# Engineering Workflow & Principles

Skip unused steps on Q&A/trivial edits. Locate phase from issue/branch/anchor; `read_file` phase's 1-3 `SKILL.md` before reads (disjoint subagents, 0 dup repo reads); user replies start `Skills: [...]` (`none`).

1. **Triage (`interrogate`)**: Single item -> 2/3. On `>=2` sibling bugs, shadow state, or cracked base, map roots & split issues (`substrate -> hub -> consumer`) first.
2. **Anchor (`tdd`, domain skill)**: Prove fail-before (bugs) or baseline contract (`0->1`/refactor) via real SDK/spec/binary truth; sync issues first.
3. **Design (`systems-architecture`, `formal-verification`)**: 1 branch (`<base>...HEAD`) per ownership unit; freeze `<=4`-line `scratch/.task_anchor.md`.
4. **Exec (lang/domain)**: Anchor -> evolve primitive via native tools (no weak tests/specs or fake `exit 0`). **Circuit-Breaker**: on lower bugs or patch flags, STOP, undo slice edits, align user, return to 1/2.
5. **Audit & Unload (`blast-radius`, `gate-auditor`, `show-me-your-work`)**: Pass `git diff`, `.task_anchor.md`, logs, and `SKILL.md` to `gate-auditor`; fix, merge/PR, log, rm `.task_anchor.md` (`production-readiness` at release).

Omit praise; anchor `[Committed]` to `file:line`/spec/`X/Y`; mark `[Unverified]`; stop: `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, `[BLOCKED_MISSING_PREREQ]`. Keep repo rules local; question `~500L`/parser helpers.
