#!/usr/bin/env python3
"""Zero-dependency Git diff auto-triage tool for CG-01..CG-18 completion gates.

Scans working-tree, staged, untracked, or `--base <rev>` changes in a Git repo
and maps concrete diff signals (`file:line`) to triggered Completion Gate IDs,
binary pass criteria, and a ready-to-fill Gate Receipt table.

Usage:
    python diff_gate_triage.py --repo . [--base HEAD] [--json] [--fail-on-triggers]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _code_masker import (  # noqa: E402
    ASYNC_THREAD_ABORT_RE,
    C_HEAP_ALLOC_RE,
    C_SOURCE_EXTENSIONS,
    C_TAG_DEF_RE,
    assert_has_side_effect_call,
    classify_and_mask_lines,
    is_test_path,
)
from _triage_skill_router import (  # noqa: E402
    extract_triggered_checklist_actions,
    find_disabled_routed_plugins,
    find_paired_lifecycle_counterparts,
    format_human_report_body,
    resolve_knowledge_providers,
    route_domain_skills,
    write_triage_stamp,
)
from _triage_test_isolation import test_isolation_defects  # noqa: E402
from _triage_lang_checks import (  # noqa: E402
    CG07_REASON,
    CONDITIONAL_GUARD_RE,
    C_VOID_CALL_DISCARD_RE,
    are_sibling_backend_peers,
    collect_nodiscard_c_funcs,
    has_cg07_dirty_or_busy,
    is_bare_nodiscard_call,
    is_benign_conditional_guard,
    is_guard_applicable,
    is_thin_field_delegation,
    iter_callable_defs,
    py_silent_except_line,
    rust_discard_hit,
    scan_rust_scopes,
)
from _triage_script_checks import (  # noqa: E402
    ps1_script_defects,
    py_script_defects,
    script_compiler_loop_defects,
    summarize_gate_receipt_evidence,
    test_wildcard_teardown_defects,
)

CODE_EXTENSIONS = {
    ".rs", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx", ".py", ".go",
    ".ts", ".tsx", ".js", ".jsx", ".java", ".kt", ".swift", ".zig",
}
EXTRA_LINE_CAP_EXTENSIONS = {".ps1", ".sh", ".cmake", ".tla", ".smt2"}
MANIFEST_NAMES = {"Cargo.toml", "CMakeLists.txt", "pyproject.toml", "package.json"}
SCRIPT_NAME_RE = re.compile(r"(?:build|check|audit|verify|gate|sanitize|tlc|report|triage)", re.IGNORECASE)
CATCHALL_STEM_RE = re.compile(
    r"(?:^|[_-]|(?<=[a-z0-9])(?=[A-Z]))(?i:common|misc|utils?|helpers?)(?:$|[_-]|(?=[A-Z]))"
)
CATCHALL_DIR_RE = re.compile(r"^(?:common|misc|utils?|helpers?)$", re.IGNORECASE)
MULTI_OS_PATTERNS = {
    "windows": re.compile(r'(?:target_os\s*=\s*"win[d]ows"|\b_WIN[3]2\b|\bos\.name\s*==\s*"[n]t"|\b[c]fg!\(\s*win[d]ows\b)'),
    "linux": re.compile(r'(?:target_os\s*=\s*"lin[u]x"|\b__lin[u]x__\b|\bsys\.platform\.startswith\(\s*"lin[u]x")'),
    "macos": re.compile(r'(?:target_os\s*=\s*"mac[o]s"|\b__APP[L]E__\b|\bsys\.platform\s*==\s*"dar[w]in")'),
}
NON_FN_DEF_SYMBOL_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait|const|static|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b"
)
BOILERPLATE_SYMBOLS = {
    "default", "update", "render", "format", "helper", "config", "options",
    "status", "handle", "decode", "encode", "verify", "builder", "module",
    "client", "server", "from_str", "try_from", "display",
    "validate", "shutdown", "shutdown_inner", "cancel", "is_canceled", "close",
}
BARED_ERR_ASSERT_RE = re.compile(r"(\.[i]s_err\(\s*\)|assert[R]aises\s*\(\s*Exception\b)")
UNSAFE_PANIC_RE = re.compile(r"(\.un[w]rap\(\s*\)|\.expe[c]t\s*\(|\b(?:pan[i]c|to[d]o|unimplemen[t]ed)!\s*\()")
HIGH_ARITY_REASON = (
    "High-arity function or too_many_arguments suppression (>=8 params); "
    "shallow-split smell — encapsulate state in a cohesive struct or keep state machine in one module"
)
WALL_CLOCK_RE = re.compile(
    r"(?:\bSystem[T]ime::now\b|\bCLOCK_REAL[T]IME\b|\btime\.[t]ime\(\s*\)|\bDate\.[n]ow\(\s*\)|\bgettimeof[d]ay\s*\()"
)
FIXED_SLEEP_RE = re.compile(
    r"\b(?:thread::s[l]eep|tokio::time::s[l]eep|time\.s[l]eep|u[s]leep|nanos[l]eep|vTask[D]elay)\s*\("
)
THREAD_SPAWN_RE = re.compile(
    r"\b(?:thread::spawn|thread::Builder::new|pthread_create|CreateThread|threading\.Thread|"
    r"xTaskCreate(?:PinnedToCore|Static|StaticPinnedToCore)?|k_thread_create)\b"
)
DYNAMIC_ALLOC_RE = re.compile(
    r"(?:\bvec!\s*\[[^;\]]+;\s*(?![0-9_]+\s*\])[^;\]]+\]|\bVec::with_capacity\s*\(|\bbytearray\s*\(\s*(?![0-9_]+\s*\)))"
)
SOCKET_TYPE_RE = re.compile(r"\b(?:TcpStream|UnixStream|Socket)\b")
BUFFERED_IO_RE = re.compile(
    r"\b(?:BufReader|BufWriter|BufRead|AsyncRead|AsyncWrite|Framed|IoBuf|bufio\.NewReader|bufio\.NewWriter)\b"
)
UNBUFFERED_STREAM_IO_RE = re.compile(
    r"(?:\.read_exact\s*\(|\.write_all\s*\(|\.write_vectored\s*\(|"
    r"\brecv\s*\(|\bsend\s*\(|"
    r"&mut\s+(?:stream|reader|writer|sock|conn)\b)"
)
GENERIC_READ_BOUND_RE = re.compile(r":\s*Read\b")
GENERIC_BUFREAD_RE = re.compile(r"\bBufRead\b")
MULTI_READ_CALL_RE = re.compile(r"(?:\bread_exact[A-Za-z0-9_]*\s*\(|\breader\.read\s*\()")
ALLOW_MANY_ARGS_RE = re.compile(r"\btoo_many_arguments\b")
PYLINT_MANY_ARGS_RE = re.compile(r"pylint\s*:[^\n]*\btoo-many-(?:positional-)?arguments\b")
PUB_SUPER_FIELD_RE = re.compile(r"\bpub\s*\(\s*(?:super|in\s+[^)]+)\s*\)\s+[A-Za-z_][A-Za-z0-9_]*\s*:")
HEADER_EXTENSIONS = {".h", ".hpp"}
MICRO_EXEMPT_STEMS = {"mod", "lib", "main", "__init__", "index", "types", "error", "errors"}
UMBRELLA_DIR_NAMES = {"scripts", "bin"}
CONSOLIDATE_STEMS = {"mod", "lib", "__init__", "index"}
TIMEOUT_CALL_RE = re.compile(
    r"\b(?:set_read_timeout|set_write_timeout|recv_timeout|wait_timeout|WSAPoll|epoll_wait|poll)\s*\("
)
SHORT_MILLIS_RE = re.compile(r"\bfrom_millis\s*\(\s*([1-9]\d?|1\d\d|2[0-4]\d|250)\s*\)")
READ_TIMEOUT_API_RE = re.compile(r"\b(?:set_read_timeout|SO_RCVTIMEO)\b")
WRITE_TIMEOUT_API_RE = re.compile(r"\b(?:set_write_timeout|SO_SNDTIMEO)\b")
HARDCODED_WRITE_TIMEOUT_RE = re.compile(
    r"\b(?:set_write_timeout|SO_SNDTIMEO)\b[^\n;]*?(?:Duration::from_secs\s*\(\s*\d+\s*\)|DEFAULT_[A-Z0-9_]*TIMEOUT)"
)
HARDCODED_READ_TIMEOUT_RE = re.compile(
    r"\b(?:set_read_timeout|SO_RCVTIMEO)\b[^\n;]*?(?:Duration::from_secs\s*\(\s*\d+\s*\)|DEFAULT_[A-Z0-9_]*TIMEOUT)"
)
HUNK_HDR_RE = re.compile(r"^@@\s+-\d+(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@")

GATE_PASS_CRITERIA: dict[str, str] = {
    "CG-01": "1 capability <-> 1 deep module, 1 backend <-> 1 file; extract #[cfg(test)]/stateless codecs first, never shallow-split state machines; <6 pub(super)/pub(in ...) fields, 0 >=8-arg helpers, 0 <50L micro-fragments, strict LF",
    "CG-02": "Delete duplicate copies (1:1 Extract-and-Retire) or lock mirrors with compile-time assert",
    "CG-03": "Parse untrusted inputs once at ingress; isolate cfg/ABI boundaries; proportional auth",
    "CG-04": "Forward defaulted wrapper methods; exhaustive match; >= 1 prod caller per guard",
    "CG-05": "Tier 1 delete shims; Tier 2 version/capability fail-closed; Tier 3 atomic header+CRC",
    "CG-06": "Reverse k/N init rollback; no orphan threads; Stop -> Cancel -> Drain/Join -> Free",
    "CG-07": "Monotonic generation/epoch fence on reusable slots/handles; drop stale callbacks",
    "CG-08": "No drop on control channels; drop counters on lossy rings; atomic boundary counters",
    "CG-09": "Preserve typed error classes; no bare unwrap/panic/let _ = discard in prod",
    "CG-10": "0 per-frame alloc (pool/scratch); wrap sockets in BufReader/BufWriter (+ BufRead/slice parsers) with burst flush-before-idle; O(1)/bounded pool for 1-to-N",
    "CG-11": "Local monotonic clocks only for timeouts/leases/elapsed; no cross-clock subtraction",
    "CG-12": "Single RetryBudget owner per causal chain; enter != exit adaptive hysteresis",
    "CG-13": "inner < outer timeout; symmetric configurable write_timeout; 0-Hz event cancel (no <=250ms polling)",
    "CG-14": "CPU reference parity + NaN/Inf/subnormal isolation; bounded per-byte parser work",
    "CG-15": "Minimal dep graph excludes heavy/optional crates; minimal help matches behavior",
    "CG-16": "Split deliverables are distinct files (no hardlink/alias), stripped of debug symbols",
    "CG-17": "Run touched conditional/cross-target branches & build/audit scripts via standard runners (nextest/cargo test, CTest, pytest; 0 ad-hoc compiler-loop test scripts)",
    "CG-18": "Sans-I/O injectable time/IO; no sleep sync or bare is_err(); conservation + synced anchors",
}


def _run_git(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _has_head_commit(repo: Path) -> bool:
    return _run_git(repo, ["rev-parse", "--verify", "HEAD"]).returncode == 0


def _collect_tracked_files(repo: Path) -> list[str]:
    proc = _run_git(repo, ["ls-files", "-z"])
    if proc.returncode != 0:
        return []
    return [p.replace("\\", "/") for p in proc.stdout.split("\0") if p]


def _collect_untracked_files(repo: Path) -> list[str]:
    proc = _run_git(repo, ["ls-files", "-z", "--others", "--exclude-standard"])
    if proc.returncode != 0:
        return []
    return [p.replace("\\", "/") for p in proc.stdout.split("\0") if p]


def _collect_changed_paths_and_added_lines(
    repo: Path,
    base: str | None,
    all_files: bool = False,
) -> tuple[set[str], dict[str, list[tuple[int, str]]], str | None, set[str]]:
    changed_files: set[str] = set()
    added_by_file: dict[str, list[tuple[int, str]]] = defaultdict(list)

    has_head = _has_head_commit(repo)
    effective_base = None if all_files else (base or ("HEAD" if has_head else None))

    if effective_base:
        name_proc = _run_git(repo, ["diff", "-M", "--name-only", effective_base, "--"])
        if name_proc.returncode == 0:
            for line in name_proc.stdout.splitlines():
                rel = line.strip().replace("\\", "/")
                if rel:
                    changed_files.add(rel)

        diff_proc = _run_git(repo, ["diff", "-M", "--ignore-space-at-eol", "--unified=0", effective_base, "--"])
        if diff_proc.returncode == 0:
            cur_file: str | None = None
            next_lineno = 1
            for raw in diff_proc.stdout.splitlines():
                if raw.startswith("+++ "):
                    target = raw[4:].strip()
                    if target == "/dev/null":
                        cur_file = None
                    elif target.startswith("b/"):
                        cur_file = target[2:].replace("\\", "/")
                    else:
                        cur_file = target.replace("\\", "/")
                    continue
                m_hunk = HUNK_HDR_RE.match(raw)
                if m_hunk:
                    next_lineno = int(m_hunk.group(1))
                    continue
                if raw.startswith("+") and not raw.startswith("+++") and cur_file is not None:
                    added_by_file[cur_file].append((next_lineno, raw[1:]))
                    next_lineno += 1
    else:
        for rel in _collect_tracked_files(repo):
            changed_files.add(rel)
            fp = repo / rel
            if fp.is_file() and (fp.suffix.lower() in CODE_EXTENSIONS or fp.name in MANIFEST_NAMES):
                for idx, line in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    added_by_file[rel].append((idx, line))

    untracked_set = set(_collect_untracked_files(repo))
    for rel in untracked_set:
        changed_files.add(rel)
        fp = repo / rel
        if fp.is_file() and fp.stat().st_size <= 1_048_576:
            try:
                text = fp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for idx, line in enumerate(text.splitlines(), 1):
                added_by_file[rel].append((idx, line))

    return changed_files, added_by_file, effective_base, untracked_set


def _is_test_file_new_or_grown(
    repo: Path,
    rel: str,
    effective_base: str | None,
    untracked_set: set[str],
    cur_line_count: int,
) -> bool:
    if not effective_base or rel in untracked_set:
        return True
    proc = _run_git(repo, ["show", f"{effective_base}:{rel}"])
    if proc.returncode != 0:
        return True
    return cur_line_count > len(proc.stdout.splitlines())


def _window_matches(
    masked_lines: list[str],
    inline_test_lines: set[int],
    lineno: int,
    pattern: re.Pattern[str],
) -> bool:
    lo = max(1, lineno - 4)
    hi = min(len(masked_lines), lineno + 3)
    for ln in range(lo, hi + 1):
        if ln in inline_test_lines:
            continue
        if pattern.search(masked_lines[ln - 1]):
            return True
    return False


def analyze_repo(
    repo: Path,
    base: str | None = None,
    all_files: bool = False,
    query: str | None = None,
    write_stamp: bool = True,
) -> dict[str, Any]:
    """Inspect repo diff + untracked files (or full repo when `all_files=True`)."""
    repo = repo.resolve()
    changed_files, added_by_file, effective_base, untracked_set = _collect_changed_paths_and_added_lines(
        repo, base, all_files=all_files,
    )
    tracked_files = _collect_tracked_files(repo)

    gates: dict[str, list[dict[str, str]]] = defaultdict(list)

    def _add(gate_id: str, reason: str, evidence: str) -> None:
        item = {"reason": reason, "evidence": evidence}
        if item not in gates[gate_id]:
            gates[gate_id].append(item)

    candidate_symbols: list[tuple[str, str, int]] = []
    callables_by_file: dict[str, list[tuple[str, int, int]]] = {}
    added_nums_by_file: dict[str, set[int]] = {}
    file_cache: dict[str, tuple[list[str], set[int]]] = {}
    all_code_files = sorted(
        {
            rel_item
            for rel_item in [*tracked_files, *changed_files]
            if Path(rel_item).suffix.lower() in CODE_EXTENSIONS
            and not is_test_path(rel_item)
            and (repo / rel_item).is_file()
        }
    )
    dir_siblings: dict[str, list[str]] = defaultdict(list)
    for rel_item in all_code_files:
        dir_siblings[Path(rel_item).parent.as_posix()].append(rel_item)

    def _get_masked(rel_path: str) -> tuple[list[str], set[int]]:
        if rel_path not in file_cache:
            try:
                raw_lines = (repo / rel_path).read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                file_cache[rel_path] = ([], set())
            else:
                file_cache[rel_path] = classify_and_mask_lines(rel_path, raw_lines)
        return file_cache[rel_path]

    nodiscard_funcs: set[str] = set()
    if any(Path(r).suffix.lower() in C_SOURCE_EXTENSIONS and not is_test_path(r) for r in changed_files):
        c_file_map = {
            r: _get_masked(r) for r in all_code_files if Path(r).suffix.lower() in C_SOURCE_EXTENSIONS
        }
        nodiscard_funcs = collect_nodiscard_c_funcs(c_file_map)

    for rel in sorted(changed_files):
        p = repo / rel
        if not p.is_file():
            continue
        name = p.name
        stem = p.stem
        suffix = p.suffix.lower()
        is_code = suffix in CODE_EXTENSIONS
        is_extra_cap = suffix in EXTRA_LINE_CAP_EXTENSIONS
        is_test = is_test_path(rel)

        try:
            raw_bytes = p.read_bytes()
        except OSError:
            raw_bytes = b""
        if b"\x00" not in raw_bytes[:8192] and b"\r" in raw_bytes:
            _add("CG-01", "CR/CRLF line endings detected; normalize to strict LF", rel)

        raw_text = ""
        lines: list[str] = []
        masked_lines: list[str] = []
        inline_test_lines: set[int] = set()
        prod_masked_text = ""
        has_unbuffered_socket = False
        read_call_lines: list[int] = []
        rust_extern_lns: set[int] = set()
        rust_trait_lns: set[int] = set()
        rust_heavy_structs: list[list[int]] = []
        added_line_nums = {ln for ln, _ in added_by_file.get(rel, [])}

        if is_code or is_extra_cap:
            raw_text = raw_bytes.decode("utf-8", errors="replace")
            lines = raw_text.splitlines()
            if not is_test and len(lines) > 800 and is_extra_cap:
                _add(
                    "CG-01",
                    "Advisory >800-line cohesion review: extract independent stateless codecs/backends only if narrow (<=4 args, 0 leaked fields); keep intact if single cohesive state machine — NEVER shallow-split",
                    f"{rel} (prod={len(lines)}, inline_test=0, total={len(lines)})",
                )
            elif is_test and not all_files and len(lines) > 800:
                if _is_test_file_new_or_grown(repo, rel, effective_base, untracked_set, len(lines)):
                    _add(
                        "CG-01",
                        "Touched test file exceeds 800 lines (newly created or grown); split into cohesive per-scenario test modules",
                        f"{rel} (test, total={len(lines)})",
                    )

        if is_code:
            masked_lines, inline_test_lines = classify_and_mask_lines(rel, lines)
            file_cache[rel] = (masked_lines, inline_test_lines)
            prod_masked_lines = [
                ml for idx, ml in enumerate(masked_lines, 1) if idx not in inline_test_lines
            ]
            prod_masked_text = "\n".join(prod_masked_lines)

            if not is_test and len(lines) > 800:
                prod_count = len(lines) - len(inline_test_lines)
                if prod_count > 800:
                    _add(
                        "CG-01",
                        "Advisory >800-line cohesion review: extract independent stateless codecs/backends only if narrow (<=4 args, 0 leaked fields); keep intact if single cohesive state machine — NEVER shallow-split",
                        f"{rel} (prod={prod_count}, inline_test={len(inline_test_lines)}, total={len(lines)})",
                    )
                else:
                    _add(
                        "CG-01",
                        "Inline tests push file past 800 lines while production code fits (<=800); move #[cfg(test)] to a dedicated test file — do NOT split the cohesive production module",
                        f"{rel} (prod={prod_count}, inline_test={len(inline_test_lines)}, total={len(lines)})",
                    )
            if CATCHALL_STEM_RE.search(stem) or any(
                CATCHALL_DIR_RE.match(part) for part in Path(rel).parts[:-1]
            ):
                _add("CG-01", "Catch-all filename or directory; verify narrow single contract", rel)
            if not is_test:
                if suffix == ".rs":
                    rust_extern_lns, rust_trait_lns, rust_heavy_structs = scan_rust_scopes(masked_lines, inline_test_lines)
                for fn_name, start_ln, close_ln, param_cnt in iter_callable_defs(
                    masked_lines, inline_test_lines, suffix, rust_extern_lns,
                ):
                    if param_cnt >= 8 and any(start_ln <= ln <= close_ln for ln in added_line_nums):
                        _add("CG-01", HIGH_ARITY_REASON, f"{rel}:{start_ln}")
                    if (
                        start_ln in added_line_nums
                        and start_ln not in rust_trait_lns
                        and len(fn_name) >= 6
                        and not fn_name.startswith("test_")
                        and not fn_name.lower().startswith("with_")
                        and fn_name.lower() not in BOILERPLATE_SYMBOLS
                        and not is_thin_field_delegation(masked_lines, inline_test_lines, suffix, fn_name, close_ln)
                    ):
                        candidate_symbols.append((fn_name, rel, start_ln))
                os_hits = [os_name for os_name, pat in MULTI_OS_PATTERNS.items() if pat.search(raw_text)]
                if len(os_hits) >= 2:
                    _add(
                        "CG-01",
                        f"Multiple OS backends ({', '.join(os_hits)}) in one file; verify 1 backend <-> 1 unit",
                        rel,
                    )
                parent_dir = Path(rel).parent.as_posix()
                parent_name = Path(parent_dir).name.lower()
                if parent_dir not in {".", ""} and parent_name not in UMBRELLA_DIR_NAMES:
                    siblings = dir_siblings.get(parent_dir, [])
                    if len(siblings) >= 8 and stem in CONSOLIDATE_STEMS:
                        _add(
                            "CG-01",
                            f"Excessive intra-directory fragmentation ({len(siblings)} sibling files in {parent_dir}); consolidate shallow fragments into cohesive deep modules",
                            rel,
                        )
                    if (
                        suffix not in HEADER_EXTENSIONS
                        and len(siblings) >= 4
                        and stem not in MICRO_EXEMPT_STEMS
                        and 0 < len(lines) < 50
                    ):
                        _add(
                            "CG-01",
                            f"Micro-fragment implementation file ({len(lines)} lines in {len(siblings)}-file dir {parent_dir}); fold into owning module unless strict DAG leaf isolation requires it",
                            rel,
                        )
                has_unbuffered_socket = bool(SOCKET_TYPE_RE.search(prod_masked_text)) and not bool(
                    BUFFERED_IO_RE.search(prod_masked_text)
                )

                # Read/write timeout symmetry check across production code.
                first_read_ln = next(
                    (idx for idx, ml in enumerate(masked_lines, 1) if idx not in inline_test_lines and READ_TIMEOUT_API_RE.search(ml)),
                    None,
                )
                if first_read_ln is not None:
                    first_write_ln = next(
                        (idx for idx, ml in enumerate(masked_lines, 1) if idx not in inline_test_lines and WRITE_TIMEOUT_API_RE.search(ml)),
                        None,
                    )
                    if first_write_ln is None:
                        _add(
                            "CG-13",
                            "Asymmetric or hardcoded write_timeout vs read_timeout; expose symmetric configurable write_timeout alongside read_timeout",
                            f"{rel}:{first_read_ln}",
                        )
                    else:
                        hardcoded_w = next(
                            (idx for idx, ml in enumerate(masked_lines, 1) if idx not in inline_test_lines and HARDCODED_WRITE_TIMEOUT_RE.search(ml)),
                            None,
                        )
                        hardcoded_r = any(
                            idx not in inline_test_lines and HARDCODED_READ_TIMEOUT_RE.search(ml)
                            for idx, ml in enumerate(masked_lines, 1)
                        )
                        if hardcoded_w is not None and not hardcoded_r:
                            _add(
                                "CG-13",
                                "Asymmetric or hardcoded write_timeout vs read_timeout; expose symmetric configurable write_timeout alongside read_timeout",
                                f"{rel}:{hardcoded_w}",
                            )

        if name in MANIFEST_NAMES or name.startswith("Kconfig"):
            _add("CG-15", "Build/package manifest edited; verify minimal dependency graph exclusion & minimal help", rel)
            _add("CG-16", "Build manifest edited; verify split deliverables are distinct (no hardlink/alias)", rel)

        is_ci_workflow = ".github/workflows/" in rel or ".gitea/workflows/" in rel
        is_build_script = (
            suffix in {".ps1", ".sh"}
            or name in {"Makefile", "Dockerfile", "Jenkinsfile"}
            or (suffix == ".py" and bool(SCRIPT_NAME_RE.search(stem)) and not is_test)
            or is_ci_workflow
        )
        if is_build_script:
            _add("CG-17", "Build/audit/CI script modified; execute end-to-end (never syntax-check only)", rel)
        if suffix == ".ps1" and lines:
            for ps_ln, ps_reason in ps1_script_defects(lines):
                _add("CG-17", ps_reason, f"{rel}:{ps_ln}")
        if suffix in {".ps1", ".sh"} and lines:
            for cc_ln, cc_reason in script_compiler_loop_defects(rel, lines):
                _add("CG-17", cc_reason, f"{rel}:{cc_ln}")
        if suffix == ".py" and lines:
            for py_gid, py_ln, py_reason in py_script_defects(rel, lines, masked_lines):
                if not effective_base or py_ln in added_line_nums:
                    _add(py_gid, py_reason, f"{rel}:{py_ln}")
        if suffix in {".py", ".ps1", ".sh"} and lines:
            for wt_ln, wt_reason in test_wildcard_teardown_defects(rel, lines):
                if not effective_base or wt_ln in added_line_nums:
                    _add("CG-18", wt_reason, f"{rel}:{wt_ln}")
        if lines:
            for iso_gid, iso_ln, iso_reason in test_isolation_defects(rel, lines, masked_lines):
                if not effective_base or iso_ln in added_line_nums:
                    _add(iso_gid, iso_reason, f"{rel}:{iso_ln}")

        if (
            "/formal/" in f"/{rel}"
            or suffix in {".tla", ".smt2"}
            or name in MANIFEST_NAMES
        ):
            if (repo / "ARCHITECTURE.md").is_file() or (repo / "README.md").is_file():
                _add("CG-18", "Formal spec or workspace layout edited; sync doc counts and source anchors", rel)

        for lineno, line_text in added_by_file.get(rel, []):
            in_inline_test = is_code and (lineno in inline_test_lines)
            masked_line = (
                masked_lines[lineno - 1]
                if is_code and 1 <= lineno <= len(masked_lines)
                else line_text
            )
            stripped = masked_line.strip()

            if is_code and not in_inline_test:
                for m_cond in CONDITIONAL_GUARD_RE.finditer(masked_line):
                    guard_text = m_cond.group(1)
                    if not is_guard_applicable(suffix, guard_text):
                        continue
                    if is_benign_conditional_guard(masked_lines, lineno, suffix, guard_text):
                        continue
                    _add("CG-03", "Conditional compilation / feature guard added or modified; check ABI/interface isolation", f"{rel}:{lineno}")
                    _add("CG-17", f"Run conditionally-guarded build/feature branch (`{guard_text.strip()}`)", f"{rel}:{lineno}")

            if is_code and not is_test and not in_inline_test:
                sym = None
                if suffix in C_SOURCE_EXTENSIONS:
                    m_tag = C_TAG_DEF_RE.match(masked_line)
                    sym = m_tag.group(1) if m_tag else None
                elif lineno not in rust_extern_lns and lineno not in rust_trait_lns:
                    m_def = NON_FN_DEF_SYMBOL_RE.match(masked_line)
                    sym = m_def.group(1) if m_def else None
                if sym and len(sym) >= 6 and not sym.startswith("test_") and sym.lower() not in BOILERPLATE_SYMBOLS:
                    candidate_symbols.append((sym, rel, lineno))

                if UNSAFE_PANIC_RE.search(masked_line):
                    _add("CG-09", "New unwrap()/expect()/panic!/todo!/unimplemented! call in non-test code; verify error taxonomy & bounds", f"{rel}:{lineno}")

                discard_ev: str | None = None
                if suffix in C_SOURCE_EXTENSIONS and C_VOID_CALL_DISCARD_RE.search(masked_line):
                    discard_ev = f"{rel}:{lineno}"
                elif suffix == ".rs" and rust_discard_hit(masked_lines, lineno):
                    discard_ev = f"{rel}:{lineno}"
                elif suffix == ".py" and (ex_ln := py_silent_except_line(masked_lines, lineno)) is not None:
                    discard_ev = f"{rel}:{ex_ln}"
                if discard_ev:
                    _add("CG-09", "Silent result/exception discard added; preserve error taxonomy or increment explicit drop counter", discard_ev)

                if suffix in C_SOURCE_EXTENSIONS:
                    nd_fn = is_bare_nodiscard_call(masked_lines, inline_test_lines, lineno, nodiscard_funcs)
                    if nd_fn:
                        _add("CG-09", f"Silent result/exception discard added; bare uncasted call to nodiscard `{nd_fn}`", f"{rel}:{lineno}")

                if has_cg07_dirty_or_busy(masked_line):
                    _add("CG-07", CG07_REASON, f"{rel}:{lineno}")

                if ASYNC_THREAD_ABORT_RE.search(masked_line):
                    _add("CG-06", "Unsafe external async thread/task abort; use cooperative stop + self-exit + join", f"{rel}:{lineno}")

                if WALL_CLOCK_RE.search(masked_line):
                    _add("CG-11", "Wall-clock API added; confirm timeouts/leases/elapsed durations use a monotonic clock", f"{rel}:{lineno}")

                if THREAD_SPAWN_RE.search(masked_line):
                    _add("CG-10", "Thread spawn in production path; verify O(1) reactor or bounded M-worker pool under 1-to-N scaling (ban 1-thread-per-entity)", f"{rel}:{lineno}")

                if DYNAMIC_ALLOC_RE.search(masked_line) or (
                    suffix in C_SOURCE_EXTENSIONS and C_HEAP_ALLOC_RE.search(masked_line)
                ):
                    _add("CG-10", "Dynamic buffer allocation in production path; verify bounded pool/scratch reuse on steady-state hot path (0 per-frame heap alloc)", f"{rel}:{lineno}")

                if has_unbuffered_socket and UNBUFFERED_STREAM_IO_RE.search(masked_line):
                    _add("CG-10", "Unbuffered stream read/write on socket path; buffer multi-part frame reads and batch burst completions with one flush before idle", f"{rel}:{lineno}")

                if MULTI_READ_CALL_RE.search(masked_line):
                    read_call_lines.append(lineno)

                if ALLOW_MANY_ARGS_RE.search(masked_line) or PYLINT_MANY_ARGS_RE.search(line_text):
                    _add("CG-01", HIGH_ARITY_REASON, f"{rel}:{lineno}")

                if (
                    SHORT_MILLIS_RE.search(masked_line)
                    and _window_matches(masked_lines, inline_test_lines, lineno, TIMEOUT_CALL_RE)
                ) or (
                    TIMEOUT_CALL_RE.search(masked_line)
                    and _window_matches(masked_lines, inline_test_lines, lineno, SHORT_MILLIS_RE)
                ):
                    _add("CG-13", "Short-timeout wakeup (<=250ms) in production path; ban periodic timeout-polling for stop/cancel flags (use 0-Hz event cancel) & prove inner < outer ceiling", f"{rel}:{lineno}")

            if is_code:
                if BARED_ERR_ASSERT_RE.search(masked_line):
                    _add("CG-18", "Bare is_err()/Exception assert added; assert exact error variant/code", f"{rel}:{lineno}")

                if FIXED_SLEEP_RE.search(masked_line):
                    _add("CG-18", "Fixed sleep call added; avoid sleep-based concurrency sync in favor of deterministic events/virtual clocks", f"{rel}:{lineno}")

                if suffix in C_SOURCE_EXTENSIONS and assert_has_side_effect_call(masked_line):
                    _add("CG-18", "Side-effecting call inside C assert() (fragile under NDEBUG/macros); evaluate into local variable first", f"{rel}:{lineno}")

        if (
            is_code
            and not is_test
            and len(read_call_lines) >= 2
            and GENERIC_READ_BOUND_RE.search(prod_masked_text)
            and not GENERIC_BUFREAD_RE.search(prod_masked_text)
        ):
            _add(
                "CG-10",
                "Multi-step generic Read parser without BufRead bound; require BufReader/BufRead at transport ingress or parse from buffered slices to avoid multi-syscall framing",
                f"{rel}:{read_call_lines[0]}",
            )
        if suffix == ".rs" and not is_test:
            for s_fields in rust_heavy_structs:
                if any(ln in added_line_nums for ln in s_fields):
                    _add("CG-01", f"Heavy pub(super)/pub(in ...) field exposure ({len(s_fields)} fields); keep struct fields private inside one cohesive module or expose narrow methods", f"{rel}:{s_fields[0]}")

    if candidate_symbols:
        candidate_names = {sym for sym, _rel, _line in candidate_symbols}
        sym_locs: dict[str, list[str]] = defaultdict(list)
        for rel in all_code_files:
            m_lines, t_lines = _get_masked(rel)
            rel_suf = Path(rel).suffix.lower()
            ext_lns, tr_lns, _ = scan_rust_scopes(m_lines, t_lines) if rel_suf == ".rs" else (set(), set(), [])
            for fn_name, start_ln, close_ln, _cnt in iter_callable_defs(m_lines, t_lines, rel_suf, ext_lns):
                if (
                    fn_name in candidate_names
                    and start_ln not in tr_lns
                    and not is_thin_field_delegation(m_lines, t_lines, rel_suf, fn_name, close_ln)
                ):
                    sym_locs[fn_name].append(f"{rel}:{start_ln}")
            for idx, text_line in enumerate(m_lines, 1):
                if idx in t_lines or idx in ext_lns or idx in tr_lns:
                    continue
                if rel_suf in C_SOURCE_EXTENSIONS:
                    m_tag = C_TAG_DEF_RE.match(text_line)
                    if m_tag and m_tag.group(1) in candidate_names:
                        sym_locs[m_tag.group(1)].append(f"{rel}:{idx}")
                else:
                    m_def = NON_FN_DEF_SYMBOL_RE.match(text_line)
                    if m_def and m_def.group(1) in candidate_names:
                        sym_locs[m_def.group(1)].append(f"{rel}:{idx}")

        seen_cg02_pairs: set[tuple[str, str, str]] = set()
        for sym, def_rel, def_line in candidate_symbols:
            def_loc = f"{def_rel}:{def_line}"
            for other_loc in sym_locs[sym]:
                other_rel = other_loc.rsplit(":", 1)[0]
                if other_rel == def_rel or are_sibling_backend_peers(def_rel, other_rel):
                    continue
                pair_key = (sym, min(def_loc, other_loc), max(def_loc, other_loc))
                if pair_key in seen_cg02_pairs:
                    continue
                seen_cg02_pairs.add(pair_key)
                _add(
                    "CG-02",
                    f"Symbol `{sym}` also defined elsewhere (Extract-and-Retire or compile-time assert required)",
                    f"{pair_key[1]} vs {pair_key[2]}",
                )
                break

    ordered_gates = {gid: gates[gid] for gid in sorted(gates)}
    for rel in sorted(changed_files):
        if Path(rel).suffix.lower() in CODE_EXTENSIONS and not is_test_path(rel):
            m_lines, t_lines = _get_masked(rel)
            callables_by_file[rel] = [
                (fn, st, cl) for fn, st, cl, _cnt in iter_callable_defs(m_lines, t_lines, Path(rel).suffix.lower())
            ]
            added_nums_by_file[rel] = {ln for ln, _txt in added_by_file.get(rel, [])}
    masked_added: dict[str, list[tuple[int, str]]] = {}
    for rel in sorted(changed_files):
        if Path(rel).suffix.lower() in (CODE_EXTENSIONS | {".ps1", ".sh"}):
            m_lines, _ = _get_masked(rel)
            if m_lines:
                masked_added[rel] = [
                    (ln, m_lines[ln - 1])
                    for ln, _raw in added_by_file.get(rel, [])
                    if 1 <= ln <= len(m_lines)
                ]
    routed_skills = route_domain_skills(
        sorted(changed_files),
        added_by_file,
        ordered_gates,
        query=query,
        masked_added_by_file=masked_added,
    )
    disabled_routed = find_disabled_routed_plugins(routed_skills)
    paired_hints = find_paired_lifecycle_counterparts(callables_by_file, added_nums_by_file)
    kb_sources = resolve_knowledge_providers(repo, sorted(changed_files), added_by_file, query=query)
    checklist_slices = extract_triggered_checklist_actions(ordered_gates)
    if write_stamp and base is None and not all_files and query is None:
        write_triage_stamp(repo, routed_skills)
    return {
        "repo": repo.as_posix(),
        "changed_files": sorted(changed_files),
        "routed_skills": routed_skills,
        "disabled_routed_plugins": disabled_routed,
        "paired_lifecycle_hints": paired_hints,
        "knowledge_sources": kb_sources,
        "triggered_gates": ordered_gates,
        "triggered_checklist_actions": checklist_slices,
    }


def format_human_report(report: dict[str, Any]) -> str:
    return format_human_report_body(report, GATE_PASS_CRITERIA, summarize_gate_receipt_evidence)


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-triage Git diff against CG-01..CG-18 gates.")
    parser.add_argument("--repo", default=".", help="Path to Git repository root (default: .)")
    parser.add_argument("--base", default=None, help="Compare against base Git revision (default: HEAD + untracked)")
    parser.add_argument(
        "--all-files",
        action="store_true",
        help="Scan all tracked + unignored files for full-repo audits on clean trees",
    )
    parser.add_argument(
        "--query",
        default=None,
        help="Pre-code topic query to resolve required skills and mounted knowledge sources without a diff",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON summary instead of human table")
    parser.add_argument(
        "--fail-on-triggers",
        action="store_true",
        help="Return exit code 2 when any CG-* gate is triggered",
    )
    args = parser.parse_args()

    repo = Path(args.repo)
    if not repo.is_dir():
        print(f"ERROR: repo directory not found: {repo}", file=sys.stderr)
        return 1

    report = analyze_repo(repo, base=args.base, all_files=args.all_files, query=args.query)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_human_report(report))

    if args.fail_on_triggers and report["triggered_gates"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
