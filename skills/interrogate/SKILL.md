---
name: interrogate
description: "Short pitfall card for adversarial code review to surface blind spots, contract weakening, and unanchored claims."
---

## Pitfalls & Red Lines
- Stay strictly read-only during review (`0` repo edits or in-tree temp files).
- Check whether tests, assertions, or formal specs were deleted or weakened alongside production changes.
- Verify error handling preserves typed failure classes without silent `let _ =` discards or bare `is_err()` tests.
- Challenge concurrency assumptions: lock/teardown ordering, stale epoch/ABA callbacks, partial `k/N` rollback, and unbounded queues.
- Reject unanchored multi-variant hardware/protocol claims recalled from memory without spec/code proof.
- Separate real blockers from stylistic nits; cite exact `file:line` and dynamic stdout.

## Native Tools & Authoritative Sources
- Native `git diff`, project compilers/tests/linters, and routed domain MCPs (`global-skill-router/kb_providers.json`).
- Review rubric references: `references/reviewer-prompt.md`, `references/rubric.md`, `references/code-quality-review.md`, `references/lead-judgment.md`.

## Stop Boundaries
- Emit `[BLOCKED_SPEC_UNANCHORED]` when correctness depends on missing specs, datasheets, or captures.
- Emit `[OUT_OF_BOUNDARY]` when review cannot substitute for solver proofs or live hardware runs.
