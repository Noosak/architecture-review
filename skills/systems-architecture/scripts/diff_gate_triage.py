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

from _code_masker import classify_and_mask_lines, is_test_path  # noqa: E402

CODE_EXTENSIONS = {
    ".rs", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".py", ".go",
    ".ts", ".tsx", ".js", ".jsx", ".java", ".kt", ".swift", ".zig",
}
MANIFEST_NAMES = {"Cargo.toml", "CMakeLists.txt", "pyproject.toml", "package.json"}
SCRIPT_NAME_RE = re.compile(r"(?:build|check|audit|verify|gate|sanitize|tlc|report|triage)", re.IGNORECASE)
CATCHALL_STEM_RE = re.compile(r"(?:^|[_-])(common|misc|utils?|helpers?)(?:$|[_-])", re.IGNORECASE)
MULTI_OS_PATTERNS = {
    "windows": re.compile(r'(?:target_os\s*=\s*"win[d]ows"|\b_WIN[3]2\b|\bos\.name\s*==\s*"[n]t"|\b[c]fg!\(\s*win[d]ows\b)'),
    "linux": re.compile(r'(?:target_os\s*=\s*"lin[u]x"|\b__lin[u]x__\b|\bsys\.platform\.startswith\(\s*"lin[u]x")'),
    "macos": re.compile(r'(?:target_os\s*=\s*"mac[o]s"|\b__APP[L]E__\b|\bsys\.platform\s*==\s*"dar[w]in")'),
}
CONDITIONAL_GUARD_RE = re.compile(
    r"(#\[(?:[c]fg|cfg_attr)\([^)]+\)|^\s*#\s*(?:if[d]ef|if[n]def)\s+\S+|^\s*#\s*if\s+[^\n]*\bdef[i]ned\s*\()"
)
PURE_TEST_CFG_RE = re.compile(r"^#\[[c]fg\(\s*test\s*\)\]$")
DEF_SYMBOL_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?"
    r"(?:fn|struct|enum|trait|const|static|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b"
)
BOILERPLATE_SYMBOLS = {
    "default", "update", "render", "format", "helper", "config", "options",
    "status", "handle", "decode", "encode", "verify", "builder", "module",
    "client", "server", "from_str", "try_from", "display",
}
BARED_ERR_ASSERT_RE = re.compile(r"(\.[i]s_err\(\s*\)|assert[R]aises\s*\(\s*Exception\b)")
UNSAFE_PANIC_RE = re.compile(r"(\.un[w]rap\(\s*\)|\bpan[i]c!\s*\()")
SILENT_SWALLOW_RE = re.compile(
    r"(?:^\s*l[e]t\s+[_]\s*=\s*[^;]+;|^\s*[e]xcept(?:\s+Exception)?\s*:\s*pas[s]\b)"
)
WALL_CLOCK_RE = re.compile(
    r"(?:\bSystem[T]ime::now\b|\bCLOCK_REAL[T]IME\b|\btime\.[t]ime\(\s*\)|\bDate\.[n]ow\(\s*\)|\bgettimeof[d]ay\s*\()"
)
FIXED_SLEEP_RE = re.compile(
    r"\b(?:thread::s[l]eep|tokio::time::s[l]eep|time\.s[l]eep|u[s]leep|nanos[l]eep|vTask[D]elay)\s*\("
)
THREAD_SPAWN_RE = re.compile(
    r"\b(?:thread::spawn|thread::Builder::new|pthread_create|CreateThread|threading\.Thread)\b"
)
DYNAMIC_ALLOC_RE = re.compile(
    r"(?:\bvec!\s*\[[^;\]]+;\s*(?![0-9_]+\s*\])[^;\]]+\]|\bVec::with_capacity\s*\(|\bbytearray\s*\(\s*(?![0-9_]+\s*\)))"
)
SOCKET_TYPE_RE = re.compile(r"\b(?:TcpStream|UnixStream|Socket)\b")
BUFFERED_IO_RE = re.compile(
    r"\b(?:BufReader|BufWriter|BufRead|AsyncRead|AsyncWrite|Framed|IoBuf|bufio\.NewReader|bufio\.NewWriter)\b"
)
UNBUFFERED_STREAM_IO_RE = re.compile(
    r"(?:\.read\s*\(|\.read_exact\s*\(|\.write\s*\(|\.write_all\s*\(|\.write_vectored\s*\(|"
    r"\brecv\s*\(|\bsend\s*\(|\.set_nodelay\s*\(\s*true\s*\)|"
    r"&mut\s+(?:stream|reader|writer|sock|conn)\b)"
)
GENERIC_READ_BOUND_RE = re.compile(r":\s*Read\b")
GENERIC_BUFREAD_RE = re.compile(r"\bBufRead\b")
MULTI_READ_CALL_RE = re.compile(r"(?:\bread_exact[A-Za-z0-9_]*\s*\(|\breader\.read\s*\()")
ALLOW_MANY_ARGS_RE = re.compile(r"\btoo_many_arguments\b")
PYLINT_MANY_ARGS_RE = re.compile(r"pylint\s*:[^\n]*\btoo-many-(?:positional-)?arguments\b")
FN_DEF_START_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:fn|def)\s+[A-Za-z_][A-Za-z0-9_]*"
)
PUB_SUPER_FIELD_RE = re.compile(r"\bpub\s*\(\s*super\s*\)\s+[A-Za-z_][A-Za-z0-9_]*\s*:")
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
    "CG-01": "prod <= 800L & total <= 800L (extract #[cfg(test)] first; never chop <=800L cohesive state machines); no >=8-arg/pub(super)/<50L shallow splits; 1 backend <-> 1 file",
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
    "CG-17": "Run touched conditional/cross-target branches & build/audit scripts end-to-end",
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
) -> tuple[set[str], dict[str, list[tuple[int, str]]]]:
    changed_files: set[str] = set()
    added_by_file: dict[str, list[tuple[int, str]]] = defaultdict(list)

    has_head = _has_head_commit(repo)
    effective_base = base or ("HEAD" if has_head else None)

    if effective_base:
        name_proc = _run_git(repo, ["diff", "--name-only", effective_base, "--"])
        if name_proc.returncode == 0:
            for line in name_proc.stdout.splitlines():
                rel = line.strip().replace("\\", "/")
                if rel:
                    changed_files.add(rel)

        diff_proc = _run_git(repo, ["diff", "--unified=0", effective_base, "--"])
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

    for rel in _collect_untracked_files(repo):
        changed_files.add(rel)
        fp = repo / rel
        if fp.is_file() and fp.stat().st_size <= 1_048_576:
            try:
                text = fp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for idx, line in enumerate(text.splitlines(), 1):
                added_by_file[rel].append((idx, line))

    return changed_files, added_by_file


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


def _count_fn_params(masked_lines: list[str], inline_test_lines: set[int], start_lineno: int) -> int:
    """Count non-receiver top-level parameters in a `fn`/`def` signature starting at `start_lineno`."""
    chunks: list[str] = []
    max_ln = min(len(masked_lines), start_lineno + 30)
    prefix_end: int | None = None
    for ln in range(start_lineno, max_ln + 1):
        if ln in inline_test_lines:
            break
        chunks.append(masked_lines[ln - 1])
        sig_so_far = " ".join(chunks)
        if prefix_end is None:
            m0 = FN_DEF_START_RE.match(sig_so_far)
            if not m0:
                return 0
            prefix_end = m0.end()
        tail = sig_so_far[prefix_end:]
        # Skip optional `<...>` generics and check whether parameter `(` has closed.
        pos = 0
        while pos < len(tail) and tail[pos].isspace():
            pos += 1
        if pos < len(tail) and tail[pos] == "<":
            angle = 0
            closed_gen = False
            while pos < len(tail):
                if tail[pos] == "<":
                    angle += 1
                elif tail[pos] == ">":
                    angle -= 1
                    if angle == 0:
                        pos += 1
                        closed_gen = True
                        break
                pos += 1
            if not closed_gen:
                continue
        while pos < len(tail) and tail[pos].isspace():
            pos += 1
        if pos >= len(tail):
            continue
        if tail[pos] != "(":
            return 0
        depth = 0
        closed_params = False
        for ch in tail[pos:]:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    closed_params = True
                    break
        if closed_params:
            break
    sig = " ".join(chunks)
    m = FN_DEF_START_RE.match(sig)
    if not m:
        return 0
    pos = m.end()
    # Skip optional generic parameter list `<...>` before `(`.
    while pos < len(sig) and sig[pos].isspace():
        pos += 1
    if pos < len(sig) and sig[pos] == "<":
        angle = 0
        while pos < len(sig):
            if sig[pos] == "<":
                angle += 1
            elif sig[pos] == ">":
                angle -= 1
                if angle == 0:
                    pos += 1
                    break
            pos += 1
    while pos < len(sig) and sig[pos].isspace():
        pos += 1
    if pos >= len(sig) or sig[pos] != "(":
        return 0
    paren = 0
    bracket = 0
    brace = 0
    angle = 0
    start_params = pos + 1
    end_params = -1
    for i in range(pos, len(sig)):
        ch = sig[i]
        if ch == "(":
            paren += 1
        elif ch == ")":
            paren -= 1
            if paren == 0:
                end_params = i
                break
    if end_params < 0:
        return 0
    raw_params = sig[start_params:end_params]
    parts: list[str] = []
    cur: list[str] = []
    paren = bracket = brace = angle = 0
    for ch in raw_params:
        if ch == "(":
            paren += 1
        elif ch == ")":
            paren = max(0, paren - 1)
        elif ch == "[":
            bracket += 1
        elif ch == "]":
            bracket = max(0, bracket - 1)
        elif ch == "{":
            brace += 1
        elif ch == "}":
            brace = max(0, brace - 1)
        elif ch == "<":
            angle += 1
        elif ch == ">":
            angle = max(0, angle - 1)
        elif ch == "," and paren == 0 and bracket == 0 and brace == 0 and angle == 0:
            parts.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    count = 0
    for part in parts:
        tok = re.sub(r"\s+", " ", part).strip()
        if not tok:
            continue
        if tok in {"self", "&self", "&mut self", "mut self", "cls"} or tok.startswith("self:"):
            continue
        count += 1
    return count


def analyze_repo(repo: Path, base: str | None = None) -> dict[str, Any]:
    """Inspect repo diff + untracked files and emit structured CG-* trigger findings."""
    repo = repo.resolve()
    changed_files, added_by_file = _collect_changed_paths_and_added_lines(repo, base)
    tracked_files = _collect_tracked_files(repo)

    gates: dict[str, list[dict[str, str]]] = defaultdict(list)

    def _add(gate_id: str, reason: str, evidence: str) -> None:
        item = {"reason": reason, "evidence": evidence}
        if item not in gates[gate_id]:
            gates[gate_id].append(item)

    candidate_symbols: list[tuple[str, str, int]] = []
    file_cache: dict[str, tuple[list[str], set[int]]] = {}
    dir_siblings: dict[str, list[str]] = defaultdict(list)
    for rel_item in sorted({*tracked_files, *changed_files}):
        if (
            Path(rel_item).suffix.lower() in CODE_EXTENSIONS
            and not is_test_path(rel_item)
            and (repo / rel_item).is_file()
        ):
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

    for rel in sorted(changed_files):
        p = repo / rel
        if not p.is_file():
            continue
        name = p.name
        stem = p.stem
        suffix = p.suffix.lower()
        is_code = suffix in CODE_EXTENSIONS
        is_test = is_test_path(rel)

        masked_lines: list[str] = []
        inline_test_lines: set[int] = set()
        prod_masked_text = ""
        has_unbuffered_socket = False
        read_call_lines: list[int] = []
        added_pub_super = False
        pub_super_lines: list[int] = []

        if is_code:
            try:
                raw_text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                raw_text = ""
            lines = raw_text.splitlines()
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
                        "Production code exceeds 800-line cap; extract a deep cohesive submodule with a narrow interface (<=4 args, private state)",
                        f"{rel} (prod={prod_count}, inline_test={len(inline_test_lines)}, total={len(lines)})",
                    )
                else:
                    _add(
                        "CG-01",
                        "Inline tests push file past 800 lines while production code fits (<=800); move #[cfg(test)] to a dedicated test file — do NOT split the cohesive production module",
                        f"{rel} (prod={prod_count}, inline_test={len(inline_test_lines)}, total={len(lines)})",
                    )
            if CATCHALL_STEM_RE.search(stem):
                _add("CG-01", "Catch-all filename stem; verify narrow single contract", rel)
            if not is_test:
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
                        len(siblings) >= 4
                        and stem not in MICRO_EXEMPT_STEMS
                        and 0 < len(lines) < 50
                    ):
                        _add(
                            "CG-01",
                            f"Micro-fragment implementation file ({len(lines)} lines in {len(siblings)}-file dir {parent_dir}); fold into owning module unless strict DAG leaf isolation requires it",
                            rel,
                        )
                if suffix == ".rs":
                    pub_super_lines = [
                        idx
                        for idx, ml in enumerate(masked_lines, 1)
                        if idx not in inline_test_lines and PUB_SUPER_FIELD_RE.search(ml)
                    ]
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

            if (is_code or is_build_script) and not in_inline_test:
                m_cond = CONDITIONAL_GUARD_RE.search(masked_line)
                if m_cond and not PURE_TEST_CFG_RE.match(stripped):
                    _add("CG-03", "Conditional compilation / feature guard added or modified; check ABI/interface isolation", f"{rel}:{lineno}")
                    _add("CG-17", f"Run conditionally-guarded build/feature branch (`{m_cond.group(1).strip()}`)", f"{rel}:{lineno}")

            if is_code and not is_test and not in_inline_test:
                m_def = DEF_SYMBOL_RE.match(masked_line)
                if m_def:
                    sym = m_def.group(1)
                    if len(sym) >= 6 and not sym.startswith("test_") and sym.lower() not in BOILERPLATE_SYMBOLS:
                        candidate_symbols.append((sym, rel, lineno))

                if UNSAFE_PANIC_RE.search(masked_line):
                    _add("CG-09", "New unwrap() or panic call in non-test code; verify error taxonomy & bounds", f"{rel}:{lineno}")

                if SILENT_SWALLOW_RE.search(masked_line):
                    _add("CG-09", "Silent result/exception discard added; preserve error taxonomy or increment explicit drop counter", f"{rel}:{lineno}")

                if WALL_CLOCK_RE.search(masked_line):
                    _add("CG-11", "Wall-clock API added; confirm timeouts/leases/elapsed durations use a monotonic clock", f"{rel}:{lineno}")

                if THREAD_SPAWN_RE.search(masked_line):
                    _add("CG-10", "Thread spawn in production path; verify O(1) reactor or bounded M-worker pool under 1-to-N scaling (ban 1-thread-per-entity)", f"{rel}:{lineno}")

                if DYNAMIC_ALLOC_RE.search(masked_line):
                    _add("CG-10", "Dynamic buffer allocation in production path; verify bounded pool/scratch reuse on steady-state hot path (0 per-frame heap alloc)", f"{rel}:{lineno}")

                if has_unbuffered_socket and UNBUFFERED_STREAM_IO_RE.search(masked_line):
                    _add("CG-10", "Unbuffered stream read/write on socket path; buffer multi-part frame reads and batch burst completions with one flush before idle", f"{rel}:{lineno}")

                if MULTI_READ_CALL_RE.search(masked_line):
                    read_call_lines.append(lineno)

                if ALLOW_MANY_ARGS_RE.search(masked_line) or PYLINT_MANY_ARGS_RE.search(line_text):
                    _add("CG-01", "High-arity function or too_many_arguments suppression (>=8 params); shallow-split smell — encapsulate state in a cohesive struct or keep state machine in one module", f"{rel}:{lineno}")
                elif FN_DEF_START_RE.match(masked_line) and _count_fn_params(masked_lines, inline_test_lines, lineno) >= 8:
                    _add("CG-01", "High-arity function or too_many_arguments suppression (>=8 params); shallow-split smell — encapsulate state in a cohesive struct or keep state machine in one module", f"{rel}:{lineno}")

                if suffix == ".rs" and PUB_SUPER_FIELD_RE.search(masked_line):
                    added_pub_super = True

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
        if suffix == ".rs" and not is_test and added_pub_super and len(pub_super_lines) >= 6:
            _add(
                "CG-01",
                f"Heavy pub(super) field exposure ({len(pub_super_lines)} fields); keep struct fields private inside one cohesive module or expose narrow methods",
                f"{rel}:{pub_super_lines[0]}",
            )

    if candidate_symbols:
        all_code_files = sorted(
            {
                rel
                for rel in [*tracked_files, *changed_files]
                if Path(rel).suffix.lower() in CODE_EXTENSIONS
                and not is_test_path(rel)
                and (repo / rel).is_file()
            }
        )
        sym_regexes = {
            sym: re.compile(
                rf"\b(?:fn|struct|enum|trait|const|static|def|class)\s+{re.escape(sym)}\b"
            )
            for sym, _rel, _line in candidate_symbols
        }
        sym_locs: dict[str, list[str]] = defaultdict(list)
        for rel in all_code_files:
            m_lines, t_lines = _get_masked(rel)
            for idx, text_line in enumerate(m_lines, 1):
                if idx in t_lines:
                    continue
                for sym, pat in sym_regexes.items():
                    if pat.search(text_line):
                        sym_locs[sym].append(f"{rel}:{idx}")
                        break

        for sym, def_rel, def_line in candidate_symbols:
            others = [loc for loc in sym_locs[sym] if not loc.startswith(f"{def_rel}:")]
            if others:
                _add(
                    "CG-02",
                    f"Symbol `{sym}` also defined elsewhere (Extract-and-Retire or compile-time assert required)",
                    f"{def_rel}:{def_line} vs {others[0]}",
                )

    ordered_gates = {gid: gates[gid] for gid in sorted(gates)}
    return {
        "repo": repo.as_posix(),
        "changed_files": sorted(changed_files),
        "triggered_gates": ordered_gates,
    }


def format_human_report(report: dict[str, Any]) -> str:
    lines: list[str] = []
    gates = report["triggered_gates"]
    lines.append(
        f"diff_gate_triage: {len(report['changed_files'])} changed file(s), "
        f"{len(gates)} gate(s) triggered"
    )
    if not gates:
        lines.append("No high-risk diff triggers detected; run standard targeted unit tests.")
        return "\n".join(lines)

    lines.append("")
    lines.append("Triggered Gates:")
    for gid, hits in gates.items():
        for h in hits:
            lines.append(f"  - [{gid}] {h['reason']} ({h['evidence']})")

    lines.append("")
    lines.append("Pass Criteria (all triggered gates MUST satisfy before PASS):")
    for gid in gates:
        if gid in GATE_PASS_CRITERIA:
            lines.append(f"  - [{gid}] {GATE_PASS_CRITERIA[gid]}")

    lines.append("")
    lines.append("Mandatory Gate Receipt (fill Proof & Verdict before commit/done):")
    lines.append("| Gate | Verdict | Command / file:line Proof |")
    lines.append("| :--- | :--- | :--- |")
    for gid, hits in gates.items():
        sample_ev = ", ".join(h["evidence"] for h in hits[:2])
        lines.append(f"| {gid} | PENDING | {sample_ev} |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-triage Git diff against CG-01..CG-18 gates.")
    parser.add_argument("--repo", default=".", help="Path to Git repository root (default: .)")
    parser.add_argument("--base", default=None, help="Compare against base Git revision (default: HEAD + untracked)")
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

    report = analyze_repo(repo, base=args.base)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_human_report(report))

    if args.fail_on_triggers and report["triggered_gates"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
