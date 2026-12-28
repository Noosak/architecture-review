# Review Rubric

Apply whichever lenses fit the diff; align detailed lifecycle and build checks with [completion-gate-checklist.md](../../systems-architecture/references/completion-gate-checklist.md). Trace concrete call paths (`file:line`) — never assert speculative bugs without a call chain.

## Correctness
- **Edge cases & bounds**: empty inputs, nil/null, integer wrap/overflow, encoding, concurrent access.
- **Error taxonomy & no silent discard**: preserve `Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault` across FFI/IPC; flag silent `let _ =` / empty `catch` without an explicit drop counter.
- **Crash consistency**: durable state commits atomically (`write-temp -> fsync -> atomic rename` or A/B slots + `magic/version/length/integrity` headers) and rejects torn writes.
- **Init rollback & Drain-Before-Free teardown**: reverse `k/N` rollback without sibling clobber; symmetric attribute restore on `release`/`isolate` & mode switch; ban orphan threads/external aborts; verify `Stop Admission -> Cancel -> Bounded Drain/Join -> Free`.
- **Generation / Epoch fencing**: reusable slots, timers, and async handles bind monotonic `generation`/`epoch` fences so late completions drop without ABA corruption.
- **Hot-path, `1-to-N` & call context**: zero per-packet heap alloc/format/control locks on data paths; buffered framing (`flush-before-idle`); `O(1)` reactor or bounded `M`-worker pool; ISR/held-lock/same-executor deadlock freedom.
- **Monotonic clocks & backpressure**: local monotonic clocks only (no wall clock or raw cross-domain subtraction); credits published only after commit; ban lossy overwrite on discrete reliable control channels; require drop counters on lossy stream rings.
- **Budgets, hysteresis & numerical parity**: single `RetryBudget`, `enter != exit` hysteresis, inner `<` outer waits, symmetric R/W deadlines, event-driven cancel (no timeout polling), `>= 1` production caller per guard, and CPU reference parity + `NaN`/`Inf` isolation.

## Root Causes vs. Symptoms
- Flag guards, casts, or retry loops masking a broken peer/lower contract, stretched timeouts hiding blocking work, or prose warnings where types/compile-time asserts should enforce the invariant.

## Structural Integrity
- **Parse-at-ingress & threat proportionality**: validate untrusted wire/file/IPC inputs once at boundaries (`offset+len`, bounds, traversal); neither weaken privileges nor inject phantom auth into exempt tiers.
- **3-tier compatibility & `1:1` Extract-and-Retire**: delete internal dual-paths immediately; lock unavoidable cross-layer mirrors with compile-time asserts; fail closed on decoupled IPC/wire version mismatch.
- **Cohesion & transitive isolation**: reject `*common*` sinks, multi-OS monoliths (`1 backend <-> 1 file`), shallow state-machine fragmentation, re-export laundering, global mutable hooks, and transitive config-macro/ABI leaks.
- **Wrapper & dispatch completeness**: no silent wrapper method drops or wildcard matches hiding missing variants.

## Verification
- **Sans-I/O & falsifiable oracles**: deterministic clocks/vectors (no `sleep(...)` sync), exact error assertions (never bare `is_err()`), end-of-test conservation (`active_leases == 0`, `bytes_sent == bytes_verified`), and shared real fixtures.
- **Realistic external samples (anti-fixture drift)**: pair synthetic unit tests with realistic external payloads/layouts — real toolchain merged binary segments, zero-padded/aligned wire sizes, raw OS/driver error codes and struct layouts (not high-level mock enums), and exhaustive response-validator coverage across all supported opcodes.
- **Matrix & anti-hallucination**: minimal-profile dep exclusion, distinct split artifacts, touched features/targets/scripts actually executed (`[Unverified Modified Target]`/`[Unverified Target Branch]` if skipped); flag unanchored register/pin/ABI guesses (`[BLOCKED_SPEC_UNANCHORED]`), mock substitutes for missing solvers/hardware, and `exit 0` fake passes.

## Complexity & Security
- Cut dead code, vestigial flags, single-caller speculative abstractions, and leftover migration scaffolding.
- Trace every tainted input to its sink: injection (`SQL`, shell, `TSV` formula prefixes incl. whitespace, `HTML`), authz bypass, credential/local-path leaks, `TOCTOU`, and asymmetric parsing DoS.
