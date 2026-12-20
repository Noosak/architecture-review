"""Parallel test conflict-isolation & fake-pass/skip triage checks (CG-17, CG-18)."""

from __future__ import annotations

import re
from pathlib import Path

from _code_masker import is_test_path
from _triage_lang_checks import _strip_ps1_line_comment, _strip_sh_line_comment

_BIND_CALL_RE = re.compile(
    r"(?:\b(?:TcpListener|UdpSocket|UnixListener)::bind|\.(?:bind))\s*\("
)
_FIXED_LOOPBACK_PORT_RE = re.compile(
    r"""(?:127\.0\.0\.1|localhost|\[?::1\]?)\s*(?::|["']\s*,\s*)([1-9]\d{0,4})\b"""
)
_SHARED_TMP_OR_PIPE_RE = re.compile(
    r"""["'](?:/tmp/|/var/tmp/|\\\\\.\\pipe\\|[A-Za-z]:[\\/]+Temp[\\/]+)[^"'{}$\s]+["']""",
    re.IGNORECASE,
)
_TEMP_SCOPING_RE = re.compile(
    r"\b(?:tempfile|TempDir|NamedTempFile|mkdtemp|mkstemp|tmp_path|getpid|"
    r"process::id|uuid|temp_dir|GetTempFileName|New-TemporaryFile|O_EXCL)\b"
)
_HIL_PATH_RE = re.compile(
    r"(?:^|/)(?:live[-_]bench|hil|hw[-_]test|bench[-_]live)/", re.IGNORECASE
)
_HIL_HW_OP_RE = re.compile(
    r"(?:\bserial\.Serial\s*\(|\busbip\b|\bopenocd\b|\busb\.core\.find\s*\(|"
    r"\bidf\.py\s+flash\b|\bpyocd\b)"
)
_HOST_LOCK_RE = re.compile(
    r"(?:\bflock\b|\bmsvcrt\.locking\b|\bFileLock\b|\bhil_lock\b|"
    r"\bbench_lock\b|System\.Threading\.Mutex|\bfcntl\.lockf\b|\bO_EXCL\b)"
)
_UNCOND_TEST_SKIP_RE = re.compile(
    r"(?:#\[\s*ignore\b|@\s*unittest\.skip\b|\bpytest\.skip\s*\(|\bGTEST_SKIP\s*\()"
)
_GATE_SCRIPT_STEM_RE = re.compile(r"(?:verify|gate|check|audit)", re.IGNORECASE)
_TOOL_PROBE_RE = re.compile(r"(?:\bshutil\.which\s*\(|\bcommand\s+-v\b|\bGet-Command\b)")
_EXIT_ZERO_RE = re.compile(r"(?:\breturn\s+0\b|\bsys\.exit\s*\(\s*0\s*\)|\bexit\s+0\b)")
_EXPLICIT_PARTIAL_RE = re.compile(
    r"(?:PARTIAL|UNVERIFIED|allow_missing|skip_external)", re.IGNORECASE
)


def _strip_line_comments(suffix: str, raw_lines: list[str]) -> list[str]:
    if suffix == ".ps1":
        return [_strip_ps1_line_comment(ln) for ln in raw_lines]
    if suffix in {".py", ".sh"}:
        return [_strip_sh_line_comment(ln) for ln in raw_lines]
    # Strip trailing // line comments outside simple URLs/strings for C/Rust/JS/Go.
    out: list[str] = []
    for ln in raw_lines:
        stripped = ln.lstrip()
        if stripped.startswith("//"):
            out.append("")
            continue
        idx = ln.find("//")
        if idx > 0 and ln[idx - 1] != ":":
            out.append(ln[:idx])
        else:
            out.append(ln)
    return out


def test_isolation_defects(
    rel_path: str, raw_lines: list[str], masked_lines: list[str]
) -> list[tuple[str, int, str]]:
    """Flag parallel-test collisions, unlocked HIL access, skips, and fake-green gates."""
    norm = rel_path.replace("\\", "/")
    p = Path(norm)
    suffix = p.suffix.lower()
    if not raw_lines:
        return []

    code_lines = _strip_line_comments(suffix, raw_lines)
    joined_code = "\n".join(code_lines)
    defects: list[tuple[str, int, str]] = []
    is_test = is_test_path(norm)

    if is_test:
        has_scoping = bool(_TEMP_SCOPING_RE.search(joined_code))
        for lineno, line in enumerate(code_lines, 1):
            masked_ln = masked_lines[lineno - 1] if lineno <= len(masked_lines) else line
            if _BIND_CALL_RE.search(masked_ln) or _BIND_CALL_RE.search(line):
                m_port = _FIXED_LOOPBACK_PORT_RE.search(line)
                if m_port and 1 <= int(m_port.group(1)) <= 65535:
                    defects.append((
                        "CG-18",
                        lineno,
                        "Hardcoded non-zero loopback bind port in test; "
                        "bind ephemeral port 0 (e.g., 127.0.0.1:0) for parallel runner safety",
                    ))
            if not has_scoping and _SHARED_TMP_OR_PIPE_RE.search(line):
                defects.append((
                    "CG-18",
                    lineno,
                    "Hardcoded unscoped temp or named-pipe path in test; "
                    "use per-run TempDir/tempfile or PID/UUID-scoped names for parallel safety",
                ))
            if _UNCOND_TEST_SKIP_RE.search(line):
                defects.append((
                    "CG-18",
                    lineno,
                    "Skipped/ignored test annotation added; verify gates fail closed or disclose "
                    "[Unverified ...] rather than silent green skip",
                ))

    if _HIL_PATH_RE.search(norm) and suffix in {".py", ".ps1"}:
        if not _HOST_LOCK_RE.search(joined_code):
            for lineno, line in enumerate(code_lines, 1):
                if _HIL_HW_OP_RE.search(line):
                    defects.append((
                        "CG-18",
                        lineno,
                        "Physical HIL/bench hardware access without host-wide OS lockfile; "
                        "acquire an exclusive lock (<temp>/hil_<target>.lock) before opening hardware buses",
                    ))
                    break

    if not is_test and suffix in {".py", ".sh", ".ps1"} and _GATE_SCRIPT_STEM_RE.search(p.stem):
        total = len(code_lines)
        for idx, line in enumerate(code_lines):
            if not _TOOL_PROBE_RE.search(line):
                continue
            lookahead = "\n".join(code_lines[idx : min(total, idx + 5)])
            context = "\n".join(code_lines[idx : min(total, idx + 6)])
            if _EXIT_ZERO_RE.search(lookahead) and not _EXPLICIT_PARTIAL_RE.search(context):
                defects.append((
                    "CG-17",
                    idx + 1,
                    "Silent exit-0 fallback on missing tool in gate script; "
                    "fail closed non-zero or require explicit opt-out printing PARTIAL / UNVERIFIED",
                ))

    return defects
