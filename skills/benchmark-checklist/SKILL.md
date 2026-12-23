---
name: benchmark-checklist
description: "Short pitfall card for vetting performance numbers (limiter, tuning parity, physical limits, errors, repeatability, real work)."
---

## Pitfalls & Red Lines
- Never compare debug vs. release builds or mismatched cache/batching configs.
- Check physical ceilings (link/bus/RAM/CPU) and Amdahl's law; faster than physics means a cache, no-op, or fast error path.
- Never report throughput without checking error/retry/timeout counts, trailing status codes, and non-trivial payload equality.
- Profile separately so profiler overhead never contaminates reported timings; watch whether the load generator saturated first.
- Run at least 5 interleaved runs (`A, B, A, B, ...`) and report median + range; single runs are ballpark only (`n=1`).
- Confirm the timed work actually executed end-to-end and was not optimized away or skipped on timeout.

## Native Tools & Authoritative Sources
- Project native benchmark harness (`cargo bench`, `pytest-benchmark`, or hardware profiler).

## Stop Boundaries
- Call the verdict `inconclusive` (`[BLOCKED_MISSING_PREREQ]` / `[OUT_OF_BOUNDARY]`) when the limiter, tuning parity, error count, or real execution is unverified.
