---
name: production-readiness
description: "Production hardening and release readiness checklist for systems software, embedded firmware, daemons, and services (release build flags, timeouts and resource bounds, fault recovery, graceful shutdown, security hygiene, observability, and verification gates). Use when preparing code for production deployment, hardening a prototype into a release, or reviewing operational readiness."
---

# Production Readiness Checklist

Turn prototype code into reliable production software before release. Verify every applicable gate in [completion-gate-checklist.md](../systems-architecture/references/completion-gate-checklist.md) (`CG-05`..`CG-16`) against real code and tests — never mark ready by assumption.

## 1. Build, Optionality & Reproducible Release Artifacts
- Verify production build configuration: release optimizations, LTO, symbol/debug stripping, locked dependencies (`Cargo.lock` / exact SDK pins), and zero reliance on debug-only asserts for safety (`CG-13`..`CG-15`).
- Confirm target runtime ABI, CPU architecture, binary/memory section budgets, negative separation of split deliverables, and minimal-profile dependency closure exclusion.

## 2. Timeouts, Bounds & Resource Hygiene
- **Bounded I/O & monotonic budget ordering (`CG-11`)**: Every I/O, IPC, and lock wait has a bounded timeout or cancellation path strictly below enclosing health, lease, watchdog, or stall ceilings; offload long blocking operations to bounded async tasks with cooperative cancellation.
- **Hard limits & retry containment (`CG-10`, `CG-12`)**: Cap queue depths, frame sizes, concurrency, memory pools, per-byte parsing work, and partial-frame hold times; enforce a single retry owner (or decreasing `RetryBudget`) per causal chain.
- **Leak-free churn & partial-init rollback (`CG-06`)**: Connect/disconnect churn, mid-init failures at step `k/N`, malformed frames, and cancellations cleanly reclaim buffers, descriptors, leases, and background tasks without clobbering active siblings.

## 3. Fault Handling, Compatibility & Crash Consistency
- **Error classification preservation (`CG-08`)**: Validate untrusted inputs at boundaries; preserve retryable vs. fatal error taxonomy across IPC/FFI boundaries without panics or opaque string flattening.
- **Crash-consistent storage & rolling wire contracts (`CG-05`)**: Persist state atomically (`write-temp -> fsync -> atomic rename` or A/B slots with `magic/version/length/integrity` headers); enforce explicit version/capability negotiation and fail-closed mismatch rejection on decoupled local IPC or cross-device wire peers.
- **Idempotent restart & recovery**: Drain in-flight work deterministically on shutdown and recover cleanly after process restart, link drop, or host reboot.

## 4. Security & Operational Boundaries
- Run services with least privilege and restricted config/key file permissions; never emit secrets, tokens, or private keys in logs, errors, or temp files.
- Keep listener bind addresses and firewall/export scope explicitly scoped (no unintended WAN exposure).

## 5. Observability & Diagnostics
- Emit structured lifecycle, fault, and boundary-rejection counters (errors by cause, retries, timeouts, queue drops, active sessions, latency) without hot-path allocations or log storms.

## 6. Release Verification Gate (`CG-15`, `CG-16`)
- Clean test suite + static analysis (`clippy`, `clang-tidy`, sanitizers) green on the exact commit being shipped across modified non-default features and conditionally-guarded targets.
- Assert **exact error variants/codes** on negative tests (never bare `is_err()`), verify **end-of-test resource/byte conservation** (`active_leases == 0`, `bytes_sent == bytes_verified`), run real target smoke checks (not symmetric mocks only), and pair with `blast-radius` and `benchmark-checklist`.
