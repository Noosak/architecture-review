---
name: benchmark-checklist
description: "Vet a performance measurement (limiter, tuning, physical limits, errors, repeatability, end-to-end relevance, and whether the work actually happened) before reporting or acting on a benchmark, speedup, or regression."
---

# Benchmark Checklist

Use this whenever producing or evaluating a performance number: before/after comparison, throughput/latency regression check, optimization loop, or library choice. Answer each question with evidence from a real run.

For a quick ballpark the user asked for, one run (`n=1`) is enough — still check questions 4 and 7 and state it is one run. A choice between options or a release/regression sign-off is never a ballpark.

## Before You Run Anything
- Write down the exact claim expected ("Streaming read throughput is 30% faster at median on 64 KB payloads").
- Read the measurement script/harness: note what it times, counts, and ignores.
- Check host/device load and core count; if busy, interleave sides (`A, B, A, B`) so both see the same noise and note it in the report.

## The 7 Questions
1. **Why not double?** Name the limiter. Profile in a separate run (never report profiled timings); inspect CPU, profiler samples, I/O wait, bus/network saturation, or syscall counts, and map the hotspot to source. Watch the load generator too — if it saturates first, you measured the load generator.
2. **Was it tuned?** Run every side the way production runs it: release builds, production flags/env, realistic batching/window/buffer settings, comparable warm/cold cache state, same versions and data.
3. **Did it break limits?** Check arithmetic against link/bus/disk bandwidth, core budget, and Amdahl's law (removing a 10% share yields at most ~11% speedup). Results past physical limits measured a cache, no-op, or bug.
4. **Did it error?** Count failures, retries, timeouts, and non-success responses, and verify outputs are correct — not just present.
   On split-phase or streaming protocols where bulk pipes return fixed-length zero-padded frames on fault and report status in a trailing query, assert both the trailing status code and non-trivial/reference payload equality.
5. **Does it reproduce?** Run each side at least 5 times, alternating (`A, B, A, B, ...`) so warmup, lazy init, caches, and drift favor neither. Report median and range; gaps smaller than run-to-run variation show no measurable difference.
6. **Does it matter?** Next to any microbenchmark, measure the end-to-end path a user waits on with realistic payloads and concurrency, and state the micro result as a share of the whole.
7. **Did it even happen?** Confirm the work actually ran inside the timed region: request reached server/device, bytes transferred and checked, result consumed rather than optimized away or skipped on timeout.

## Report
- Lead with the verdict: **faster**, **slower**, **no measurable difference**, or **inconclusive**.
- Give number with unit, run count, median and range, and limiter.
- Call **inconclusive** when the limiter is unnamed, a side ran untuned, or questions 4/7 were unchecked.

## Boundary & Stop Conditions
- **Out of boundary**: Cannot infer speedup, bottleneck, or regression verdicts from code reading, synthetic no-op loops, or untuned debug builds.
- **Forbidden wrong defaults**: Never report throughput without checking trailing status codes and payload equality, omit run count/median/range on comparisons, or extrapolate past physical ceilings.
- **Fail-closed stop**: Emit **`inconclusive`** (`[BLOCKED_MISSING_PREREQ]` / `[OUT_OF_BOUNDARY]`) whenever the limiter, tuning parity, error count, or real work execution could not be verified.
