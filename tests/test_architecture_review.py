#!/usr/bin/env python3
"""Self-tests for architecture-review rules, checklist coverage, diff triage, and logging scripts."""

from __future__ import annotations

import concurrent.futures
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LOG_PY = REPO_ROOT / "skills" / "show-me-your-work" / "scripts" / "log.py"
LOG_SH = REPO_ROOT / "skills" / "show-me-your-work" / "scripts" / "log.sh"
CANONICAL_TRIAGE_PY = REPO_ROOT / "skills" / "systems-architecture" / "scripts" / "diff_gate_triage.py"
WRAPPER_TRIAGE_PY = REPO_ROOT / "scripts" / "diff_gate_triage.py"
AGENTS_MD = REPO_ROOT / "rules" / "AGENTS.md"
INTERROGATE_MD = REPO_ROOT / "skills" / "interrogate" / "SKILL.md"
CHECKLIST_MD = REPO_ROOT / "skills" / "systems-architecture" / "references" / "completion-gate-checklist.md"


def _load_log_module():
    spec = importlib.util.spec_from_file_location("show_me_your_work_log", LOG_PY)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _find_long_prose_lines(text: str, max_chars: int = 360) -> list[tuple[int, int]]:
    shared_dir = REPO_ROOT.parent / "scripts"
    if (shared_dir / "_plugin_verifier.py").is_file():
        if str(shared_dir) not in sys.path:
            sys.path.insert(0, str(shared_dir))
        import _plugin_verifier  # noqa: E402

        return _plugin_verifier.find_long_prose_lines(text, max_chars=max_chars)
    offset = 0
    body = text
    if text.startswith("---\n"):
        end_fm = text.find("\n---\n", 4)
        if end_fm != -1:
            offset = text[: end_fm + 5].count("\n")
            body = text[end_fm + 5 :]
    hits: list[tuple[int, int]] = []
    in_fence = False
    for idx, line in enumerate(body.splitlines(), 1):
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith("|"):
            continue
        if len(line) >= max_chars:
            hits.append((offset + idx, len(line)))
    return hits


class ArchitectureReviewSelfTest(unittest.TestCase):
    def test_rules_and_checklist_structure(self) -> None:
        agents_text = AGENTS_MD.read_text(encoding="utf-8")
        agents_bytes = len(agents_text.encode("utf-8"))
        self.assertLess(agents_bytes, 4500, f"always_on AGENTS.md too bloated: {agents_bytes} bytes")
        max_line = max((len(line) for line in agents_text.splitlines()), default=0)
        self.assertLess(max_line, 320, f"AGENTS.md line too long (attention dilution): {max_line} chars")
        for expected in (
            "completion-gate-checklist.md",
            "Plan-Handoff Gate Survivability",
            "Ban Lazy Plan Pointers",
            "diff_gate_triage.py",
            "Mandatory Gate Receipt",
            "overrides **conflicting clauses only**",
            "`IF`",
            "`MUST`",
        ):
            self.assertIn(expected, agents_text)
        self.assertNotIn("python scripts/diff_gate_triage.py", agents_text)

        interrogate_text = INTERROGATE_MD.read_text(encoding="utf-8")
        self.assertNotIn('Model: "flash"', interrogate_text)

        checklist_text = CHECKLIST_MD.read_text(encoding="utf-8")
        for idx in range(1, 19):
            cg_id = f"CG-{idx:02d}"
            self.assertIn(cg_id, checklist_text, f"missing canonical gate item {cg_id}")
        self.assertIn("Mandatory Gate Receipt Template", checklist_text)

    def test_repo_budgets_and_lf_hygiene(self) -> None:
        self.assertTrue((REPO_ROOT / "CONTRIBUTING.md").is_file())
        hook_path = REPO_ROOT / ".githooks" / "pre-commit"
        self.assertTrue(hook_path.is_file())
        self.assertNotIn(b"\r\n", hook_path.read_bytes())
        verify_py = REPO_ROOT / "scripts" / "verify_plugin.py"
        self.assertTrue(verify_py.is_file())
        self.assertNotIn(b"\r\n", verify_py.read_bytes())
        self.assertTrue(CANONICAL_TRIAGE_PY.is_file())
        self.assertNotIn(b"\r\n", CANONICAL_TRIAGE_PY.read_bytes())

        for p in sorted(REPO_ROOT.rglob("*")):
            if not p.is_file() or ".git" in p.parts or "__pycache__" in p.parts:
                continue
            rel = p.relative_to(REPO_ROOT).as_posix()
            if p.suffix.lower() in {".md", ".py", ".sh", ".json", ".toml", ".tsv"}:
                self.assertNotIn(b"\r\n", p.read_bytes(), f"CRLF line endings found in {rel}")
            if p.suffix.lower() == ".md":
                md_text = p.read_text(encoding="utf-8")
                for lineno, line in enumerate(md_text.splitlines(), 1):
                    self.assertLess(len(line), 650, f"Markdown line >= 650 chars: {rel}:{lineno}")
                self.assertEqual(
                    _find_long_prose_lines(md_text),
                    [],
                    f"Markdown prose line >= 360 chars in {rel}",
                )
            elif p.suffix.lower() == ".py":
                line_count = len(p.read_text(encoding="utf-8").splitlines())
                self.assertLess(line_count, 1200, f"Python file >= 1200 lines: {rel}")

        scripts_dir = REPO_ROOT / "skills" / "systems-architecture" / "scripts"
        lang_lines = len((scripts_dir / "_triage_lang_checks.py").read_text(encoding="utf-8").splitlines())
        script_lines = len((scripts_dir / "_triage_script_checks.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(lang_lines, 600, f"_triage_lang_checks.py >= 600 lines: {lang_lines}")
        self.assertLess(script_lines, 500, f"_triage_script_checks.py >= 500 lines: {script_lines}")

    def test_log_sh_has_strict_lf_line_endings(self) -> None:
        raw = LOG_SH.read_bytes()
        self.assertNotIn(b"\r\n", raw, "log.sh must use strict LF line endings")
        text = raw.decode("utf-8")
        self.assertIn("|'*", text)

    def test_clean_cell_neutralizes_formula_and_leading_whitespace(self) -> None:
        mod = _load_log_module()
        self.assertEqual(mod.clean_cell("normal\tcell\r\nline"), "normal cell  line")
        for payload in (
            "=cmd|'/C calc'!A0",
            " =SUM(A1:A2)",
            "\t=cmd",
            "  +1+2",
            "\r\n-10",
            " @SUM(1,2)",
            " |whoami",
        ):
            cleaned = mod.clean_cell(payload)
            self.assertTrue(
                cleaned.startswith("'"),
                f"expected formula prefix quote for {payload!r}, got {cleaned!r}",
            )
            self.assertNotIn("\t", cleaned)
            self.assertNotIn("\n", cleaned)
            self.assertNotIn("\r", cleaned)

    def test_log_py_concurrent_append_atomic_and_single_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tsv_path = Path(tmp) / "concurrent.tsv"
            worker_count = 16

            def _run_one(idx: int) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [
                        sys.executable,
                        str(LOG_PY),
                        str(tsv_path),
                        f"phase-{idx}",
                        f" =decision-{idx}",
                        f"why\t{idx}",
                        f"evidence_{idx}:10",
                        "PASS",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=False,
                )

            with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as pool:
                procs = list(pool.map(_run_one, range(worker_count)))

            for p in procs:
                self.assertEqual(p.returncode, 0, p.stderr)

            raw = tsv_path.read_bytes()
            self.assertNotIn(b"\r\n", raw)
            lines = raw.decode("utf-8").splitlines()
            self.assertEqual(len(lines), worker_count + 1)
            self.assertEqual(lines[0], "ts\tphase\tdecision\twhy\tevidence\tresult")
            seen_phases: set[str] = set()
            for row in lines[1:]:
                cols = row.split("\t")
                self.assertEqual(len(cols), 6, f"corrupted TSV row: {row!r}")
                self.assertRegex(cols[0], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
                self.assertTrue(cols[2].startswith("' =decision-"))
                seen_phases.add(cols[1])
            self.assertEqual(seen_phases, {f"phase-{i}" for i in range(worker_count)})

    def test_diff_gate_triage_detects_high_risk_diff_signals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for cmd in (
                ["git", "-C", str(repo), "init"],
                ["git", "-C", str(repo), "config", "user.name", "Test User"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            (repo / "Cargo.toml").write_text("[package]\nname = \"demo\"\nversion = \"0.1.0\"\n", encoding="utf-8")
            (repo / "tools").mkdir()
            (repo / "tools" / "build.sh").write_text("#!/bin/sh\necho baseline\n", encoding="utf-8")
            (repo / "src").mkdir()
            (repo / "src" / "old.rs").write_text("pub fn decode_frame_header() {}\n", encoding="utf-8")
            (repo / "ARCHITECTURE.md").write_text("# Demo\n", encoding="utf-8")

            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "baseline"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            # Apply multi-category risky modifications + new untracked file.
            (repo / "Cargo.toml").write_text("[package]\nname = \"demo\"\nversion = \"0.2.0\"\n", encoding="utf-8")
            (repo / "tools" / "build.sh").write_text("#!/bin/sh\necho updated\n", encoding="utf-8")
            cfg_line = "#[" + 'cfg(feature = "diag-mode")]'
            err_line = "    assert!(res." + "is_err());"
            unwrap_line = "    let _val = val." + "unwrap();"
            swallow_line = "    let _" + " = send_reply();"
            wall_line = "    let _ts = std::time::System" + "Time::now();"
            sleep_line = "    std::thread::" + "sleep(dur);"
            (repo / "src" / "common_helpers.rs").write_text(
                "\n".join(
                    [
                        cfg_line,
                        "pub fn decode_frame_header() {}",
                        "pub fn bad_impl(val: Option<u8>) {",
                        unwrap_line,
                        swallow_line,
                        wall_line,
                        sleep_line,
                        "}",
                        err_line,
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            proc_canon = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo), "--json"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            proc_wrap = subprocess.run(
                [sys.executable, "-B", str(WRAPPER_TRIAGE_PY), "--repo", str(repo), "--json"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(proc_canon.stdout, proc_wrap.stdout)

            data = json.loads(proc_canon.stdout)
            gates = data["triggered_gates"]
            for expected_gate in ("CG-01", "CG-02", "CG-03", "CG-09", "CG-11", "CG-15", "CG-16", "CG-17", "CG-18"):
                self.assertIn(expected_gate, gates, f"missing {expected_gate} in {gates}")

            cg02_ev = " ".join(item["evidence"] for item in gates["CG-02"])
            self.assertIn("src/common_helpers.rs", cg02_ev)
            self.assertIn("src/old.rs", cg02_ev)

            cg09_text = " ".join(item["reason"] for item in gates["CG-09"])
            self.assertIn("Silent result/exception discard", cg09_text)
            cg11_text = " ".join(item["reason"] for item in gates["CG-11"])
            self.assertIn("Wall-clock API added", cg11_text)
            cg18_text = " ".join(item["reason"] for item in gates["CG-18"])
            self.assertIn("Fixed sleep call added", cg18_text)

            proc_human = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo)],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertIn("Mandatory Gate Receipt", proc_human.stdout)
            self.assertIn("Pass Criteria (all triggered gates MUST satisfy before PASS):", proc_human.stdout)

    def test_diff_gate_triage_strips_inline_cfg_test_and_string_literals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for cmd in (
                ["git", "-C", str(repo), "init"],
                ["git", "-C", str(repo), "config", "user.name", "Test User"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            (repo / "src").mkdir()
            (repo / "tools").mkdir()
            cfg_lit = "#[" + 'cfg(feature = "x")]'
            (repo / "tools" / "lexer.py").write_text(
                f'DOC = """{cfg_lit}"""\nPATTERN = "{cfg_lit}"\n',
                encoding="utf-8",
            )
            unwrap_call = "x." + "unwrap()"
            prod_lines = [f"pub fn f_{idx}() {{}}" for idx in range(320)]
            prod_lines.append("#[cfg(any(test, feature = \"sim\"))]")
            prod_lines.append(f"pub fn disjunctive(x: Option<u8>) -> u8 {{ {unwrap_call} }}")
            test_lines = ["#[cfg(test)]", "mod tests {"]
            test_lines.extend([f"    #[test] fn t_{idx}() {{ let x = Some(1); let _v = {unwrap_call}; }}" for idx in range(500)])
            test_lines.append("}")
            (repo / "src" / "engine.rs").write_text("\n".join([*prod_lines, *test_lines]) + "\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo), "--json"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            gates = json.loads(proc.stdout)["triggered_gates"]
            self.assertIn("CG-01", gates)
            cg01_ev = " ".join(i["evidence"] for i in gates["CG-01"])
            cg01_reason = " ".join(i["reason"] for i in gates["CG-01"])
            self.assertIn("total=", cg01_ev)
            self.assertIn("prod=", cg01_ev)
            self.assertIn("inline_test=", cg01_ev)
            self.assertIn(
                "move #[cfg(test)] to a dedicated test file — do NOT split the cohesive production module",
                cg01_reason,
            )

            # Python docstring/string literals must not trigger CG-03.
            cg03_ev = " ".join(i["evidence"] for i in gates.get("CG-03", []))
            self.assertNotIn("tools/lexer.py", cg03_ev)

            # Inline #[cfg(test)] unwraps must be excluded; disjunctive any(test, feature) must trigger CG-09.
            cg09_ev = [i["evidence"] for i in gates.get("CG-09", [])]
            self.assertEqual(len(cg09_ev), 1, f"expected only disjunctive prod unwrap, got {cg09_ev}")
            self.assertTrue(cg09_ev[0].startswith("src/engine.rs:322"))

    def test_diff_gate_triage_detects_cg10_and_cg13_scaling_io_and_timeout_hazards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for cmd in (
                ["git", "-C", str(repo), "init"],
                ["git", "-C", str(repo), "config", "user.name", "Test User"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            (repo / "src").mkdir()
            (repo / "src" / "mux_node.rs").write_text(
                "\n".join(
                    [
                        "use std::net::TcpStream;",
                        "use std::io::{Read, Write};",
                        "use std::time::Duration;",
                        "pub fn run(mut stream: TcpStream, rx_timeout: Duration, payload_len: usize) {",
                        "    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));",
                        "    let clamped = rx_timeout.min(Duration::from_millis(100));",
                        "    let _ = stream.set_read_timeout(Some(clamped));",
                        "    let _buf = vec![0u8; payload_len];",
                        "    let mut hdr = [0u8; 8];",
                        "    let _ = stream.read_exact(&mut hdr);",
                        "    let _ = stream.write_all(&hdr);",
                        "    let _h = std::thread::Builder::new().spawn(|| {});",
                        "}",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo)],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            out = proc.stdout
            self.assertIn("[CG-10] Thread spawn in production path", out)
            self.assertIn("[CG-10] Dynamic buffer allocation in production path", out)
            self.assertIn("[CG-10] Unbuffered stream read/write on socket path", out)
            self.assertIn("[CG-13] Short-timeout wakeup (<=250ms)", out)
            self.assertIn("[CG-13] Asymmetric or hardcoded write_timeout vs read_timeout", out)
            self.assertIn("Pass Criteria (all triggered gates MUST satisfy before PASS):", out)

    def test_diff_gate_triage_detects_cross_file_unbuffered_io_and_shallow_fragmentation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for cmd in (
                ["git", "-C", str(repo), "init"],
                ["git", "-C", str(repo), "config", "user.name", "Test User"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            (repo / "src" / "session").mkdir(parents=True)
            (repo / "src" / "codec").mkdir(parents=True)
            (repo / "src" / "session" / "mod.rs").write_text("mod driver;\nmod state;\nmod tiny_waker;\nmod extra;\n", encoding="utf-8")
            (repo / "src" / "session" / "driver.rs").write_text(
                "\n".join(
                    [
                        "use std::net::TcpStream;",
                        "pub fn run(mut stream: TcpStream) {",
                        "    let _ = stream.set_nodelay(true);",
                        "    let _ = crate::codec::read_frame(&mut stream);",
                        "}",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            (repo / "src" / "session" / "state.rs").write_text(
                "\n".join(
                    [
                        "pub(super) struct SharedState {",
                        "    pub(super) f1: u32,",
                        "    pub(super) f2: u32,",
                        "    pub(super) f3: u32,",
                        "    pub(super) f4: u32,",
                        "    pub(super) f5: u32,",
                        "    pub(super) f6: u32,",
                        "}",
                        "pub(super) fn step(",
                        "    _a: u32, _b: u32, _c: u32, _d: u32,",
                        "    _e: u32, _f: u32, _g: u32, _h: u32,",
                        ") {}",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            (repo / "src" / "session" / "tiny_waker.rs").write_text(
                "pub(super) struct Waker;\n" * 10,
                encoding="utf-8",
            )
            (repo / "src" / "session" / "extra.rs").write_text(
                "\n".join(
                    [
                        "#[allow(clippy::too_many_arguments)]",
                        "pub(super) fn helper(_a: u8, _b: u8, _c: u8, _d: u8, _e: u8, _f: u8, _g: u8, _h: u8) {}",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            (repo / "src" / "codec" / "frame_reader.rs").write_text(
                "\n".join(
                    [
                        "use std::io::{self, Read};",
                        "pub fn read_frame<R: Read>(reader: &mut R) -> io::Result<()> {",
                        "    let mut hdr = [0u8; 8];",
                        "    reader.read_exact(&mut hdr)?;",
                        "    let mut body = [0u8; 16];",
                        "    reader.read_exact(&mut body)?;",
                        "    Ok(())",
                        "}",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            proc = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo), "--json"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            gates = json.loads(proc.stdout)["triggered_gates"]
            cg10_hits = gates.get("CG-10", [])
            self.assertTrue(
                any("src/session/driver.rs" in h["evidence"] for h in cg10_hits),
                f"expected CG-10 on unbuffered socket owner: {cg10_hits}",
            )
            self.assertTrue(
                any(
                    "src/codec/frame_reader.rs" in h["evidence"] and "BufRead" in h["reason"]
                    for h in cg10_hits
                ),
                f"expected CG-10 multi-read Read parser without BufRead: {cg10_hits}",
            )
            cg01_hits = gates.get("CG-01", [])
            self.assertTrue(
                any("pub(super)" in h["reason"] and "src/session/state.rs" in h["evidence"] for h in cg01_hits),
                f"expected CG-01 pub(super) sprawl: {cg01_hits}",
            )
            self.assertTrue(
                any("High-arity" in h["reason"] and "src/session/state.rs" in h["evidence"] for h in cg01_hits),
                f"expected CG-01 8-param fn: {cg01_hits}",
            )
            self.assertTrue(
                any("High-arity" in h["reason"] and "src/session/extra.rs" in h["evidence"] for h in cg01_hits),
                f"expected CG-01 too_many_arguments: {cg01_hits}",
            )
            self.assertTrue(
                any("Micro-fragment" in h["reason"] and "src/session/tiny_waker.rs" in h["evidence"] for h in cg01_hits),
                f"expected CG-01 micro-fragment: {cg01_hits}",
            )

    def test_diff_gate_triage_all_files_c_rules_and_ndebug_assert(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for cmd in (
                ["git", "-C", str(repo), "init"],
                ["git", "-C", str(repo), "config", "user.name", "Test User"],
                ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"],
            ):
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            (repo / "src").mkdir(parents=True)
            (repo / "tests").mkdir(parents=True)
            # Clean committed repo with C header (<50L exempt), prototype (ignored),
            # 8-arg C definition, (void)fn() discard, vTaskDelete(h) vs (NULL), and test assert.
            (repo / "src" / "a.h").write_text("int proto(int a, int b, int c, int d, int e, int f, int g, int h);\n", encoding="utf-8", newline="\n")
            (repo / "src" / "b.h").write_text("int b(void);\n", encoding="utf-8", newline="\n")
            (repo / "src" / "c.h").write_text("int c(void);\n", encoding="utf-8", newline="\n")
            (repo / "src" / "d.h").write_text("int d(void);\n", encoding="utf-8", newline="\n")
            (repo / "src" / "eng.c").write_text(
                "\n".join(
                    [
                        "int big(int a, int b, int c, int d, int e, int f, int g, int h) {",
                        "    (void)a;",
                        "    (void)notify(b);",
                        "    void *p = malloc(16);",
                        "    vTaskDelete(other_handle);",
                        "    vTaskDelete(NULL);",
                        "    return p ? 0 : -1;",
                        "}",
                    ]
                )
                + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "tests" / "test_eng.c").write_text(
                "\n".join(
                    [
                        "#include <assert.h>",
                        "int main(void) {",
                        "    assert(run_step() == 0);",
                        "    assert(sizeof(int) >= 4);",
                        "    return 0;",
                        "}",
                    ]
                )
                + "\n",
                encoding="utf-8",
                newline="\n",
            )
            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            proc_diff = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo), "--json"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(json.loads(proc_diff.stdout)["triggered_gates"], {})

            proc_all = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo), "--all-files", "--json"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            gates = json.loads(proc_all.stdout)["triggered_gates"]
            cg01 = gates.get("CG-01", [])
            self.assertTrue(any("src/eng.c:1" in h["evidence"] and "High-arity" in h["reason"] for h in cg01), cg01)
            self.assertFalse(any("src/a.h" in h["evidence"] for h in cg01), f"header should not trigger micro/proto CG-01: {cg01}")
            cg06 = gates.get("CG-06", [])
            self.assertTrue(any("src/eng.c:5" in h["evidence"] for h in cg06), cg06)
            self.assertFalse(any("src/eng.c:6" in h["evidence"] for h in cg06), f"vTaskDelete(NULL) must be allowed: {cg06}")
            cg09 = gates.get("CG-09", [])
            self.assertTrue(any("src/eng.c:3" in h["evidence"] for h in cg09), cg09)
            self.assertFalse(any("src/eng.c:2" in h["evidence"] for h in cg09), f"(void)a; must not trigger CG-09: {cg09}")
            cg10 = gates.get("CG-10", [])
            self.assertTrue(any("src/eng.c:4" in h["evidence"] for h in cg10), cg10)
            cg18 = gates.get("CG-18", [])
            self.assertTrue(any("tests/test_eng.c:3" in h["evidence"] and "NDEBUG" in h["reason"] for h in cg18), cg18)
            self.assertFalse(any("tests/test_eng.c:4" in h["evidence"] for h in cg18), f"sizeof inside assert is pure: {cg18}")

            # Verify C CG-02 skips types/inline/prototypes, catches true dup definitions,
            # and CG-18 flags side-effecting assert() even with #undef NDEBUG present.
            (repo / "src" / "types.h").write_text(
                "\n".join(
                    [
                        "static inline uint8_t foo_bar(void) { return 0; }",
                        "static uint8_t buf_arr[8];",
                        "int helper_dup_fn(int x);",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            (repo / "src" / "dup_a.c").write_text(
                "int helper_dup_fn(int x) { return x; }\nstatic uint8_t buf_arr[8];\n",
                encoding="utf-8",
            )
            (repo / "src" / "dup_b.c").write_text(
                "int helper_dup_fn(int x) { return x + 1; }\n",
                encoding="utf-8",
            )
            (repo / "tests" / "test_undef.c").write_text(
                "#undef NDEBUG\n#include <assert.h>\nint main(void) {\n    assert(run_step() == 0);\n    return 0;\n}\n",
                encoding="utf-8",
            )
            proc_c = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo), "--all-files", "--json"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            gates_c = json.loads(proc_c.stdout)["triggered_gates"]
            cg02_c = gates_c.get("CG-02", [])
            self.assertTrue(any("helper_dup_fn" in h["reason"] and "dup_a.c" in h["evidence"] and "dup_b.c" in h["evidence"] for h in cg02_c), cg02_c)
            self.assertFalse(any("uint8_t" in h["reason"] or "inline" in h["reason"] or "buf_arr" in h["reason"] for h in cg02_c), cg02_c)
            self.assertFalse(any("types.h" in h["evidence"] and "helper_dup_fn" in h["reason"] for h in cg02_c), cg02_c)
            cg18_c = gates_c.get("CG-18", [])
            self.assertTrue(any("tests/test_undef.c:4" in h["evidence"] and "NDEBUG" in h["reason"] for h in cg18_c), cg18_c)

    def test_py_kwonly_and_posonly_separators_not_counted_as_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "-C", str(repo), "init"], check=True, stdout=subprocess.PIPE)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@example.invalid"], check=True)
            (repo / "src").mkdir()
            (repo / "src" / "arity.py").write_text(
                "def seven_params(root, /, a, *, b, c, d, e, f):\n    return root\n\n"
                "def eight_params(root, /, a, *, b, c, d, e, f, g):\n    return root\n",
                encoding="utf-8",
                newline="\n",
            )
            proc = subprocess.run(
                [sys.executable, "-B", str(CANONICAL_TRIAGE_PY), "--repo", str(repo), "--all-files", "--json"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            cg01 = json.loads(proc.stdout)["triggered_gates"].get("CG-01", [])
            self.assertFalse(any("src/arity.py:1" in h["evidence"] for h in cg01), cg01)
            self.assertTrue(any("src/arity.py:4" in h["evidence"] and "High-arity" in h["reason"] for h in cg01), cg01)


if __name__ == "__main__":
    unittest.main()
