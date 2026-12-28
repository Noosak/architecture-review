---
name: local-retrieval-engineering
description: "Domain-agnostic blueprint for building and calibrating small-to-medium local embedding, indexing, and retrieval scripts (10^2..10^4 chunks) across software/firmware, frontend/UI design (component trees, design tokens, specs), CAD/hardware/PCB (assemblies, BOMs, tolerances, schematics), and docs. Use when designing local RAG/recall tools, tuning hybrid scoring, or preventing long-context/diff dilution."
---

# Local Retrieval & Indexing Engineering Blueprint

Build deterministic, self-healing local retrieval tools (`~10^2..10^4` chunks) across software, frontend/UI, CAD/hardware, and docs without hardcoding project names, models, or brittle magic numbers.

## 1. Asymmetric Embedding Protocol
- Check whether the embedding model distinguishes **query** vs. **document** formatting (e.g., query-side `Instruct: ...\nQuery: ...` with unprefixed document chunks). Never assume symmetric bare-text similarity.
- Discover the active local model/endpoint dynamically at runtime and **fail soft** (exit cleanly with a notice) when an optional local embedding server is offline.

## 2. Corpus Hygiene & Versioned Caching
- **Strip modality noise before embedding**: drop fenced code blocks, volatile line numbers, generated coordinate/SVG/UUID dumps, and boilerplate wrappers; keep display coordinates (`path:line`, part ID, component node) outside the embedded string.
- **Self-invalidating atomic cache**: store `schema_version + model_id + dim + content_sha256` alongside packed float32 vectors (write temp -> atomic replace); guard against dimension/count mismatch and corrupt bytes so stale vectors rebuild automatically.
- **Declarative scope config**: keep inclusion/exclusion lists and domain rules in external config files, never hardcoded inside the indexer script.

## 3. External-Intent Dominance Over Long-Context Noise
- **Separate-channel fusion**: never concatenate a short user query into a multi-KB context blob (git diff, UI component tree, CSS/design-token dump, or CAD BOM/assembly tree). Embed query and context independently, L2-normalize both, and fuse with explicit intent dominating.
- **Balanced multi-source summarization**: never slice only the first `K` characters of a multi-file input. Emit a compact `Files:`/`Parts:` summary header, deprioritize tests/snapshots/generated dumps behind primary artifacts, and allocate balanced per-source character budgets.
- **Clean lexical source**: feed lexical scoring strictly from explicit external query tokens (or the `Files:`/`Parts:` summary header when no query is supplied), never from noisy long-body variable names or coordinates.
- **Local 9B batch runner**: Read `<= 200 KB` curated repo docs directly; on `100+` raw docs / `>= 500 KB` sparse logs/BOMs/trees, prefer embedding shortlist -> `read_file` first, and invoke on-demand 9B (`scripts/local_map_reduce.py` / `local_recall_loop.py`, `--window-chars <= 2500` on dense CJK tables) only when slices exceed context.

## 4. Scale-Invariant, Non-Penalizing Hybrid Scoring
- **Never discount semantic scores on long inputs**: avoid linear blends `a*sem + b*lex` (`a < 1`), which punish cross-modal queries (code diff vs. prose, BOM vs. design rule) whose lexical overlap approaches zero.
- **Adaptive rare-term additive boost**: compute corpus-scale-invariant `idf_ref = log((N + 1) / 2)`, filter ubiquitous tokens with an adaptive floor derived from `idf_ref`, and add a smooth concave bounded bonus: `sem + cap * (1 - exp(-rare_idf / scale))` (scaling `scale` with `idf_ref`).
- **Semantic floor**: require `sem >= min_score - margin` so unrelated documents cannot float solely on coincidental keyword hits.

## 5. Multi-Discipline Domain Gating & Top-K Diversity
- In multi-discipline workspaces (firmware/backend, frontend/UI, CAD/PCB, docs), prefer **declarative domain gates** (`project fingerprints U touched extensions U explicit intent tokens`) over permanent blacklists so switching tasks activates the right corpus automatically.
- Enforce a per-source cap (`max_per_source`) during Top-K selection so adjacent chunks from one file/spec cannot crowd out orthogonal cross-domain hits.

## 6. Dual-Set Ablation Calibration
- Never copy magic thresholds, fusion weights, or caps blindly across new corpora or models.
- Calibrate with two minimal eval sets before freezing config defaults: (a) **short precise intent queries** (`Hit@1`, `Hit@3`, `MRR`), and (b) **real long-context inputs + cross-domain negative probes** (verifying zero `[NO_HIT]` dropouts and zero cross-domain bleed).
- Write offline unit tests covering noise stripping, cache schema invalidation, dual-channel dominance, scale-invariant IDF scoring, domain gating, and per-source diversity.

## 7. Local 9B Mechanical Batch Engine for Bulk Engineering Corpora
- **Separate mechanics from semantics**: keep local scripts purely mechanical (OS RW lock, single-flight HTTP, atomic cache, windowing, `L<a>-L<b>` bounds, verbatim disk `source` backfill, exact JSONL dedup); supply task semantics via `--goal`, `--schema <item.json>`, and `--system` instead of hardcoded ontologies or matrix renderers.
- **No leading boolean gate & no linguistic policing**: run 9B non-think (`temp=0`) with `{"items": [...]}` (no `relevant` gate). Never write brittle quote/number/unit regex or `groupby` police — attaching verbatim disk `source` lines by validated line bounds guarantees zero fake evidence and zero false rejections.
- **Monotonic union & OS RW locking**: re-query every matched `(chunk, sub_query)` pair via Phase C (never mask sections via partial line overlap), guard GPU mounts with shared/exclusive OS locks (`LockFileEx`/`flock`, per-UID, `O_NOFOLLOW`), and `read_file` raw spans before cloud sign-off.
- **Engineering-file fit**: effective on bulk sparse specs, datasheets, errata, logs/dumps, BOMs, config tables, JSON, and UI tokens; skip 9B batch on `<= 200 KB` dense curated architecture docs (use direct `read_file`), and use `--window-chars <= 2500` on dense CJK tables. `.md`/`.markdown` split by fenced-aware headings.

## Boundary & Stop Conditions
- **Scope**: Small-to-medium local corpora (`~10^2..10^4` chunks, flat binary/SQLite vectors, zero heavy server dependencies).
- **Out of boundary**: Million-scale ANN/HNSW indices, distributed sharding, cross-encoder rerankers, or direct multimodal visual/3D-mesh geometric search — stop and adopt dedicated vector/multimodal infrastructure instead of scaling `O(N)` scans.
- **Never replace deterministic code/formal tools**: Do not use sliding-window LLM scans for call graphs, macro/type/dataflow analysis, dependency DAG checks, or concurrency/arithmetic proofs; use native AST/LSP (`fw_context`, `serena`) and formal solvers (Z3, TLA+).
- **Forbidden wrong defaults**: Concatenating short queries into multi-KB blobs, `< 1.0` linear semantic weights on long inputs, unversioned caches, or hardcoded project/domain names inside generic indexers.
