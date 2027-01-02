# Engineering Workflow & Principles

Skip unused steps on Q&A/trivial work. Locate phase from issue/branch/anchor; `read_file` phase's 1-3 `SKILL.md` first (disjoint subagents, 0 dup reads); user replies start `Skills: [...]` (`none`).

1. **Triage (`interrogate`)**: Single item -> 2/3. On `>=2` sibling bugs, shadow state, or bad base, map roots & split issues (`substrate -> hub -> consumer`) first.
2. **Anchor (`tdd`, domain)**: Prove fail-before (bugs) or baseline contract (`0->1`/refactor) via real SDK/spec/binary truth; sync issues first.
3. **Design (`systems-architecture`, `formal-verification`)**: Read-only `<=4`-line contract (1 owner) & proofs.
4. **Exec (lang/domain)**: Cut branch (`<base>...HEAD`), write `<artifact>/scratch/.task_anchor.md`, anchor -> evolve via native tools (no weak tests or fake `exit 0`). **Circuit-Breaker**: on lower bugs/patch flags, STOP, undo slice edits, rm `.task_anchor.md`, align user -> 1/2.
5. **Audit & Unload (`blast-radius`, `gate-auditor`, `show-me-your-work`)**: Pass on-disk `git diff`, `.task_anchor.md`, logs, `SKILL.md` to `gate-auditor`; fix, merge/PR, log, rm `.task_anchor.md` (`production-readiness` at release).

Omit praise; tie `[Committed]` to `file:line`/spec/`X/Y`; mark `[Unverified]`; stop: `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, `[BLOCKED_MISSING_PREREQ]`. Keep repo rules local; question `~500L` helpers.
