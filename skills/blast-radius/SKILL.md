---
name: blast-radius
description: "Short pitfall card for tracing what a change could break outside the diff and verifying the key safety fact by running real code."
---

## Pitfalls & Red Lines
- Direct caller `grep` misses breakage: check teardown/lock order, stale epoch/ABA, rolling wire compatibility, error-class consumers, and conditional build targets.
- Check wrapper forwarding drops, exhaustive match bypasses, self-clobbering guard resets, and wall-clock timeout regressions.
- Never invent callers or APIs; never claim safety from prose alone ("you said so").
- Prove the single key safety fact by running the narrowest real test, repro script, or live binary instead of mocking away the seam.
- Clearly separate confirmed risks (`file:line`), cleared checks, and unproven external boundaries.

## Native Tools & Authoritative Sources
- LSP call/reference graphs (`serena`, `fw_context`), `git log`/`git diff`, and the project's native test runner.

## Stop Boundaries
- Mark unrunnable external binaries, services, or hardware explicitly as **unproven** (`[OUT_OF_BOUNDARY]` or `[BLOCKED_MISSING_PREREQ]`).
