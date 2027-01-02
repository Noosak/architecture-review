# Task Anchor Contract & Phase 3->5 Lifecycle

Freeze a `<= 4`-line contract for each stateful, cross-module, or multi-slice unit before editing production code:

1. **Owner & Scope**: `<single authoritative module/struct owning the state> | Out-of-bounds: <lower/peer layers>`
2. **Delete (`Delta <= 0`)**: `<duplicate shadow fields, legacy shims, or post-hoc sync helpers removed; "none" on 0->1>`
3. **Converge**: `<level-triggered invariant (desired != actual / Stop -> Cancel -> Drain -> Free) & symmetric restore pair>`
4. **Falsify**: `<real-seam fail-before check (bugs/gates) or contract/negative + parity check (0->1/refactors) + native gate>`

## Lifecycle
- **Plan Mode (read-only)**: Include these 4 lines at the top of the plan handoff (do not edit files in read-only planning).
- **Phase 4 Start**: Persist the 4 lines to `<artifactDir>/scratch/.task_anchor.md` (outside repo roots) before production edits.
- **Phase 5 Audit**: Pass `<artifactDir>/scratch/.task_anchor.md` with `git diff` and post-edit logs to `gate-auditor`.
- **Phase 5 Unload**: Delete `<artifactDir>/scratch/.task_anchor.md` after merge/PR and decision-log checkpoint so obsolete anchors never leak into later slices.
