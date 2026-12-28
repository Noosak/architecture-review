---
name: production-readiness
description: "Production hardening and release readiness checklist for systems software, embedded firmware, daemons, and services (release builds, monotonic clocks/budgets, hot-path determinism, drain-before-free teardown, epoch fencing, fault recovery, threat-model proportionality, observability, and falsifiable gates)."
---

# Production Readiness Checklist

Verify every applicable item against real code and dynamic runs — never mark ready on assumption.

## 1. Build, Optionality & Reproducible Release Artifacts
- Verify release optimization flags, LTO/symbol stripping, locked dependencies (`Cargo.lock` / exact SDK pins), and zero reliance on debug-only `assert()` guards for safety.
- Confirm target runtime ABI, CPU architecture, section budgets, distinct build outputs for separate-role binaries (no aliased/hardlinked copies), and minimal dependency closure excluding optional heavy crates.

## 2. Runtime Determinism, Clocks & Lifecycle
Release sign-off confirms the `systems-architecture` (§3–§4) invariants hold in built code and dynamic runs:
- **Clocks & budgets**: Local monotonic clocks only; inner waits `<` outer ceilings; symmetric configurable R/W deadlines; `0-Hz` event-driven cancel (no `<= 250ms` polling); slow work offloaded off hot paths.
- **Hot-path & backpressure**: Fixed pre-allocated pools (zero hot-path heap/format/locks); coalesced framed I/O (`flush-before-idle`); bounded `1-to-N` scaling; no lossy overwrite on discrete control channels; drop/discontinuity counters on lossy rings; bounded `RetryBudget` and partial-frame holds.
- **Init/teardown & fencing**: Reverse `k/N` init rollback; monotonic `generation`/`epoch` fencing on reusable handles/slots; zero detached threads; strict `Stop Admission -> Cancel -> Bounded Drain/Join -> Free Pools`.

## 3. Faults, Compatibility & Threat Alignment
Confirm `systems-architecture` (§1, §5) boundaries remain enforced:
- **Ingress & errors**: Untrusted wire/file/IPC inputs validated once at boundaries (`offset + len`, bounds, traversal); typed error classes preserved with zero silent `let _ =` discards or panics.
- **Threat & persistence**: Auth matches declared tier (no weakened isolation or phantom auth on exempt tiers); durable writes commit atomically with integrity headers; decoupled IPC/wire versions negotiate fail-closed.

## 4. Operational Boundaries & Observability
- Run services with least privilege, restricted key/config permissions, intentional listener scopes, and zero leaked secrets/tokens in logs or errors.
- Expose structured boundary-rejection counters, drop counts, retries, timeouts, active sessions, and latency metrics without hot-path allocations.

## 5. Native Release Verification
- Clean tests + linters/sanitizers green across modified non-default features and conditionally-guarded targets (`[Unverified]` if skipped).
- Keep timing/IO injectable (`Sans-I/O`), ban fixed `sleep(...)` sync in concurrency tests, assert exact error variants/codes (never bare `is_err()`), verify end-of-test conservation (`active_leases == 0`), and pair with `blast-radius` + `benchmark-checklist`.

## Boundary & Stop Conditions
- **Out of boundary**: Checklist review cannot certify physical durability, unrun cross-target builds, or real-hardware fault recovery from source inspection alone.
- **Forbidden wrong defaults**: Never mark release checks `PASS` from skipped runners, mock-only fault paths, debug-only `assert()` guards, or unexecuted conditional branches.
- **Fail-closed stop**: Disclose every unrun target, feature branch, or missing release toolchain as `[Unverified]` or `[BLOCKED_MISSING_PREREQ]`.
