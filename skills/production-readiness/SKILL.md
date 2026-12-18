---
name: production-readiness
description: "Production hardening and release readiness checklist for systems software, embedded firmware, daemons, and services (release build flags, timeouts and resource bounds, fault recovery, graceful shutdown, security hygiene, observability, and verification gates). Use when preparing code for production deployment, hardening a prototype into a release, or reviewing operational readiness."
---

# Production Readiness Checklist

Use this to turn working prototype code into reliable production software before deployment or release. Check each domain against real code and tests — never mark an item ready on assumption.

## 1. Build & reproducible release artifacts
- Verify production build configuration: release optimization flags, LTO/symbol stripping strategy, pinned dependencies (`Cargo.lock` / lockfiles / exact SDK versions), and zero reliance on debug-only checks for safety or input validation.
- Confirm target runtime ABI compatibility (target OS/ABI, CPU architecture, binary and memory section budgets).

## 2. Timeouts, limits, and resource hygiene
- **Every I/O and IPC operation has a timeout or cancellation path** — no infinite blocking on dead peers, stalled device links, or unresponsive sockets.
- **Monotonic cross-layer timeout & budget ordering**: Verify that synchronous blocking steps and inner attempt/retry budgets remain strictly below every coupled layer's health-check, lease, watchdog, or stall-detection ceiling along the same causal path. Never mask a slow synchronous operation by stretching adjacent timeouts or retry windows past an enclosing ceiling; offload long-running work from shared control or event loops into bounded asynchronous execution with explicit progress/completion status and cooperative cancellation.
- **Hard upper bounds** on message sizes, queue depths, retry counts, concurrency, and memory pools, plus **bounded cascading retry amplification** (a single retry owner per causal chain or a shared strictly decreasing `RetryBudget`) and **worst-case per-input-byte work & slot-hold bounds** at untrusted ingress (keyed hashing, linear-time parsing ceilings without unbounded backtracking, and partial-frame slowloris eviction).
- **Leak-free under churn**: Repeated connect/disconnect, malformed frames, and error paths release all buffers, file descriptors, locks, and slots cleanly.

## 3. Fault handling, restart, and graceful shutdown
- Validate all external inputs at system boundaries and return explicit, actionable errors (never panic/crash a daemon or firmware on bad peer input).
- Verify **crash consistency** for persisted files and flash/NVM state: commit updates atomically (`write temp -> fsync -> atomic rename` or dual-slot A/B commits with `magic/version/length/integrity` headers) and validate framing/checksums on reload so torn writes fail closed rather than loading half-written state.
- Design startup, shutdown, and reconnect paths to be **idempotent**: clean drain of in-flight work, deterministic resource teardown, and safe auto-recovery after process restart, link drop, or host reboot (verify service startup/dependency ordering and watchdog recovery).

## 4. Security & operational boundaries
- Run services with least privilege (dedicated non-root user, restricted file permissions on configs/keys).
- Never commit or print credentials, private keys, or tokens in logs, error messages, or temporary files.
- Keep firewall/bind-address scope intentional (do not expose LAN/internal admin ports to WAN unintentionally).

## 5. Observability & diagnostics
- Emit concise, structured or consistently leveled logs for lifecycle events, state transitions, and failure causes — without log storms or hot-path allocations.
- Expose key health signals and counters (error counts, retries, timeouts, queue drops, active sessions, throughput/latency) so operators can diagnose issues without attaching a debugger.

## 6. Release verification gate
- Clean test suite + static analysis (`clippy`, `clang-tidy`, sanitizers) green on the exact commit being shipped.
- Real end-to-end smoke test on the target environment/hardware (not mocks only).
- Risky diffs vetted with `blast-radius`; performance-critical changes vetted against baseline with `benchmark-checklist` to confirm zero regression.
