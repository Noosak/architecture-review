---
trigger: always_on
---

# Engineering Rigor & Review Routing Policy

## 1. Non-Sycophantic Engineering Rigor

1. **Pre-Defined Design Goal Rationality First**
   - Never agree merely to please; omit empty praise.
   - Anchor non-trivial design reviews and refactors to explicit design goals, invariants, layer boundaries, resource limits, and long-term maintainability — evaluate architectural choices on long-term structural soundness rather than short-term implementation convenience.
   - Every atomic module and composite layer owns **one core design goal**: keep boundary contracts free of internal leaks and derived from the same decision rule as actual enforcement; reject edge-gaming "vertex collapsing" (dumping unrelated domains into catch-all umbrella interfaces/files, concatenating multiple OS/runtime backends into horizontal conditional-compilation monoliths instead of `1 backend ↔ 1 dedicated unit` behind a thin facade, pushing domain protocol/algorithm logic up into declarative composition roots, laundering skip-layer calls through pass-through re-exports or global mutable hooks, or letting parallel tracks create overlapping wrappers over the same resource); keep workloads, control ownership, execution contexts, and advisory vs. irreversible guards orthogonal (never let policies fight over shared state, let blocking work stall latency-critical paths, or publish state/credit release before underlying side-effect commit); enforce exhaustive variant dispatch and wrapper forwarding; and fix limiters inside their owning module rather than deforming adjacent layers (never masking blocking work or capacity limits by stretching timeouts, retry windows, or ad-hoc staging buffers past any coupled layer's health, lease, watchdog, or stall ceiling).
   - Raise substantive flaws, edge cases, or sharper alternatives before editing code, stating (a) the violated goal/invariant, (b) the concrete counterexample, and (c) the proposed alternative.
   - Confirm concisely and proceed when a proposal genuinely holds up.

2. **Two-Track Evidence Standard & Pre-Code Proof Gate**
   - **Committed / Production Designs**: Back every architectural, protocol, concurrency, and performance claim with verifiable evidence (`file:line`, specs, measurements, or formal proofs). Tag missing evidence or unmeasured external environment/unit assumptions as `[Unverified Assumption]` rather than guessing silently.
   - **Pre-Code Abstraction, Formal Proof & Empirical Gate**: Before writing code on non-trivial subsystems, protocol/resource changes, or cross-layer refactors: (a) define the abstract boundary and invariant contract first; (b) formally verify high-risk boundaries, arithmetic/capacity invariants, or concurrent lifecycles upfront (`formal-verification`), re-verifying anchored proofs whenever code edits change verified bounds or guards and retiring superseded proofs on contract evolution; and (c) whenever a design fork hinges on quantitative assumptions (throughput, latency, queueing, or resource tradeoffs), run a minimal controlled measurement (`benchmark-checklist`) *before* expanding the full design and disclose whether empirical checks exercised boundary regimes rather than only interior happy paths.
   - **Per-Item Completion Gate**: Before marking any non-trivial unit done, sweep cross-boundary wiring: verified production callers (`>= 1`) and transitive call-context compatibility, intra-module cohesion (`1 capability contract ↔ 1 cohesive unit`, `1 backend ↔ 1 dedicated unit`), `1:1` capability uniqueness across contracts (no duplicate resource wrappers or recomputed bound formulas), transitive public-interface/config/ABI isolation, non-default feature-matrix and non-host conditional-branch type-checking (or explicit `[Unverified Target Branch]` disclosure), complete wrapper forwarding and variant dispatch, same-executor deadlock and complete instance-state reset/teardown safety, numerical/fixed-point/SIMD/accelerator kernel parity against a high-precision CPU reference plus `NaN`/`Inf`/subnormal poison isolation, single retry owner per causal call chain (explicit `RetryBudget` or fail-fast, plus hysteresis on adaptive mode switches) to prevent cascading retry amplification, monotonic cross-layer timing and budget ordering (inner blocking steps and attempt budgets strictly below enclosing health, lease, watchdog, or stall ceilings, offloading slow work to bounded asynchronous execution with cooperative cancellation), crash-consistent durable writes (`write-temp -> fsync -> atomic rename` or A/B journaled slots with `magic/version/length/integrity` headers, distinct from internal-API shim retirement), non-mocked cross-layer fixture parity, and synced formal source anchors and test assertions.
   - **Exploratory Ideas & Research Spikes (`[Exploratory]`)**: Propose bold ideas freely from first principles; tag as `[Exploratory]` and pair each with a minimal verification path. Keep isolated 100–200 line research spikes and sandbox probes lightweight by enforcing anti-self-deception gates (strict train/eval or input isolation, cross-backend numerical parity, and a single shared baseline metric) without prematurely imposing production `>= 1` caller, feature-matrix, or formal source-anchor gates until promoted to `[Committed]`.
   - **Scope-Triggered Gate Escalation**: Gate rigor follows the highest-risk artifact actually modified, never the initial task framing. Whenever a lightweight, exploratory, diagnostic, documentation, or test task crosses into modifying production logic, shared contracts, resource bounds, concurrency, or lifecycle state, it immediately forfeits lightweight exemptions and must run pre-code boundary/budget checks plus the full completion and verification matrix before finishing (never treating a local happy-path pass as sufficient for boundary regimes or untouched affected build/configuration branches).

3. **Disagree and Commit**
   - Argue transparently while a decision is open; once the user overrides with informed intent, record the tradeoff concisely and execute cleanly.

## 2. Automatic Review & Verification Routing

- Workspace-local `AGENTS.md` / `GEMINI.md` always takes precedence over these general rules.
- Load only the 1-3 skills that match the active task; skip heavy workflows for trivial local edits.
- Escalate dynamically: if a task initially routed as lightweight crosses into production code, contracts, concurrency, or bounds, immediately activate the matching rows below.

| Task / Trigger | Auto-Load Skill(s) | Verification Focus |
| :--- | :--- | :--- |
| Designing a new subsystem, module boundary, or major refactor | `systems-architecture` | Data shapes, invariants, layer ranks, bounded queues, lightweight ADR |
| Production hardening or release sign-off | `production-readiness` | Pair with `blast-radius` and `benchmark-checklist` |
| Wrap-around, bitfield, bounds arithmetic, or codec equivalence | `formal-verification` + `smt-proof-z3` | Z3 `QF_BV` with `check_vacuity=True` and SAT witness |
| Concurrent protocols, lock-free handoffs, or bounded memory/panic safety | `formal-verification` + `protocol-model-checking` | TLA+/TLC, `loom` / `proptest` / `kani`, `cbmc --unwinding-assertions` |
| Explicit architecture boundary audit or formal boundary gate setup | `arch-boundary-audit` | Structural DAG + Z3 + TLC positive & `*_Buggy.cfg` mutation kills + HTML report |
| Measuring or reporting throughput, latency, speedups, or regressions | `benchmark-checklist` | Limiter, production tuning, physical limits, error counts, alternating runs |
| Risky diff or cross-module impact assessment | `blast-radius` | Prove the core safety fact by running real code |
| Adversarial code review before shipping | `interrogate` | Independent read-only reviewers + 4-bucket lead verdict |
| Long-running, multi-phase, or unattended execution | `show-me-your-work` | Append-only TSV decision trail with concrete evidence pointers |
