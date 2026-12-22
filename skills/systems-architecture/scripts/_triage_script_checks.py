"""Build/CI/test script hygiene checks and Gate Receipt evidence summarization."""

from __future__ import annotations

import re
from pathlib import Path

from _code_masker import is_test_path

_PS1_JOIN_PATH_ARRAY_RE = re.compile(
    r"\bJoin-Path\s+(?:-[A-Za-z]+\s+\S+\s+)*"
    r"(?:\$(?:[A-Za-z_][A-Za-z0-9_]*:)?[A-Za-z0-9_]+|'[^']*'|\"[^\"]*\"|\([^)]+\))\s+"
    r"(?:'[^']*'|\"[^\"]*\"|\$(?:[A-Za-z_][A-Za-z0-9_]*:)?[A-Za-z0-9_]+)\s*,",
    re.IGNORECASE,
)
_PS1_POSIX_SRC_RE = re.compile(r"[A-Za-z0-9_./\\-]*_posix\.c\b", re.IGNORECASE)
_PS1_OS_GUARD_RE = re.compile(
    r"(?:\$IsLinux\b|\$IsMacOS\b|\$IsWindows\b|\bOS\s*-eq\s*['\"]Windows_NT['\"]|\bwsl(?:\.exe)?\b)",
    re.IGNORECASE,
)
_CG17_RUNTIME_EXTS = (".ps1", ".sh", ".py", ".yml", ".yaml", ".cmake")
_COMPILER_INVOCATION_RE = re.compile(
    r"(?:^|[;&|(\s])(?:&\s*)?(?:[A-Za-z0-9_./\\:-]*[\\/])?(?:clang(?:\+\+)?|gcc|g\+\+|cl)(?:\.exe)?(?=$|[\s;&|)])",
    re.IGNORECASE,
)
_COMPILER_PROBE_RE = re.compile(r"(?:--version|\s-v(?:\s|$)|-dumpmachine|-dumpversion)", re.IGNORECASE)
_TEST_C_SRC_RE = re.compile(
    r"(?:^|[\s'\"/\\])(?:test_[^\s'\"]*\.(?:c|cc|cpp|cxx)|[^\s'\"]*_test\.(?:c|cc|cpp|cxx))\b",
    re.IGNORECASE,
)
_TEST_SCRIPT_STEM_RE = re.compile(r"(?:^|[-_])(?:tests?|sil|suite)(?:[-_]|$)", re.IGNORECASE)
_COMPILER_OUTPUT_FLAG_RE = re.compile(r"(?:\s-o\s|/Fe:|\.exe\b)", re.IGNORECASE)


def _strip_ps1_line_comment(line: str) -> str:
    """Drop an unquoted PowerShell `#` line comment while keeping quote contents intact."""
    in_sq = False
    in_dq = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_sq:
            if ch == "'":
                if i + 1 < n and line[i + 1] == "'":
                    i += 2
                    continue
                in_sq = False
        elif in_dq:
            if ch == "`" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_dq = False
        else:
            if ch == "#":
                return line[:i]
            if ch == "'":
                in_sq = True
            elif ch == '"':
                in_dq = True
        i += 1
    return line


def _strip_sh_line_comment(line: str) -> str:
    """Drop an unquoted shell `#` line comment while keeping shebangs and quotes intact."""
    if line.startswith("#!"):
        return ""
    in_sq = False
    in_dq = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_sq:
            if ch == "'":
                in_sq = False
        elif in_dq:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_dq = False
        else:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == "#":
                return line[:i]
            if ch == "'":
                in_sq = True
            elif ch == '"':
                in_dq = True
        i += 1
    return line


def script_compiler_loop_defects(rel_path: str, raw_lines: list[str]) -> list[tuple[int, str]]:
    """Detect ad-hoc C/C++ compiler invocations inside `.sh`/`.ps1` test scripts."""
    suffix = Path(rel_path).suffix.lower()
    if suffix == ".ps1":
        stripped = [_strip_ps1_line_comment(ln) for ln in raw_lines]
    elif suffix == ".sh":
        stripped = [_strip_sh_line_comment(ln) for ln in raw_lines]
    else:
        return []
    is_runner = is_test_path(rel_path) or bool(_TEST_SCRIPT_STEM_RE.search(Path(rel_path).stem))
    defects: list[tuple[int, str]] = []
    for lineno, code in enumerate(stripped, 1):
        m_cc = _COMPILER_INVOCATION_RE.search(code)
        if not m_cc:
            continue
        rest = code[m_cc.end():]
        if _COMPILER_PROBE_RE.search(rest):
            continue
        if _TEST_C_SRC_RE.search(rest) or (is_runner and _COMPILER_OUTPUT_FLAG_RE.search(rest)):
            defects.append((
                lineno,
                "Ad-hoc C/C++ compiler invocation in test script; migrate to build-integrated CMake + CTest runner",
            ))
    return defects


def _ps1_brace_delta(code: str) -> int:
    """Count net `{` minus `}` outside PowerShell single/double-quoted strings."""
    in_sq = False
    in_dq = False
    delta = 0
    i = 0
    n = len(code)
    while i < n:
        ch = code[i]
        if in_sq:
            if ch == "'":
                if i + 1 < n and code[i + 1] == "'":
                    i += 2
                    continue
                in_sq = False
        elif in_dq:
            if ch == "`" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_dq = False
        else:
            if ch == "'":
                in_sq = True
            elif ch == '"':
                in_dq = True
            elif ch == "{":
                delta += 1
            elif ch == "}":
                delta -= 1
        i += 1
    return delta


_PS1_FN_HDR_RE = re.compile(r"^\s*function\s+[A-Za-z0-9_-]+\b", re.IGNORECASE)
_PS1_VALUE_RETURN_RE = re.compile(r"^\s*return\s+(?!\s*(?:;|$))\S", re.IGNORECASE)
_PS1_BARE_CLI_RE = re.compile(
    r"^\s*(?:&\s+\$[A-Za-z0-9_:]+|(?:cargo|ctest|cmake|ninja|git|pytest)(?:\.exe)?)\s+",
    re.IGNORECASE,
)
_PS1_STDOUT_CAPTURED_RE = re.compile(
    r"\|\s*(?:Out-(?:Host|Null|File|String)|Tee-Object|ForEach-Object|Where-Object|"
    r"Select-Object|Select-String)\b|(?:[1*]?>>?)\s*(?!&[12]\b)\S",
    re.IGNORECASE,
)
_PY_POPEN_RE = re.compile(r"\bPopen\s*\(")
_PY_PIPE_RE = re.compile(r"\bPIPE\b")
_PY_WAIT_RE = re.compile(r"\.wait\s*\(")
_PY_DRAIN_RE = re.compile(r"(?:\.communicate\s*\(|\.stdout\b|\.stderr\b)")
_TEST_BENCH_PATH_RE = re.compile(
    r"(?:^|/)(?:live-bench|bench|e2e)(?:/|$)|(?:^|[-_/])(?:verify|bench)[-_]",
    re.IGNORECASE,
)
_WILDCARD_TEARDOWN_RE = re.compile(
    r"(?:['\"][A-Za-z0-9_.-]*(?:detach|kill|disconnect|remove|reset)['\"]\s*,\s*['\"]all['\"]"
    r"|\b(?:killall|pkill\s+-9)\b"
    r"|\btaskkill(?:\.exe)?\b[^\n]*/im\b"
    r"|\b[A-Za-z0-9_.-]+-detach\s+['\"]?all['\"]?(?:\s|$))",
    re.IGNORECASE,
)


def _ps1_value_fn_stdout_defects(stripped: list[str]) -> list[tuple[int, str]]:
    """Flag bare external CLI calls inside PowerShell functions that return explicit values."""
    defects: list[tuple[int, str]] = []
    n = len(stripped)
    i = 0
    while i < n:
        if not _PS1_FN_HDR_RE.match(stripped[i]):
            i += 1
            continue
        depth = 0
        opened = False
        body_start: int | None = None
        j = i
        while j < n:
            d = _ps1_brace_delta(stripped[j])
            if not opened and "{" in stripped[j]:
                opened = True
                body_start = j
            depth += d
            if opened and depth <= 0:
                break
            j += 1
        if opened and body_start is not None and depth <= 0:
            has_val_ret = any(_PS1_VALUE_RETURN_RE.match(stripped[k]) for k in range(body_start, j + 1))
            if has_val_ret:
                k = body_start
                while k <= j:
                    code = stripped[k]
                    if _PS1_BARE_CLI_RE.match(code):
                        combined = code
                        end_k = k
                        while end_k < j and stripped[end_k].rstrip().endswith("`"):
                            end_k += 1
                            combined += " " + stripped[end_k].lstrip()
                        if not _PS1_STDOUT_CAPTURED_RE.search(combined):
                            defects.append((
                                k + 1,
                                "Uncaptured external command stdout inside PowerShell function with "
                                "explicit value return pollutes return pipeline; pipe to "
                                "'| Out-Host' / '| Out-Null' or assign",
                            ))
                        k = end_k
                    k += 1
            i = j + 1
        else:
            i += 1
    return defects


def py_script_defects(
    rel_path: str, raw_lines: list[str], masked_lines: list[str],
) -> list[tuple[str, int, str]]:
    """Detect Python subprocess Popen(..., PIPE) + .wait() without .communicate()/pipe drain."""
    del rel_path, raw_lines
    masked_text = "\n".join(masked_lines)
    if not (_PY_POPEN_RE.search(masked_text) and _PY_PIPE_RE.search(masked_text)):
        return []
    defects: list[tuple[str, int, str]] = []
    total = len(masked_lines)
    for lineno, line in enumerate(masked_lines, 1):
        if not _PY_WAIT_RE.search(line):
            continue
        win = "\n".join(masked_lines[max(0, lineno - 13) : min(total, lineno + 12)])
        if not _PY_DRAIN_RE.search(win):
            defects.append((
                "CG-17",
                lineno,
                "Subprocess Popen(..., PIPE) with .wait() without .communicate()/pipe drain "
                "risks 64 KiB pipe deadlock and hides child stderr on failure",
            ))
    return defects


def test_wildcard_teardown_defects(rel_path: str, raw_lines: list[str]) -> list[tuple[int, str]]:
    """Detect global/wildcard resource teardown commands in test/bench scripts."""
    norm = rel_path.replace("\\", "/")
    if not (is_test_path(norm) or _TEST_BENCH_PATH_RE.search(norm)):
        return []
    suffix = Path(norm).suffix.lower()
    if suffix == ".ps1":
        stripped = [_strip_ps1_line_comment(ln) for ln in raw_lines]
    elif suffix in {".sh", ".py"}:
        stripped = [_strip_sh_line_comment(ln) for ln in raw_lines]
    else:
        return []
    defects: list[tuple[int, str]] = []
    for lineno, code in enumerate(stripped, 1):
        if _WILDCARD_TEARDOWN_RE.search(code):
            defects.append((
                lineno,
                "Global/wildcard resource teardown in test/bench script; "
                "snapshot baseline and reclaim strictly owned IDs (post == baseline)",
            ))
    return defects


def ps1_script_defects(raw_lines: list[str]) -> list[tuple[int, str]]:
    """Detect PowerShell Join-Path array bugs, unguarded *_posix.c, and uncaptured CLI returns."""
    stripped = [_strip_ps1_line_comment(ln) for ln in raw_lines]
    has_os_guard = any(_PS1_OS_GUARD_RE.search(ln) for ln in stripped)
    defects: list[tuple[int, str]] = []
    for lineno, code in enumerate(stripped, 1):
        if _PS1_JOIN_PATH_ARRAY_RE.search(code):
            defects.append((
                lineno,
                "PowerShell Join-Path with comma-separated child array binds -AdditionalChildPath "
                "(broken nested path); join each child path separately",
            ))
        if not has_os_guard and _PS1_POSIX_SRC_RE.search(code):
            defects.append((
                lineno,
                "Unconditional *_posix.c compilation in PowerShell script without OS/WSL guard; "
                "guard POSIX-only sources on Windows",
            ))
    defects.extend(_ps1_value_fn_stdout_defects(stripped))
    return defects


def _cg17_runtime_key(evidence: str) -> str | None:
    rel = evidence.split(":", 1)[0]
    p = Path(rel)
    if p.name in {"Makefile", "Dockerfile", "Jenkinsfile"}:
        return p.name
    suf = p.suffix.lower()
    if suf in _CG17_RUNTIME_EXTS:
        return suf
    return None


def summarize_gate_receipt_evidence(gid: str, hits: list[dict[str, str]]) -> str:
    """Format Gate Receipt evidence without letting CI/header hits hide touched scripts."""
    unique_evs = list(dict.fromkeys(h["evidence"] for h in hits))
    if gid != "CG-17":
        shown = unique_evs[:2]
        rem = len(unique_evs) - len(shown)
        return ", ".join(shown) + (f" (+{rem} more)" if rem > 0 else "")

    selected: list[str] = []
    seen_rt: set[str] = set()
    # First pass: at least one representative per distinct script/workflow runtime.
    for ev in unique_evs:
        rt = _cg17_runtime_key(ev)
        if rt is not None and rt not in seen_rt:
            selected.append(ev)
            seen_rt.add(rt)
            if len(selected) >= 6:
                break
    # Second pass: fill remaining slots with additional distinct script/workflow paths.
    if len(selected) < 6:
        for ev in unique_evs:
            if ev in selected:
                continue
            if _cg17_runtime_key(ev) is not None:
                selected.append(ev)
                if len(selected) >= 6:
                    break
    # Third pass: backfill any remaining non-script hits (e.g. conditional #if branches).
    if len(selected) < 6:
        for ev in unique_evs:
            if ev not in selected:
                selected.append(ev)
                if len(selected) >= 6:
                    break
    rem = len(unique_evs) - len(selected)
    return ", ".join(selected) + (f" (+{rem} more)" if rem > 0 else "")
