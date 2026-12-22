---
name: benchmark-checklist
description: "Vet a performance measurement (limiter, tuning, physical limits, errors, repeatability, end-to-end relevance, and whether the work actually happened) before reporting or acting on a benchmark, speedup, or regression."
---

# Benchmark checklist

Use this whenever you produce or evaluate a performance number: a before/after comparison, a throughput or latency regression check, an optimization loop, or a library/configuration choice. Answer each question with evidence from a real run, not a guess about the code.

For a quick ballpark the user asked for, one run is enough. Still check questions 4 and 7, and state that it is one run. Skip the rest unless that run looks wrong. A choice between options or a release/regression sign-off is never a ballpark.

## Before you run anything

- Write down the exact claim you expect to make ("Streaming read throughput is 30% faster at median on 64 KB payloads"). The questions test that sentence.
- Read the measurement script or harness. Note what it times, counts, and ignores.
- Check host/device load and core count before measuring. If the machine is busy and you cannot stop the interference, interleave the sides (A, B, A, B) so both see the same noise, and state that in the report.

## The 7 questions

1. **Why not double?** Name the limiter.
   - Profile in a separate run you do not report, because profilers and tracers slow the work down.
   - Inspect CPU per process, profiler samples, I/O wait, bus/network saturation, or syscall counts, then map the hot spot to source.
   - Watch the load generator too: if it saturates first, you measured the load generator. If a change did not move the number, the limiter explains why — find it before calling the change useless.
2. **Was it tuned?** Run every side the way production runs it: release builds, production flags and env, realistic batching/window/buffer settings, comparable warm/cold cache state, and the same versions and data. If one side runs on debug or unoptimized defaults, you compared configurations, not implementations.
3. **Did it break limits?** Do the arithmetic.
   - Compare bytes per second with link/bus/disk bandwidth, and ops/sec times cost/op with core budget.
   - Compare time saved with the time the changed piece actually took (Amdahl's law: removing a piece that takes 10% of the run can make the run at most ~11% faster).
   - A result past a physical limit measured something other than the work (a cache, a no-op, or a bug).
4. **Did it error?** Count failures, retries, timeouts, and non-success responses, and verify that outputs are correct — not just present.
   - On split-phase or streaming protocols where bulk pipes return fixed-length zero-padded frames on fault and report status in a trailing query, assert both the trailing status code and non-trivial/reference payload equality.
   - Rejections and zero-padded error frames are fast, producing fake throughput. If the harness does not count errors or validate payloads, add that check.
5. **Does it reproduce?** Run each side at least 5 times, alternating (A, B, A, B, ...) so warmup, lazy initialization, caches, and drift favor neither. Report the median and range. A gap smaller than the run-to-run variation is no measurable difference.
6. **Does it matter?** Next to any microbenchmark, measure the end-to-end path a user waits on with realistic payload sizes and concurrency, and state the micro result as a share of the whole.
7. **Did it even happen?** Confirm the work actually ran inside the timed region: the request reached the server/device, the bytes were transferred and checked, and the result was consumed rather than optimized away or skipped on timeout.

## Report

- Lead with the verdict: **faster**, **slower**, **no measurable difference**, or **inconclusive**.
- Give the number with its unit, the run count, the median and range, and the limiter. For example: "p50 41 ms -> 33 ms, median of 7 runs per side (range 32-35 ms after), bound by single-core serialization."
- Call the verdict **inconclusive** when you claim a difference but cannot name the limiter, when a side ran untuned, or when you could not check questions 4 and 7. Name the gap explicitly.

## Boundary & Stop Conditions

- **Out of boundary**: Cannot infer speedup, bottleneck, or regression verdicts from code reading, synthetic no-op loops, or untuned debug builds.
- **Forbidden wrong defaults**: Never report throughput without checking trailing status codes and payload equality, omit run count/median/range on comparisons, or extrapolate past physical link/CPU ceilings.
- **Fail-closed stop**: Emit **`inconclusive`** (`[BLOCKED_MISSING_PREREQ]` / `[OUT_OF_BOUNDARY]`) whenever the limiter, tuning parity, error count, or real work execution could not be verified.
