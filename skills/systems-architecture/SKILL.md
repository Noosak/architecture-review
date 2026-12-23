---
name: systems-architecture
description: "Short domain pitfall card for systems, protocol, embedded, and backend design (boundaries, concurrency lifecycles, teardown drain, monotonic clocks, wire evolution)."
---

## Pitfalls & Red Lines
- Keep one cohesive unit per capability (`1 backend <-> 1 file`); parse untrusted inputs once at trust ingress.
- Never silently drop reliable control messages; increment explicit drop/discontinuity counters on lossy stream rings.
- Avoid per-frame heap allocations, shared control locks, and unbounded thread-per-entity growth on hot paths (`1-to-N` via bounded pool or reactor).
- Use local monotonic clocks for every timeout, lease, and backoff; never mix wall-clock or remote timestamps.
- Fence reusable slots/handles with monotonic `generation`/`epoch` IDs against stale ABA callbacks.
- Unwind failed `k/N` init in reverse without clobbering siblings; shut down strictly as `Stop -> Cancel -> Drain -> Free`.
- Keep one `RetryBudget` owner per causal chain and `enter != exit` hysteresis on adaptive mode switches.
- Match wire evolution to tier: delete co-deployed internal shims; version-negotiate fail-closed on rolling IPC/wire; use atomic write-temp/fsync/rename + integrity headers on persisted state.

## Native Tools & Authoritative Sources
- Source index: `global-skill-router/kb_providers.json` and `config/coarse_routes.toml`.
- Native project runners: `cargo clippy` / `cargo test --locked`, `CMake` + `CTest`, `pytest`, LSP (`serena`, `fw_context`).
- Deep dive checklist: `references/completion-gate-checklist.md`.

## Stop Boundaries
- Emit `[OUT_OF_BOUNDARY]` for unmeasured physical/vendor behavior.
- Emit `[BLOCKED_SPEC_UNANCHORED]` when external protocol/hardware contracts are missing.
- Emit `[BLOCKED_MISSING_PREREQ]` when required native toolchains are unavailable.
