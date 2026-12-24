---
name: production-readiness
description: "Production hardening and release readiness checklist for systems software, embedded firmware, daemons, and services (release builds, monotonic clocks/budgets, hot-path determinism, drain-before-free teardown, epoch fencing, fault recovery, threat-model proportionality, observability, and falsifiable gates)."
---

# Production Readiness Checklist

Verify every applicable item against real code and dynamic runs — never mark ready on assumption.

## 1. Build, Optionality & Reproducible Release Artifacts
- Verify release optimization flags, LTO/symbol stripping, locked dependencies (`Cargo.lock` / exact SDK pins), and zero reliance on debug-only `assert()` guards for safety.
- Confirm target runtime ABI, CPU architecture, section budgets, distinct build outputs for separate-role binaries (no aliased/hardlinked copies), and minimal dependency closure excluding optional heavy crates.

## 2. Timebases, Hot-Path Determinism & Resource Hygiene
- **Monotonic clocks & budget ordering**:
  - Every timeout, lease, watchdog, and backoff uses a local monotonic clock (never wall-clock time or unaligned cross-clock timestamp subtraction) and stays strictly below enclosing health/lease ceilings.
  - Bind symmetric configurable `write_timeout` alongside `read_timeout`, use `0-Hz` event-driven cancellation (no `<= 250ms` timeout-polling), and offload slow work to cancellable async tasks.
- **Hot-path determinism & bounded backpressure**:
  - Pre-allocate fixed data-plane rings/pools (zero hot-path heap alloc/format/locks); coalesce framed I/O (buffered read + burst `flush-before-idle`); scale `1-to-N` via `O(1)` reactor or bounded `M`-worker pool + cached OS handles.
  - Never put `drop-oldest`/`drop-newest` on discrete control channels; increment explicit discontinuity/drop counters on lossy streams; cap retries (`RetryBudget`), per-byte parsing work, and partial-frame holds.
- **Churn, epoch fencing & teardown drain**: Unwind failed step `k/N` init (`1..k-1`) without clobbering siblings; fence reusable slots/handles with monotonic `generation`/`epoch` IDs against late callbacks; ban detached threads and shut down strictly as `Stop Admission -> Cancel -> Bounded Drain/Join -> Free Pools`.

## 3. Fault Handling, Compatibility & Threat Alignment
- **Parse-at-ingress & error preservation**: Validate untrusted wire/file/IPC inputs once at trust boundaries (`offset + len` overflow, bounds, path traversal); preserve typed error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) without silent `let _ =` discards or panics.
- **Threat-model proportionality**: Match security controls to declared tier requirements — never weaken enforced privilege isolation or bolt redundant auth state onto explicitly non-threat-modeled local/open paths.
- **Crash-consistent storage & rolling wire contracts**: Commit persisted state atomically (`write-temp -> fsync -> atomic rename` or A/B slots + `magic/version/length/integrity` headers); negotiate versions fail-closed across decoupled IPC or cross-device wire peers.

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
