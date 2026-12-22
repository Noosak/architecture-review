"""Language-aware guards, callable scanning, CG-07, and CG-09 checks for `diff_gate_triage.py`."""

from __future__ import annotations

import re

from pathlib import Path

from _code_masker import (
    C_CTRL_KEYWORDS, C_SOURCE_EXTENSIONS, _match_delim,
    _split_top_level_commas, _split_top_level_params, _tokenize_rust_masked,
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
_DELEGATE_CTRL_KW_RE = re.compile(r"\b(?:if|else|match|for|while|loop|switch)\b")
_DELEGATE_VALID_TAILS = frozenset({"", "?", ".await", ".await?"})
_TRIVIAL_ARG_RE = re.compile(
    r"(?:&\s*(?:mut\s+)?|\*\s*)?[A-Za-z_][A-Za-z0-9_]*(?:\s*(?:\.|->|::)\s*[A-Za-z_][A-Za-z0-9_]*)*"
)


def _delegation_args_are_trivial(raw_args: str) -> bool:
    s = raw_args.strip()
    if not s:
        return True
    if s.endswith(","):
        s = s[:-1].strip()
        if not s:
            return False
    return all(_TRIVIAL_ARG_RE.fullmatch(part.strip()) for part in s.split(","))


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


def _skip_rust_angle(hdr: list[str], j: int) -> int:
    ang = 0
    while j < len(hdr):
        ang += (hdr[j] == "<") - (hdr[j] == ">"); j += 1
        if ang <= 0: break
    return j


def _classify_rust_block(hdr: list[str]) -> str:
    k, n = 0, len(hdr)
    while k < n and hdr[k] in {"pub", "unsafe", "auto", "const", "default"}:
        if hdr[k] == "pub" and k + 1 < n and hdr[k + 1] == "(":
            d = 0; k += 1
            while k < n:
                d += (hdr[k] == "(") - (hdr[k] == ")"); k += 1
                if d <= 0: break
        else:
            k += 1
    if k >= n: return "other"
    kw = hdr[k]
    if kw == "extern": return "extern" if "fn" not in hdr[k + 1 :] else "other"
    if kw in {"trait", "struct"}: return kw
    if kw != "impl": return "other"
    j = _skip_rust_angle(hdr, k + 1) if k + 1 < n and hdr[k + 1] == "<" else k + 1
    ang = par = brk = 0
    while j < n:
        t = hdr[j]
        if t in "<([": ang += t == "<"; par += t == "("; brk += t == "["
        elif t in ">)]": ang = max(0, ang - (t == ">")); par = max(0, par - (t == ")")); brk = max(0, brk - (t == "]"))
        elif ang == par == brk == 0:
            if t == "where": break
            if t == "for" and (j + 1 >= n or hdr[j + 1] != "<"): return "trait_impl"
        j += 1
    return "other"


def scan_rust_scopes(masked_lines: list[str], inline_test_lines: set[int]) -> tuple[set[int], set[int], list[list[int]]]:
    """Return `(extern_lines, trait_scope_lines, heavy_struct_pub_super_field_lines)` for Rust."""
    tokens, ext_lns, trait_lns, struct_fields, stack, hdr = _tokenize_rust_masked(masked_lines), set(), set(), [], [], []
    i, n = 0, len(tokens)
    while i < n:
        tok, ln = tokens[i]
        if ln in inline_test_lines: i += 1; continue
        if tok in {"#", "#!"} and i + 1 < n and tokens[i + 1][0] == "[":
            i = _match_delim(tokens, i + 1, "[", "]") + 1; continue
        if tok == "{":
            kind = _classify_rust_block(hdr)
            stack.append((kind, len(struct_fields) if kind == "struct" else -1))
            if kind == "struct": struct_fields.append([])
            hdr = []; i += 1; continue
        if tok in {"}", ";"}:
            if tok == "}" and stack: stack.pop()
            hdr = []; i += 1; continue
        top = stack[-1][0] if stack else ""
        if top == "extern" and tok in {"fn", "const", "static"}: ext_lns.add(ln)
        elif top in {"trait", "trait_impl"} and tok in {"fn", "const", "static"}: trait_lns.add(ln)
        elif top == "struct" and tok == "pub" and i + 2 < n and tokens[i + 1][0] == "(":
            cp = _match_delim(tokens, i + 1, "(", ")")
            inner = [t[0] for t in tokens[i + 2 : cp]]
            if (inner == ["super"] or (len(inner) >= 2 and inner[0] == "in")) and cp + 2 < n:
                nm = tokens[cp + 1][0]
                if nm != "fn" and tokens[cp + 2][0] == ":" and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", nm):
                    struct_fields[stack[-1][1]].append(ln)
        hdr.append(tok); i += 1
    return ext_lns, trait_lns, [f for f in struct_fields if len(f) >= 6]


def iter_callable_defs(
    masked_lines: list[str], inline_test_lines: set[int], suffix: str,
    rust_extern_lines: set[int] | None = None,
) -> list[tuple[str, int, int, int]]:
    """Return `(name, start_line, close_paren_line, param_count)` for callable definitions."""
    out: list[tuple[str, int, int, int]] = []
    if suffix in {".rs", ".py"}:
        ext_skip = (scan_rust_scopes(masked_lines, inline_test_lines)[0] if rust_extern_lines is None else rust_extern_lines) if suffix == ".rs" else set()
        for ln, line in enumerate(masked_lines, 1):
            if ln not in inline_test_lines and ln not in ext_skip and (m := FN_DEF_NAME_RE.match(line)):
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


def is_thin_field_delegation(
    masked_lines: list[str],
    inline_test_lines: set[int],
    suffix: str,
    fn_name: str,
    close_paren_ln: int,
) -> bool:
    """Return True when a callable body is a single-statement field delegation to `fn_name`."""
    if suffix == ".py":
        def_indent = 0
        for ln in range(close_paren_ln, max(0, close_paren_ln - 15), -1):
            if FN_DEF_NAME_RE.match(masked_lines[ln - 1]):
                line = masked_lines[ln - 1]
                def_indent = len(line) - len(line.lstrip())
                break
        stmts: list[str] = []
        for ln in range(close_paren_ln + 1, len(masked_lines) + 1):
            if ln in inline_test_lines:
                continue
            raw = masked_lines[ln - 1]
            s = raw.strip()
            if not s:
                continue
            if (len(raw) - len(raw.lstrip())) <= def_indent:
                break
            stmts.append(s)
            if len(stmts) >= 2:
                return False
        if len(stmts) != 1 or ";" in stmts[0] or _DELEGATE_CTRL_KW_RE.search(stmts[0]):
            return False
        py_re = re.compile(rf"^(?:return\s+)?self\.[A-Za-z_][A-Za-z0-9_.]*\.{re.escape(fn_name)}\s*\(")
        m_py = py_re.match(stmts[0])
        if not m_py:
            return False
        end_py = _skip_balanced(stmts[0], m_py.end() - 1, "(", ")")
        return (
            end_py != -1
            and not stmts[0][end_py:].strip()
            and _delegation_args_are_trivial(stmts[0][m_py.end() : end_py - 1])
        )

    if suffix != ".rs" and suffix not in C_SOURCE_EXTENSIONS:
        return False

    depth = 0
    started = False
    chunks: list[str] = []
    seen = 0
    ln = close_paren_ln
    while ln <= len(masked_lines) and seen < 6:
        if ln in inline_test_lines:
            ln += 1
            continue
        seen += 1
        for ch in masked_lines[ln - 1]:
            if not started:
                if ch == "{":
                    started = True
                    depth = 1
                continue
            if ch == "{":
                depth += 1
                chunks.append(ch)
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    inner = "".join(chunks).strip()
                    if inner.endswith(";"):
                        inner = inner[:-1].strip()
                    if not inner or ";" in inner or _DELEGATE_CTRL_KW_RE.search(inner):
                        return False
                    pat = re.compile(
                        r"^(?:return\s+)?(?:self|this)\s*(?:\.|->)\s*[A-Za-z_][A-Za-z0-9_]*"
                        r"(?:\s*\(\s*\))?(?:\s*(?:\.|->)\s*[A-Za-z_][A-Za-z0-9_]*(?:\s*\(\s*\))?)*"
                        rf"\s*(?:\.|->)\s*{re.escape(fn_name)}\s*\("
                    )
                    m = pat.match(inner)
                    if not m:
                        return False
                    end = _skip_balanced(inner, m.end() - 1, "(", ")")
                    return (
                        end != -1
                        and inner[end:].strip() in _DELEGATE_VALID_TAILS
                        and _delegation_args_are_trivial(inner[m.end() : end - 1])
                    )
                chunks.append(ch)
            else:
                chunks.append(ch)
        if started:
            chunks.append(" ")
        ln += 1
    return False
