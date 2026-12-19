"""Comment/string masker and inline test-block classifier for `diff_gate_triage.py`."""

from __future__ import annotations

import re
from pathlib import Path

C_STYLE_EXTENSIONS = {
    ".rs", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".go",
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
        or stem.startswith("test_")
        or stem.endswith("_test")
        or stem.endswith("_tests")
    )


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
