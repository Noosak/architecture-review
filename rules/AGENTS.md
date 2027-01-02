# Engineering Workflow & Principles

Locate phase from issue/branch/anchor; `read_file` that phase's 1-3 `SKILL.md` before source reads (disjoint subagents, 0 duplicate repo reads); start replies `Skills: [...]` (or `none`).

1. **Triage (`interrogate`)**: Local bug -> 2. On `>=2` sibling bugs, shadow state, or cracked base, map roots & split issues (`substrate -> hub -> consumer`) first.
2. **Anchor (`tdd`, domain skill)**: Prove fail-before on unmodified code via real SDK/spec/binary truth; sync issue anchors first.
3. **Design (`systems-architecture`, `formal-verification`)**: 1 branch (`main...HEAD`, delete on merge) per ownership unit; freeze `<=4`-line contract in `scratch/.task_anchor.md`.
4. **Exec (lang/domain skill)**: Fail-before -> evolve primitive via native tools (no weakened tests/specs or fake `exit 0`). **Circuit-Breaker**: on lower bugs or cross-layer patch flags, STOP, revert, return to 1/2.
5. **Audit & Unload (`blast-radius`, `gate-auditor`, `show-me-your-work`)**: Pass `git diff`, `.task_anchor.md`, post-edit logs, and `SKILL.md` to `gate-auditor`; fix all, merge, log, unload (`production-readiness` at release).

Omit praise; anchor `[Committed]` to `file:line`/spec/`X/Y`; mark `[Unverified]`; stop: `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, `[BLOCKED_MISSING_PREREQ]`. Keep repo rules local; question `~500L`/parser helpers.
