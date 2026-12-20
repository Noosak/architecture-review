"""Language-aware guards, callable scanning, CG-07, and CG-09 checks for `diff_gate_triage.py`."""

from __future__ import annotations

import re

from pathlib import Path

from _code_masker import (
    C_CTRL_KEYWORDS, C_SOURCE_EXTENSIONS, _match_delim,
    _split_top_level_commas, _split_top_level_params, _tokenize_rust_masked,
    is_test_path,
)

C_HEADER_EXTENSIONS = {".h", ".hpp", ".hh", ".hxx"}
STANDARD_FEATURE_MACROS = frozenset({
    "_POSIX_C_SOURCE", "_XOPEN_SOURCE", "_GNU_SOURCE", "_DEFAULT_SOURCE",
    "_FILE_OFFSET_BITS", "_CRT_SECURE_NO_WARNINGS", "WIN32_LEAN_AND_MEAN", "NOMINMAX",
})
C_NON_TYPE_KEYWORDS = C_CTRL_KEYWORDS | {"goto", "case", "default", "break", "continue", "throw", "delete", "new", "typedef", "using", "namespace"}
C_VOID_CALL_DISCARD_RE = re.compile(r"^\s*\(\s*void\s*\)\s*(?:\(\s*)*[A-Za-z_][A-Za-z0-9_]*(?:\s*(?:->|\.|::)\s*[A-Za-z_][A-Za-z0-9_]*)*\s*\(")
CONDITIONAL_GUARD_RE = re.compile(r"(#!?\[\s*(?:cfg|cfg_attr)\([^\]\n]*\]|#!?\[\s*(?:cfg|cfg_attr)\([^\n]*|^\s*#\s*(?:ifdef|ifndef|if|elif)\s+\S[^\n]*)")
CG07_REASON = "Boolean dirty/busy state or unversioned clear_dirty() in concurrent/async path; use pending_count > 0 drain and monotonic write_seq == flushed_seq compare-clear"
CG07_RE = re.compile(
    r"\bclear_dirty\s*\(|[A-Za-z0-9_]*(?i:dirty|busy)[A-Za-z0-9_]*\s*:\s*(?:(?:core::|std::)?sync::atomic::)?(?:AtomicBool|bool)\b"
    r"|\b(?:bool|_Bool|atomic_bool|std::atomic\s*<\s*bool\s*>|AtomicBool)\s+\*?\s*[A-Za-z0-9_]*(?i:dirty|busy)[A-Za-z0-9_]*\b\s*(?:;|=|\{|,|:\s*\d)"
    r"|(?:\.|->)\s*[A-Za-z0-9_]*(?i:dirty|busy)[A-Za-z0-9_]*\s*=(?!=)\s*(?:false|False|0(?:[uUlL]+)?)\b"
)
FN_DEF_NAME_RE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?(?:extern\s+\"[^\"]*\"\s+)?(?:fn|def)\s+([A-Za-z_][A-Za-z0-9_]*)")
C_CALL_HEAD_RE = re.compile(r"^\s*(?:[A-Za-z_][A-Za-z0-9_]*::)*([A-Za-z_][A-Za-z0-9_]*)\s*\(")
C_POST_KW_RE = re.compile(r"^(?:const|noexcept|override|final|volatile|mutable|[A-Z_][A-Z0-9_]*)\b")
NODISCARD_ATTR_RE = re.compile(r"\[\[\s*nodiscard\b|\b(?:__)?warn_unused_result(?:__)?\b|\bMUST_CHECK\b")
NODISCARD_SKIP_NAMES = C_CTRL_KEYWORDS | {"nodiscard", "__attribute__", "warn_unused_result", "__warn_unused_result__", "MUST_CHECK", "decltype"}
_CPP_GUARD_RE = re.compile(r"^#\s*(?:ifdef\s+__cplusplus|if\s+defined\s*(?:\(\s*__cplusplus\s*\)|__cplusplus))\s*$")
_IFNDEF_RE = re.compile(r"^#\s*ifndef\s+([A-Za-z_][A-Za-z0-9_]*)\s*$")
_IF_NOT_DEF_RE = re.compile(r"^#\s*if\s+!\s*defined\s*(?:\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)|([A-Za-z_][A-Za-z0-9_]*))\s*$")
_PREPROC_RE = re.compile(r"^\s*#\s*(?:ifdef|ifndef|if|elif)\b")
_RUST_LET_DISCARD_RE = re.compile(r"^\s*let\s+_\s*=(?!=)")
_RUST_OK_SEMI_RE = re.compile(r"\.ok\s*\(\s*\)\s*;")
_RUST_BIND_START_RE = re.compile(r"^\s*(?:let\s+(?!_\s*=(?!=))|return\b|const\s+|static\s+|[A-Za-z_][A-Za-z0-9_.\[\]]*\s*=(?!=))")
_PY_EXCEPT_SINGLE_RE = re.compile(r"^\s*except(?:\s+[^:\n]+)?\s*:\s*(?:pass|\.\.\.)\s*$")
_PY_EXCEPT_HDR_RE = re.compile(r"^\s*except(?:\s+[^:\n]+)?\s*:\s*$")
_PY_NOOP_BODY_RE = re.compile(r"^\s*(?:pass|\.\.\.)\s*$")
_PREV_TOK_RE = re.compile(r"::|[*&]|[A-Za-z_][A-Za-z0-9_]*|\S")
_INIT_SEG_RE = re.compile(r"^(?:::)?[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*")
_C_TYPE_BAD_END = set(";{},):=")


def _skip_ws(text: str, pos: int) -> int:
    while pos < len(text) and text[pos].isspace():
        pos += 1
    return pos


def _skip_balanced(text: str, pos: int, op: str, cl: str) -> int:
    if pos >= len(text) or text[pos] != op:
        return -1
    depth = 0
    for idx in range(pos, len(text)):
        depth += (text[idx] == op) - (text[idx] == cl)
        if depth == 0:
            return idx + 1
    return -1


def _skip_c_attr_at(text: str, i: int) -> int:
    """Return index past `[[...]]` or `__attribute__((...))` at `i`, `0` if none, `-1` if unbalanced."""
    if text.startswith("[[", i):
        end = text.find("]]", i + 2)
        return (end + 2) if end != -1 else -1
    if text.startswith("__attribute__", i) and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
        return _skip_balanced(text, _skip_ws(text, i + 13), "(", ")")
    return 0


def _strip_c_attrs(text: str, drop_angles: bool = False) -> str:
    out, i, n = [], 0, len(text)
    while i < n:
        if (attr_end := _skip_c_attr_at(text, i)) != 0:
            if attr_end == -1:
                return ""
            out.append(" "); i = attr_end; continue
        if drop_angles and text[i] == "<":
            if (end := _skip_balanced(text, i, "<", ">")) == -1:
                return ""
            out.append(" "); i = end; continue
        out.append(text[i]); i += 1
    return "".join(out)


def _cfg_is_test_or_doc(expr: list[str]) -> bool:
    if len(expr) == 1:
        return expr[0] in {"test", "doc", "docsrs"}
    if len(expr) >= 3 and expr[1] == "(" and expr[-1] == ")":
        op, args = expr[0], _split_top_level_commas(expr[2:-1])
        return any(_cfg_is_test_or_doc(a) for a in args) if op == "all" else (
            bool(args) and all(_cfg_is_test_or_doc(a) for a in args) if op == "any" else False
        )
    return False


def _next_nonblank(masked_lines: list[str], lineno: int) -> str | None:
    return next((s for i in range(lineno, len(masked_lines)) if (s := masked_lines[i].strip())), None)


def _prev_nonblank(masked_lines: list[str], lineno: int) -> tuple[int, str] | None:
    return next(((i + 1, s) for i in range(lineno - 2, -1, -1) if (s := masked_lines[i].strip())), None)


def is_guard_applicable(suffix: str, guard_text: str) -> bool:
    return (suffix in C_SOURCE_EXTENSIONS) if _PREPROC_RE.match(guard_text) else (suffix == ".rs")


def is_benign_conditional_guard(masked_lines: list[str], lineno: int, suffix: str, guard_text: str) -> bool:
    g = guard_text.strip()
    if suffix == ".rs" and (g.startswith("#[") or g.startswith("#![")):
        blob = g if "]" in g else " ".join([g, *masked_lines[lineno : min(len(masked_lines), lineno + 10)]])
        tokens = _tokenize_rust_masked([blob])
        if len(tokens) < 4 or tokens[0][0] not in {"#", "#!"} or tokens[1][0] != "[":
            return False
        inner = [t[0] for t in tokens[2 : _match_delim(tokens, 1, "[", "]")]]
        if len(inner) >= 4 and inner[1] == "(" and inner[-1] == ")" and inner[0] in {"cfg", "cfg_attr"}:
            args = _split_top_level_commas(inner[2:-1])
            return _cfg_is_test_or_doc(inner[2:-1]) if inner[0] == "cfg" else (bool(args) and _cfg_is_test_or_doc(args[0]))
        return False
    if suffix not in C_SOURCE_EXTENSIONS:
        return False
    if _CPP_GUARD_RE.match(g):
        return True
    m_ifn = _IFNDEF_RE.match(g)
    m_nd = None if m_ifn else _IF_NOT_DEF_RE.match(g)
    if not m_ifn and not m_nd:
        return False
    macro = m_ifn.group(1) if m_ifn else (m_nd.group(1) or m_nd.group(2))
    nxt = _next_nonblank(masked_lines, lineno)
    if not nxt or not re.match(rf"^#\s*define\s+{re.escape(macro)}(?:\s|$)", nxt):
        return False
    return (suffix in C_HEADER_EXTENSIONS) or (bool(m_ifn) and macro in STANDARD_FEATURE_MACROS)


def _find_matching_paren(
    masked_lines: list[str], inline_test_lines: set[int], start_line: int, open_col: int, max_span: int = 40,
) -> tuple[int, int, str] | None:
    depth, chunks = 0, []
    for ln in range(start_line, min(len(masked_lines), start_line + max_span) + 1):
        if ln in inline_test_lines and ln != start_line:
            return None
        line = masked_lines[ln - 1]
        for col in range(open_col if ln == start_line else 0, len(line)):
            ch = line[col]
            if ch == "(":
                depth += 1
                if depth == 1:
                    continue
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return ln, col, "".join(chunks)
            if depth >= 1:
                chunks.append(ch)
        if depth >= 1:
            chunks.append(" ")
    return None


def _strip_post_paren_to_body(after: str) -> bool:
    pos, n = 0, len(after)
    while (pos := _skip_ws(after, pos)) < n:
        if (attr_end := _skip_c_attr_at(after, pos)) != 0:
            if attr_end == -1: return False
            pos = attr_end; continue
        if m_kw := C_POST_KW_RE.match(after[pos:]):
            pos += m_kw.end()
            if m_kw.group(0) == "noexcept" and (j := _skip_ws(after, pos)) < n and after[j] == "(":
                if (pos := _skip_balanced(after, j, "(", ")")) == -1: return False
            continue
        break
    if (pos := _skip_ws(after, pos)) < n and after[pos] == ":" and not after.startswith("::", pos):
        pos += 1
        while (pos := _skip_ws(after, pos)) < n and (m_seg := _INIT_SEG_RE.match(after[pos:])):
            pos = _skip_ws(after, pos + m_seg.end())
            if pos < n and after[pos] == "<":
                if (end := _skip_balanced(after, pos, "<", ">")) == -1: return False
                pos = _skip_ws(after, end)
            if pos >= n or after[pos] not in {"(", "{"}: return False
            if (end := _skip_balanced(after, pos, after[pos], ")" if after[pos] == "(" else "}")) == -1: return False
            pos = _skip_ws(after, end)
            if pos >= n or after[pos] != ",": break
            pos += 1
    return (pos := _skip_ws(after, pos)) < n and after[pos] == "{"


def _is_c_return_type_line(line: str) -> bool:
    s = line.strip()
    if not s or s.startswith("#") or s[-1] in _C_TYPE_BAD_END:
        return False
    tokens = _PREV_TOK_RE.findall(_strip_c_attrs(s, drop_angles=True))
    return bool(tokens) and any(t not in {"::", "*", "&"} for t in tokens) and all(
        t in {"::", "*", "&"} or (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", t) and t not in C_NON_TYPE_KEYWORDS)
        for t in tokens
    )


def _parse_c_case1_header(line: str) -> tuple[str, int] | None:
    s = line.lstrip()
    if not s or s.startswith("#"): return None
    i, n, tok_count, first_word, last_ident = len(line) - len(s), len(line), 0, True, None
    while (i := _skip_ws(line, i)) < n:
        ch = line[i]
        if ch in "=;{},?": return None
        if ch == "(": return (last_ident, i) if (tok_count >= 1 and last_ident and last_ident not in C_CTRL_KEYWORDS) else None
        if (attr_end := _skip_c_attr_at(line, i)) != 0:
            if attr_end == -1: return None
            tok_count += 1; last_ident = None; first_word = False; i = attr_end; continue
        if ch == "<":
            if (i := _skip_balanced(line, i, "<", ">")) == -1: return None
            continue
        if ch in "*&" or line.startswith("::", i): i += 2 if ch == ":" else 1; continue
        if not (m_id := re.match(r"~?[A-Za-z_][A-Za-z0-9_]*", line[i:])): return None
        word, end_id = m_id.group(0), i + m_id.end()
        if first_word and word in C_NON_TYPE_KEYWORDS: return None
        first_word = False
        if line.startswith("::", end_id): i = end_id + 2; continue
        tok_count += int(last_ident is not None); last_ident, i = word, end_id
    return None


def _count_params(raw_params: str, is_c: bool) -> int:
    s = raw_params.strip()
    if not s or (is_c and s == "void"):
        return 0
    if is_c:
        return sum(1 for p in _split_top_level_params(s) if p and p != "void")
    skip = {"self", "&self", "&mut self", "mut self", "cls", "*", "/"}
    return sum(1 for p in _split_top_level_params(s) if (t := re.sub(r"\s+", " ", p).strip()) and t not in skip and not t.startswith("self:"))


def _find_rust_py_open(masked_lines: list[str], inline_test_lines: set[int], ln: int, col0: int) -> tuple[int, int] | None:
    angle = 0
    for cur_ln in range(ln, min(len(masked_lines), ln + 30) + 1):
        if cur_ln in inline_test_lines and cur_ln != ln:
            return None
        cur_text = masked_lines[cur_ln - 1]
        for col in range(col0 if cur_ln == ln else 0, len(cur_text)):
            ch = cur_text[col]
            if angle > 0:
                angle += (ch == "<") - (ch == ">"); continue
            if ch.isspace():
                continue
            if ch == "<":
                angle = 1
            elif ch == "(":
                return cur_ln, col
            else:
                return None
    return None


def iter_callable_defs(masked_lines: list[str], inline_test_lines: set[int], suffix: str) -> list[tuple[str, int, int, int]]:
    """Return `(name, start_line, close_paren_line, param_count)` for callable definitions."""
    out: list[tuple[str, int, int, int]] = []
    if suffix in {".rs", ".py"}:
        for ln, line in enumerate(masked_lines, 1):
            if ln not in inline_test_lines and (m := FN_DEF_NAME_RE.match(line)):
                if (op := _find_rust_py_open(masked_lines, inline_test_lines, ln, m.end())) and (f := _find_matching_paren(masked_lines, inline_test_lines, *op)):
                    out.append((m.group(1), ln, f[0], _count_params(f[2], is_c=False)))
        return out
    if suffix not in C_SOURCE_EXTENSIONS:
        return out
    for ln, line in enumerate(masked_lines, 1):
        if ln in inline_test_lines:
            continue
        parsed = _parse_c_case1_header(line)
        if not parsed and ln >= 2 and line and not line[0].isspace() and (ln - 1) not in inline_test_lines:
            if (m2 := C_CALL_HEAD_RE.match(line)) and m2.group(1) not in C_CTRL_KEYWORDS and _is_c_return_type_line(masked_lines[ln - 2]):
                parsed = (m2.group(1), m2.end() - 1)
        if parsed and (f := _find_matching_paren(masked_lines, inline_test_lines, ln, parsed[1])):
            after = " ".join([masked_lines[f[0] - 1][f[1] + 1 :]] + [masked_lines[k] for k in range(f[0], min(len(masked_lines), f[0] + 10)) if (k + 1) not in inline_test_lines])
            if _strip_post_paren_to_body(after):
                out.append((parsed[0], ln, f[0], _count_params(f[2], is_c=True)))
    return out


def collect_nodiscard_c_funcs(file_lines_map: dict[str, tuple[list[str], set[int]]]) -> set[str]:
    """Collect C/C++ functions marked `[[nodiscard]]`, `warn_unused_result`, or `MUST_CHECK`."""
    names: set[str] = set()
    for masked_lines, inline_test_lines in file_lines_map.values():
        for ln, line in enumerate(masked_lines, 1):
            if ln in inline_test_lines or not NODISCARD_ATTR_RE.search(line):
                continue
            parts: list[str] = []
            for k in range(ln - 1, min(len(masked_lines), ln + 4)):
                if k + 1 in inline_test_lines:
                    break
                parts.append(masked_lines[k])
                if ";" in masked_lines[k] or "{" in masked_lines[k]:
                    break
            cleaned = _strip_c_attrs(" ".join(parts))
            for m in re.finditer(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(", cleaned):
                sym = m.group(1)
                if len(sym) >= 2 and sym not in NODISCARD_SKIP_NAMES and "=" not in cleaned[: m.start()]:
                    if (end := _skip_balanced(cleaned, m.end() - 1, "(", ")")) != -1 and (";" in cleaned[end:] or "{" in cleaned[end:]):
                        names.add(sym); break
    return names


def is_bare_nodiscard_call(masked_lines: list[str], inline_test_lines: set[int], lineno: int, nodiscard_funcs: set[str]) -> str | None:
    if not nodiscard_funcs or not (m := C_CALL_HEAD_RE.match(masked_lines[lineno - 1])) or m.group(1) not in nodiscard_funcs:
        return None
    if lineno >= 2 and _is_c_return_type_line(masked_lines[lineno - 2]):
        return None
    if not (found := _find_matching_paren(masked_lines, inline_test_lines, lineno, m.end() - 1, max_span=20)):
        return None
    tail = masked_lines[found[0] - 1][found[1] + 1 :]
    nxt = tail if tail.strip() else (_next_nonblank(masked_lines, found[0]) or "")
    return m.group(1) if nxt.lstrip().startswith(";") else None


def rust_discard_hit(masked_lines: list[str], lineno: int) -> bool:
    line = masked_lines[lineno - 1]
    if _RUST_LET_DISCARD_RE.match(line):
        return True
    if not (m_ok := _RUST_OK_SEMI_RE.search(line)):
        return False
    prefix = line[: m_ok.start()]
    cut = max(prefix.rfind(";"), prefix.rfind("{"))
    stmt_first = prefix[cut + 1 :]
    if cut == -1:
        for idx in range(lineno - 2, max(-1, lineno - 7), -1):
            if not (prev := masked_lines[idx].strip()) or prev.endswith((";", "{", "}")):
                break
            stmt_first = prev
    return not bool(_RUST_BIND_START_RE.match(stmt_first))


def py_silent_except_line(masked_lines: list[str], lineno: int) -> int | None:
    line = masked_lines[lineno - 1]
    if _PY_EXCEPT_SINGLE_RE.match(line): return lineno
    if _PY_EXCEPT_HDR_RE.match(line): return lineno if ((n := _next_nonblank(masked_lines, lineno)) and _PY_NOOP_BODY_RE.match(n)) else None
    if _PY_NOOP_BODY_RE.match(line): return p[0] if ((p := _prev_nonblank(masked_lines, lineno)) and _PY_EXCEPT_HDR_RE.match(p[1])) else None
    return None


def has_cg07_dirty_or_busy(masked_line: str) -> bool:
    return bool(CG07_RE.search(masked_line))


_BACKEND_TOKENS = frozenset({
    "posix", "win32", "windows", "linux", "macos", "unix", "darwin", "bsd",
    "freertos", "zephyr", "threadx", "rtthread", "baremetal", "lwip", "smoltcp",
    "esp", "idf", "stm32", "nrf", "sil", "sim", "mock", "stub", "null", "noop",
    "cherryusb", "tinyusb", "libusb", "winusb", "tokio", "asyncstd", "smol",
})
_BACKEND_PREFIX_ENDS = ("_pal", "_osal", "_hal", "_backend", "_driver", "_port")


def are_sibling_backend_peers(rel_a: str, rel_b: str) -> bool:
    """Return True when two same-dir, same-ext files implement sibling `1 backend <-> 1 file` peers."""
    if rel_a == rel_b:
        return False
    pa, pb = Path(rel_a), Path(rel_b)
    if pa.parent != pb.parent or pa.suffix.lower() != pb.suffix.lower():
        return False
    parts_a = pa.stem.lower().split("_")
    parts_b = pb.stem.lower().split("_")
    common = 0
    for ta, tb in zip(parts_a, parts_b):
        if ta != tb:
            break
        common += 1
    if common == 0 or common >= len(parts_a) or common >= len(parts_b):
        return False
    prefix = "_".join(parts_a[:common])
    if len(prefix) < 4:
        return False
    suf_a = parts_a[common:]
    suf_b = parts_b[common:]
    if prefix.endswith(_BACKEND_PREFIX_ENDS) or prefix in {"pal", "osal", "hal", "backend", "driver", "port"}:
        return True
    return len(suf_a) == 1 and len(suf_b) == 1 and suf_a[0] in _BACKEND_TOKENS and suf_b[0] in _BACKEND_TOKENS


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
