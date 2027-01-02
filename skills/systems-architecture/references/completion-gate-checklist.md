# Task Anchor Contract & Phase 3->5 Lifecycle

Draft a `<= 4`-line contract for each stateful, cross-module, or multi-slice unit before editing production code:

1. **Owner & Scope**: `<single authoritative module/struct owning the state> | Out-of-bounds: <lower/peer layers>`
2. **Delete (`Delta <= 0`)**: `<duplicate shadow fields, legacy shims, or post-hoc sync helpers removed; "none" on 0->1>`
3. **Converge**: `<level-triggered invariant (desired != actual / Stop -> Cancel -> Drain -> Free) & symmetric restore pair>`
4. **Falsify**: `<fail-before check (bugs/gates), contract + negative checks (0->1), or baseline parity + boundary checks (refactors)>`

## Lifecycle
- **Phase 3 / Plan Mode (read-only)**: Draft these 4 lines at the top of the plan handoff (zero repo or file edits while read-only).
- **Phase 4 Start**: Cut `<base>...HEAD` branch and persist the 4 lines to `<artifactDir>/scratch/.task_anchor.md` (outside repo roots) before production edits.
- **Circuit-Breaker Abort**: Undo current-slice edits and delete `<artifactDir>/scratch/.task_anchor.md` before returning to Phase 1/2 and aligning with the user.
- **Phase 5 Audit**: Pass on-disk `git diff`, `<artifactDir>/scratch/.task_anchor.md`, and post-edit tool log file paths to `gate-auditor`.
- **Phase 5 Unload**: Delete `<artifactDir>/scratch/.task_anchor.md` after merge/PR and decision-log checkpoint so obsolete anchors never leak into later slices.
