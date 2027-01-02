# Phase 3 Design Contract Self-Check

Use during Phase 3 (`systems-architecture`) to verify a single slice's boundary and ownership contracts before entering Phase 4 execution. Keep test-runner harnesses in `simulation-testing`/language skills and release packaging in `production-readiness`.

| Contract Domain | Trigger | Required Architectural Invariant |
| :--- | :--- | :--- |
| Cohesion & SSOT | New module, split, or shared state | `1` capability `<-> 1` deep module; `1` fact = `1` authoritative owner (zero shadow copies or post-hoc reconciliation helpers); delete superseded copies `1:1`. |
| Ingress & Compat | Wire/file/IPC, headers, storage, auth | Parse untrusted input once at ingress (`offset+len`, bounds, traversal); no forbidden sibling/macro leaks; fail-closed wire/IPC negotiation; atomic durable commits (`magic/version/length/integrity`); auth matches declared tier. |
| Wrapper & Dispatch | Wrappers, enums, error returns | Forward defaulted methods explicitly; match variants exhaustively; preserve error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) without silent discards. |
| Lifecycle & Fencing | Init, detach, mode switch, reusable handles | Reverse `k/N` rollback; symmetric attribute restore on release/switch; level-triggered convergence (`desired != actual`) and **`Stop -> Cancel -> Drain/Join -> Free`**; monotonic `generation`/`epoch` fencing against ABA. |
| Concurrency & Budgets | Hot paths, rings, clocks, retries | Zero hot-path heap/locks/`O(N)` scans; local monotonic clocks; publish credits after commit; ban lossy overwrite on reliable control; single `RetryBudget`, `enter != exit` hysteresis, inner `<` outer waits, `0-Hz` idle cancel. |
