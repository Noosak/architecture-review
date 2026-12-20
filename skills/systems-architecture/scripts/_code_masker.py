"""Comment/string masker and inline test-block classifier for `diff_gate_triage.py`."""

from __future__ import annotations

import re
from pathlib import Path

C_STYLE_EXTENSIONS = {
    ".rs", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx", ".go",
    ".ts", ".tsx", ".js", ".jsx", ".java", ".kt", ".swift", ".zig",
}
RUST_TOK_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|#!|#|\[|\]|\(|\)|\{|\}|;|,|::|.")


def is_test_path(rel: str) -> bool:
    low_parts = [p.lower() for p in Path(rel).parts]
    stem = Path(rel).stem.lower()
    return (
        "tests" in low_parts
        or "test" in low_parts
        or "examples" in low_parts
        or stem in {"test", "tests"}
        or stem.startswith("test_")
        or stem.endswith("_test")
        or stem.endswith("_tests")
        or stem.endswith("_test_support")
    )


def _is_cpp_digit_sep(text: str, i: int) -> bool:
    if i <= 0 or i + 1 >= len(text) or not (text[i - 1].isalnum() and text[i + 1].isalnum()):
        return False
    j = i - 1
    while j >= 0 and (text[j].isalnum() or text[j] in "_'"):
        j -= 1
    return text[j + 1].isdigit()


def _mask_c_style_text(text: str, is_rust: bool) -> str:
    """Replace comment and string-literal interiors with spaces while keeping newlines."""
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            out.append("  ")
            i += 2
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        if is_rust and (ch == "r" or (ch == "b" and nxt == "r")):
            prev = text[i - 1] if i > 0 else ""
            if not (prev.isalnum() or prev == "_"):
                j = i + (2 if ch == "b" else 1)
                hashes = 0
                while j < n and text[j] == "#":
                    hashes += 1
                    j += 1
                if j < n and text[j] == '"':
                    out.append(text[i : j + 1])
                    i = j + 1
                    closer = '"' + ("#" * hashes)
                    while i < n:
                        if text.startswith(closer, i):
                            out.append(closer)
                            i += len(closer)
                            break
                        out.append("\n" if text[i] == "\n" else " ")
                        i += 1
                    continue
        if not is_rust and ch == "R" and nxt == '"':
            j = i - 1
            while j >= 0 and (text[j].isalnum() or text[j] == "_"):
                j -= 1
            if text[j + 1 : i + 1] in {"R", "u8R", "uR", "UR", "LR"}:
                p_pos = text.find("(", i + 2)
                delim = text[i + 2 : p_pos] if p_pos != -1 else ""
                if p_pos != -1 and len(delim) <= 16 and not any(c in "()\\ \t\r\n\v\f" for c in delim):
                    out.append(text[i : p_pos + 1]); i = p_pos + 1; closer = ")" + delim + '"'
                    while i < n:
                        if text.startswith(closer, i):
                            out.append(closer); i += len(closer); break
                        out.append("\n" if text[i] == "\n" else " "); i += 1
                    continue
        if ch == '"':
            out.append('"')
            i += 1
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    out.append("\n" if text[i + 1] == "\n" else "  ")
                    i += 2
                    continue
                if c == '"':
                    out.append('"')
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue
        if ch == "'":
            if is_rust:
                if i + 2 < n and text[i + 1] != "\\" and text[i + 2] == "'":
                    out.append("' '")
                    i += 3
                    continue
                if i + 3 < n and text[i + 1] == "\\" and text[i + 3] == "'":
                    out.append("'  '")
                    i += 4
                    continue
                # Preserve Rust lifetimes such as `'a` or `'static`.
                out.append("'")
                i += 1
                continue
            if _is_cpp_digit_sep(text, i):
                out.append("'"); i += 1; continue
            out.append("'")
            i += 1
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                if c == "'":
                    out.append("'")
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue
        if ch == "`" and not is_rust:
            out.append("`")
            i += 1
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                if c == "`":
                    out.append("`")
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _mask_hash_script_text(text: str) -> str:
    """Replace `#` comments and Python/shell string interiors with spaces."""
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch == "#":
            out.append(" ")
            i += 1
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if text.startswith('"""', i) or text.startswith("'''", i):
            quote = text[i : i + 3]
            out.append(quote)
            i += 3
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    out.append("\n" if text[i + 1] == "\n" else "  ")
                    i += 2
                    continue
                if text.startswith(quote, i):
                    out.append(quote)
                    i += 3
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        if ch in {'"', "'"}:
            quote = ch
            out.append(quote)
            i += 1
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    out.append("\n" if text[i + 1] == "\n" else "  ")
                    i += 2
                    continue
                if c == quote:
                    out.append(quote)
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _mask_powershell_text(text: str) -> str:
    """Replace PowerShell `<#..#>`, `#..` comments and string interiors with spaces."""
    out: list[str] = []
    n, i = len(text), 0
    while i < n:
        ch, nxt = text[i], text[i + 1] if i + 1 < n else ""
        if ch == "<" and nxt == "#":
            out.append("  "); i += 2
            while i < n:
                if text[i] == "#" and i + 1 < n and text[i + 1] == ">":
                    out.append("  "); i += 2; break
                out.append("\n" if text[i] == "\n" else " "); i += 1
            continue
        if ch == "#":
            while i < n and text[i] != "\n":
                out.append(" "); i += 1
            continue
        if ch in {'"', "'"}:
            q = ch; out.append(q); i += 1
            while i < n:
                c = text[i]
                if q == '"' and c == "`" and i + 1 < n:
                    out.append("\n" if text[i + 1] == "\n" else "  "); i += 2; continue
                if q == "'" and c == "'" and i + 1 < n and text[i + 1] == "'":
                    out.append("  "); i += 2; continue
                if c == q:
                    out.append(q); i += 1; break
                out.append("\n" if c == "\n" else " "); i += 1
            continue
        out.append(ch); i += 1
    return "".join(out)


def _tokenize_rust_masked(masked_lines: list[str]) -> list[tuple[str, int]]:
    tokens: list[tuple[str, int]] = []
    for lineno, line in enumerate(masked_lines, 1):
        for m in RUST_TOK_RE.finditer(line):
            tok = m.group(0)
            if not tok.isspace():
                tokens.append((tok, lineno))
    return tokens


def _match_delim(tokens: list[tuple[str, int]], start: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    for idx in range(start, len(tokens)):
        tok = tokens[idx][0]
        if tok == open_ch:
            depth += 1
        elif tok == close_ch:
            depth -= 1
            if depth == 0:
                return idx
    return len(tokens) - 1


def _split_top_level_commas(expr: list[str]) -> list[list[str]]:
    parts: list[list[str]] = []
    cur: list[str] = []
    depth = 0
    for tok in expr:
        if tok == "(":
            depth += 1
            cur.append(tok)
        elif tok == ")":
            depth = max(0, depth - 1)
            cur.append(tok)
        elif tok == "," and depth == 0:
            if cur:
                parts.append(cur)
                cur = []
        else:
            cur.append(tok)
    if cur:
        parts.append(cur)
    return parts


def _cfg_is_strictly_test_only(expr: list[str]) -> bool:
    """Return True iff cfg predicate implies `test` unconditionally (excludes `any(test, ...)`)."""
    if not expr:
        return False
    if len(expr) == 1:
        return expr[0] == "test"
    if len(expr) >= 3 and expr[1] == "(" and expr[-1] == ")":
        op = expr[0]
        args = _split_top_level_commas(expr[2:-1])
        if op == "all":
            return any(_cfg_is_strictly_test_only(a) for a in args)
        if op == "any":
            return bool(args) and all(_cfg_is_strictly_test_only(a) for a in args)
        return False
    return False


def _attr_is_strictly_test_only(attr_tokens: list[str]) -> bool:
    if attr_tokens == ["test"]:
        return True
    if (
        len(attr_tokens) >= 4
        and attr_tokens[0] == "cfg"
        and attr_tokens[1] == "("
        and attr_tokens[-1] == ")"
    ):
        return _cfg_is_strictly_test_only(attr_tokens[2:-1])
    return False


def _skip_rust_item_end(tokens: list[tuple[str, int]], start: int) -> int:
    n = len(tokens)
    i = start
    brace_depth = 0
    paren_depth = 0
    bracket_depth = 0
    saw_brace = False
    while i < n:
        tok = tokens[i][0]
        if tok == "{":
            brace_depth += 1
            saw_brace = True
        elif tok == "}":
            if brace_depth > 0:
                brace_depth -= 1
                if saw_brace and brace_depth == 0:
                    return i
            else:
                return max(start, i - 1)
        elif tok == "(":
            paren_depth += 1
        elif tok == ")":
            paren_depth = max(0, paren_depth - 1)
        elif tok == "[":
            bracket_depth += 1
        elif tok == "]":
            bracket_depth = max(0, bracket_depth - 1)
        elif tok == ";" and brace_depth == 0 and paren_depth == 0 and bracket_depth == 0:
            return i
        i += 1
    return n - 1


def _find_rust_inline_test_lines(masked_lines: list[str]) -> set[int]:
    tokens = _tokenize_rust_masked(masked_lines)
    test_lines: set[int] = set()
    brace_stack: list[int] = []
    n = len(tokens)
    i = 0
    while i < n:
        tok, lineno = tokens[i]
        if tok == "#!" and i + 1 < n and tokens[i + 1][0] == "[":
            close_idx = _match_delim(tokens, i + 1, "[", "]")
            inner = [t[0] for t in tokens[i + 2 : close_idx]]
            if _attr_is_strictly_test_only(inner):
                if not brace_stack:
                    test_lines.update(range(1, len(masked_lines) + 1))
                    return test_lines
                open_idx = brace_stack.pop()
                block_close = _match_delim(tokens, open_idx, "{", "}")
                start_ln = tokens[open_idx][1]
                end_ln = tokens[block_close][1]
                test_lines.update(range(start_ln, end_ln + 1))
                i = block_close + 1
                continue
            i = close_idx + 1
            continue
        if tok == "#" and i + 1 < n and tokens[i + 1][0] == "[":
            close_idx = _match_delim(tokens, i + 1, "[", "]")
            inner = [t[0] for t in tokens[i + 2 : close_idx]]
            if _attr_is_strictly_test_only(inner):
                end_idx = _skip_rust_item_end(tokens, close_idx + 1)
                end_ln = tokens[end_idx][1] if end_idx < n else len(masked_lines)
                test_lines.update(range(lineno, end_ln + 1))
                i = end_idx + 1
                continue
            i = close_idx + 1
            continue
        if tok == "{":
            brace_stack.append(i)
        elif tok == "}" and brace_stack:
            brace_stack.pop()
        i += 1
    return test_lines


def classify_and_mask_lines(rel: str, lines: list[str]) -> tuple[list[str], set[int]]:
    """Mask comment/string interiors and return 1-based inline test-only line numbers."""
    suffix = Path(rel).suffix.lower()
    raw_text = "\n".join(lines)
    if suffix in C_STYLE_EXTENSIONS:
        masked_text = _mask_c_style_text(raw_text, is_rust=(suffix == ".rs"))
    elif suffix == ".ps1":
        masked_text = _mask_powershell_text(raw_text)
    elif suffix in {".py", ".sh"}:
        masked_text = _mask_hash_script_text(raw_text)
    else:
        masked_text = raw_text
    masked_lines = masked_text.split("\n")
    if len(masked_lines) < len(lines):
        masked_lines.extend([""] * (len(lines) - len(masked_lines)))
    inline_test_lines: set[int] = set()
    if suffix == ".rs" and not is_test_path(rel):
        inline_test_lines = _find_rust_inline_test_lines(masked_lines)
    return masked_lines, inline_test_lines


C_SOURCE_EXTENSIONS = {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx"}
FN_DEF_START_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:fn|def)\s+[A-Za-z_][A-Za-z0-9_]*"
)
C_FN_CANDIDATE_RE = re.compile(
    r"^(?:(?:static|inline|extern|const|volatile|virtual|constexpr)\s+)*"
    r"[A-Za-z_][A-Za-z0-9_\s\*&<>:]*?\b([A-Za-z_][A-Za-z0-9_]*)\s*\("
)
C_TAG_DEF_RE = re.compile(r"^\s*(?:typedef\s+)?(?:struct|enum)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\{")
C_CTRL_KEYWORDS = {
    "if", "for", "while", "switch", "return", "sizeof", "alignof",
    "_Static_assert", "static_assert", "typeof", "catch", "else", "do",
}
C_VOID_CALL_DISCARD_RE = re.compile(r"^\s*\(\s*void\s*\)\s*[A-Za-z_][A-Za-z0-9_]*\s*\(")
C_HEAP_ALLOC_RE = re.compile(
    r"\b(?:malloc|calloc|realloc|aligned_alloc|pvPortMalloc|heap_caps_[A-Za-z0-9_]*alloc)\s*\("
)
ASYNC_THREAD_ABORT_RE = re.compile(
    r"\b(?:k_thread_abort|pthread_cancel|TerminateThread)\s*\(|\bvTaskDelete\s*\(\s*(?!NULL\b|0\b)[^)]+\)"
)
PURE_ASSERT_CALLS = {"sizeof", "offsetof", "alignof", "memcmp", "strcmp", "strncmp", "strlen"}


def assert_has_side_effect_call(masked_line: str) -> bool:
    """Return True when C/C++ `assert(...)` invokes a non-pure callable."""
    pos = 0
    while True:
        m = re.search(r"\bassert\s*\(", masked_line[pos:])
        if not m:
            return False
        start = pos + m.end()
        depth = 1
        i = start
        while i < len(masked_line) and depth > 0:
            if masked_line[i] == "(":
                depth += 1
            elif masked_line[i] == ")":
                depth -= 1
            i += 1
        if depth != 0:
            return False
        body = masked_line[start : i - 1]
        for cm in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", body):
            if cm.group(1) not in PURE_ASSERT_CALLS:
                return True
        pos = i


def _split_top_level_params(raw_params: str) -> list[str]:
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
    return parts


def _count_fn_params_rust_py(masked_lines: list[str], inline_test_lines: set[int], start_lineno: int) -> int:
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
    end_params = -1
    for i in range(pos, len(sig)):
        if sig[i] == "(":
            paren += 1
        elif sig[i] == ")":
            paren -= 1
            if paren == 0:
                end_params = i
                break
    if end_params < 0:
        return 0
    count = 0
    for part in _split_top_level_params(sig[pos + 1 : end_params]):
        tok = re.sub(r"\s+", " ", part).strip()
        if not tok or tok in {"self", "&self", "&mut self", "mut self", "cls"} or tok.startswith("self:"):
            continue
        count += 1
    return count


def _count_c_def_params(masked_lines: list[str], inline_test_lines: set[int], start_lineno: int) -> int:
    first = masked_lines[start_lineno - 1]
    if not first or first[0].isspace() or first.lstrip().startswith("#"):
        return 0
    m = C_FN_CANDIDATE_RE.match(first)
    if not m or m.group(1) in C_CTRL_KEYWORDS:
        return 0
    if "=" in first[: m.end()]:
        return 0
    sig = " ".join(
        masked_lines[ln - 1]
        for ln in range(start_lineno, min(len(masked_lines), start_lineno + 20) + 1)
        if ln not in inline_test_lines
    )
    open_pos = m.end() - 1
    depth = 0
    end_params = -1
    for i in range(open_pos, len(sig)):
        if sig[i] == "(":
            depth += 1
        elif sig[i] == ")":
            depth -= 1
            if depth == 0:
                end_params = i
                break
    if end_params < 0:
        return 0
    after = sig[end_params + 1 :].lstrip()
    # Require function body `{` (skip prototypes ending in `;` and macros/exprs).
    after_qual = re.sub(r"^(?:const|noexcept|override|final|\s)+", "", after)
    if not after_qual.startswith("{"):
        return 0
    raw_params = sig[open_pos + 1 : end_params].strip()
    if not raw_params or raw_params == "void":
        return 0
    return sum(1 for p in _split_top_level_params(raw_params) if p and p != "void")


def extract_c_def_symbol(
    masked_lines: list[str],
    inline_test_lines: set[int],
    start_lineno: int,
) -> str | None:
    """Extract a C/C++ struct/enum tag or callable definition name (skips prototypes)."""
    if start_lineno < 1 or start_lineno > len(masked_lines) or start_lineno in inline_test_lines:
        return None
    first = masked_lines[start_lineno - 1]
    m_tag = C_TAG_DEF_RE.match(first)
    if m_tag:
        return m_tag.group(1)
    if not first or first[0].isspace() or first.lstrip().startswith("#"):
        return None
    m = C_FN_CANDIDATE_RE.match(first)
    if not m or m.group(1) in C_CTRL_KEYWORDS or "=" in first[: m.end()]:
        return None
    sig = " ".join(
        masked_lines[ln - 1]
        for ln in range(start_lineno, min(len(masked_lines), start_lineno + 20) + 1)
        if ln not in inline_test_lines
    )
    open_pos = m.end() - 1
    depth = 0
    end_params = -1
    for i in range(open_pos, len(sig)):
        if sig[i] == "(":
            depth += 1
        elif sig[i] == ")":
            depth -= 1
            if depth == 0:
                end_params = i
                break
    if end_params < 0:
        return None
    after_qual = re.sub(r"^(?:const|noexcept|override|final|\s)+", "", sig[end_params + 1 :].lstrip())
    if not after_qual.startswith("{"):
        return None
    return m.group(1)


def count_callable_params(
    masked_lines: list[str],
    inline_test_lines: set[int],
    start_lineno: int,
    suffix: str,
) -> int:
    """Count parameters on Rust/Python `fn`/`def` or C/C++ callable definitions."""
    if suffix in {".rs", ".py"}:
        return _count_fn_params_rust_py(masked_lines, inline_test_lines, start_lineno)
    if suffix in C_SOURCE_EXTENSIONS:
        return _count_c_def_params(masked_lines, inline_test_lines, start_lineno)
    return 0
