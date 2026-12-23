---
name: production-readiness
description: "Short pitfall card for production hardening (release builds, monotonic clocks, hot-path determinism, drain-before-free teardown, crash consistency)."
---

## Pitfalls & Red Lines
- Never rely on debug-only `assert()` guards for runtime safety; verify locked deps and release flags (LTO/strip).
- Check non-default features and cross-target branches; never treat skipped targets as green.
- Keep data planes pre-allocated and free of hot-path heap allocs, formatting, and shared control locks.
- Enforce local monotonic clocks, symmetric R/W timeouts, `0-Hz` idle cancellation, and explicit lossy drop counters.
- Unwind `k/N` partial init cleanly; shut down strictly as `Stop -> Cancel -> Drain -> Free`.
- Persist durable state atomically (`write-temp -> fsync -> rename`) with version + integrity headers.
- Never log credentials, tokens, or swallowed boundary errors; run deterministic tests without `sleep(...)` sync.

## Native Tools & Authoritative Sources
- Native release builds, sanitizers, linters, `cargo test --locked` / `CTest` / `pytest`, and `references` in `../systems-architecture/`.

## Stop Boundaries
- Disclose unrun targets or missing toolchains as `[Unverified]` / `[BLOCKED_MISSING_PREREQ]`; hardware timing/durability beyond static review is `[OUT_OF_BOUNDARY]`.
