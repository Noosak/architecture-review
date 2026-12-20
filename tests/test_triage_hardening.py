#!/usr/bin/env python3
"""Regression tests for hardened diff_gate_triage.py, _triage_lang_checks.py, and _code_masker.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRIAGE_PY = REPO_ROOT / "skills" / "systems-architecture" / "scripts" / "diff_gate_triage.py"
SCRIPTS_DIR = str(TRIAGE_PY.parent)
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from _code_masker import classify_and_mask_lines, is_test_path  # noqa: E402
from _triage_lang_checks import iter_callable_defs  # noqa: E402
from diff_gate_triage import format_human_report  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _init_repo(repo: Path) -> None:
    _git(repo, "init")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.invalid")


def _run_triage(repo: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(TRIAGE_PY), "--repo", str(repo), *extra],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )


class TriageHardeningTest(unittest.TestCase):
    def test_guard_filtering_exempts_benign_and_flags_real_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "src" / "inc.h").write_text(
                "#ifndef INC_H\n#define INC_H\n#ifdef __cplusplus\nextern \"C\" {\n#endif\n"
                "#if defined(__cplusplus)\n}\n#endif\n#endif\n",
                encoding="utf-8",
            )
            (repo / "src" / "alt.hxx").write_text("#if !defined(ALT_HXX)\n#define ALT_HXX\n#endif\n", encoding="utf-8")
            (repo / "src" / "feat.c").write_text(
                "#ifndef _POSIX_C_SOURCE\n#define _POSIX_C_SOURCE 200809L\n#endif\n"
                "#ifndef FOO_GUARD\n#define FOO_GUARD\n#endif\n"
                "#if FEATURE_FLAG\nint x;\n#elif OTHER_FLAG\nint y;\n#endif\n"
                "#ifndef _GNU_SOURCE\nint z;\n#endif\n",
                encoding="utf-8",
            )
            (repo / "src" / "attrs.rs").write_text(
                "#![cfg(test)]\npub fn only_t() {}\n", encoding="utf-8",
            )
            (repo / "src" / "lib.rs").write_text(
                "#[cfg(doc)]\npub fn doc_only() {}\n"
                "#[cfg_attr(test, allow(dead_code))]\npub fn ta() {}\n"
                "#[cfg_attr(docsrs, doc(cfg(feature = \"x\")))]\npub fn da() {}\n"
                "#[cfg(any(test, feature = \"sim\"))]\npub fn disj_a() {}\n"
                "#[cfg_attr(any(test, feature = \"sim\"), allow(dead_code))]\npub fn disj_b() {}\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            for gid in ("CG-03", "CG-17"):
                evs = [h["evidence"] for h in gates.get(gid, [])]
                self.assertFalse(any("inc.h" in e for e in evs), evs)
                self.assertFalse(any("alt.hxx" in e for e in evs), evs)
                self.assertFalse(any("attrs.rs" in e for e in evs), evs)
                self.assertFalse(any(e in evs for e in (
                    "src/feat.c:1", "src/lib.rs:1", "src/lib.rs:3", "src/lib.rs:5",
                )), evs)
                for must in ("src/feat.c:4", "src/feat.c:7", "src/feat.c:9", "src/feat.c:12", "src/lib.rs:7", "src/lib.rs:9"):
                    self.assertIn(must, evs, f"{gid} missing {must} in {evs}")

    def test_multiline_indented_callables_and_signature_span_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "src" / "edit.c").write_text(
                "\n".join([
                    "static int",
                    "grow_params(",
                    "    int a, int b, int c,",
                    "    int d, int e, int f,",
                    "    int g)",
                    "{",
                    "    return a + g;",
                    "}",
                    "static int",
                    "stay_big(int a, int b, int c, int d,",
                    "         int e, int f, int g, int h)",
                    "{",
                    "    return a;",
                    "}",
                ]) + "\n",
                encoding="utf-8",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "base")
            # Add 8th param on line 5 of grow_params, and edit ONLY body line 13 of stay_big.
            (repo / "src" / "edit.c").write_text(
                "\n".join([
                    "static int",
                    "grow_params(",
                    "    int a, int b, int c,",
                    "    int d, int e, int f,",
                    "    int g, int h)",
                    "{",
                    "    return a + g;",
                    "}",
                    "static int",
                    "stay_big(int a, int b, int c, int d,",
                    "         int e, int f, int g, int h)",
                    "{",
                    "    return a + h;",
                    "}",
                ]) + "\n",
                encoding="utf-8",
            )
            (repo / "src" / "wrap.c").write_text(
                "static __attribute__((always_inline)) void\n"
                "wrapped_eight_args(int a, int b, int c, int d,\n"
                "                   int e, int f, int g, int h) IRAM_ATTR\n{\n}\n",
                encoding="utf-8",
            )
            (repo / "src" / "cls.cpp").write_text(
                "class Demo {\n"
                "    int member_dup_fn(int a, int b, int c, int d, int e, int f, int g, int h) "
                "const noexcept override : m_a(a), m_b{b} {\n"
                "        return a;\n    }\n};\n",
                encoding="utf-8",
            )
            (repo / "src" / "cls_dup.cpp").write_text(
                "static void\nmember_dup_fn(int a) {\n    (void)a;\n}\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg01 = [h["evidence"] for h in gates.get("CG-01", []) if "High-arity" in h["reason"]]
            self.assertIn("src/edit.c:2", cg01, cg01)
            self.assertNotIn("src/edit.c:10", cg01, cg01)
            self.assertIn("src/wrap.c:2", cg01, cg01)
            self.assertIn("src/cls.cpp:2", cg01, cg01)
            cg02 = " ".join(h["evidence"] for h in gates.get("CG-02", []))
            self.assertIn("member_dup_fn", " ".join(h["reason"] for h in gates.get("CG-02", [])))
            self.assertIn("src/cls.cpp", cg02)
            self.assertIn("src/cls_dup.cpp", cg02)

    def test_cpp_digit_sep_raw_string_and_powershell_masking(self) -> None:
        cpp_lines = [
            'const char *raw = R"delim(raw \' string)delim";',
            "int val = 100'000 + 0xFF'FF;",
            "char q = 'x'; char w = u'a';",
            "(void)ctx->send(val);",
        ]
        masked_cpp, _ = classify_and_mask_lines("a.cpp", cpp_lines)
        self.assertIn("100'000", masked_cpp[1])
        self.assertIn("0xFF'FF", masked_cpp[1])
        self.assertEqual(masked_cpp[2].strip(), "char q = ' '; char w = u' ';")
        self.assertIn("(void)ctx->send(val);", masked_cpp[3])

        ps_lines = [
            "<# block comment",
            "#if NOT_REAL #> Write-Host 'it''s ok' \"esc `\" #still_str\"",
            "# line comment #[cfg(feature = \"x\")]",
            "Write-Output 42",
        ]
        masked_ps, _ = classify_and_mask_lines("build.ps1", ps_lines)
        self.assertNotIn("#if", masked_ps[1])
        self.assertIn("Write-Host", masked_ps[1])
        self.assertNotIn("#still_str", masked_ps[1])
        self.assertEqual(masked_ps[2].strip(), "")
        self.assertIn("Write-Output 42", masked_ps[3])

        # Verify iter_callable_defs parses C++ constructors/methods with attributes.
        sample = ["static __attribute__((unused)) int foo(int a, int b) { return a + b; }"]
        m_s, t_s = classify_and_mask_lines("x.cpp", sample)
        self.assertEqual(iter_callable_defs(m_s, t_s, ".cpp"), [("foo", 1, 1, 2)])

    def test_crlf_extra_line_cap_test_growth_and_catchall_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src" / "common").mkdir(parents=True)
            (repo / "tests").mkdir()
            (repo / "tests" / "test_old.py").write_text("x = 1\n" * 805, encoding="utf-8")
            (repo / "src" / "uncommon.rs").write_text("pub fn keep_me() {}\n", encoding="utf-8")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "base")

            (repo / "src" / "CommonUtils.cpp").write_bytes(b"int a = 1;\r\n")
            (repo / "src" / "bare_cr.c").write_bytes(b"int b = 2;\rint c = 3;\n")
            (repo / "src" / "blob.bin").write_bytes(b"\x00\x01\r\n\x02")
            (repo / "src" / "common" / "item.rs").write_text("pub fn x() {}\n", encoding="utf-8")
            (repo / "big.ps1").write_text("Write-Output 1\n" * 805, encoding="utf-8")
            (repo / "tests" / "test_new_big.py").write_text("x = 1\n" * 805, encoding="utf-8")
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg01 = gates.get("CG-01", [])
            self.assertTrue(any("CR/CRLF" in h["reason"] and h["evidence"] == "src/CommonUtils.cpp" for h in cg01), cg01)
            self.assertTrue(any("CR/CRLF" in h["reason"] and h["evidence"] == "src/bare_cr.c" for h in cg01), cg01)
            self.assertFalse(any("blob.bin" in h["evidence"] for h in cg01), cg01)
            self.assertTrue(any("Catch-all" in h["reason"] and h["evidence"] == "src/CommonUtils.cpp" for h in cg01), cg01)
            self.assertTrue(any("Catch-all" in h["reason"] and h["evidence"] == "src/common/item.rs" for h in cg01), cg01)
            self.assertFalse(any("uncommon.rs" in h["evidence"] for h in cg01), cg01)
            self.assertTrue(any("big.ps1" in h["evidence"] and "800-line" in h["reason"] for h in cg01), cg01)
            self.assertTrue(any("test_new_big.py" in h["evidence"] and "test file exceeds 800" in h["reason"] for h in cg01), cg01)
            self.assertFalse(any("test_old.py" in h["evidence"] for h in cg01), cg01)

    def test_expanded_cg09_cg07_cg10_and_clean_tree_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "src" / "api.h").write_text(
                "[[nodiscard]] int nd_alpha(int x);\n"
                "int nd_beta(int x) __attribute__((warn_unused_result));\n"
                "MUST_CHECK int nd_gamma(int x);\n",
                encoding="utf-8",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "base")

            clean_out = _run_triage(repo).stdout
            self.assertIn("--base <rev>", clean_out)
            self.assertIn("--all-files", clean_out)

            (repo / "src" / "call.c").write_text(
                "void f(Ctx *ctx, Obj obj) {\n"
                "    (void)ctx->send(1);\n"
                "    (void)obj.flush();\n"
                "    (void)ns::emit(2);\n"
                "    (void)(raw_fn(3));\n"
                "    nd_alpha(1);\n"
                "    nd_beta(2);\n"
                "    nd_gamma(3);\n"
                "    atomic_bool tx_dirty;\n"
                "    ctx->busy = false;\n"
                "    s.dirty = 0;\n"
                "    clear_dirty(ctx);\n"
                "}\n",
                encoding="utf-8",
            )
            (repo / "src" / "swallow.py").write_text(
                "def a():\n    try:\n        work()\n    except ValueError:\n        pass\n"
                "    try:\n        work()\n    except KeyError:\n        ...\n",
                encoding="utf-8",
            )
            (repo / "src" / "rw.rs").write_text(
                "use std::net::TcpStream;\n"
                "use std::sync::RwLock;\n"
                "pub struct St { dirty: AtomicBool }\n"
                "pub fn f(s: TcpStream, lk: RwLock<u32>, r: Result<(), ()>) {\n"
                "    let _ = s.set_nodelay(true);\n"
                "    let _g = lk.read();\n"
                "    let _w = lk.write();\n"
                "    let bound = r.ok();\n"
                "    let _ = bound;\n"
                "    r.ok();\n"
                "    let _ =\n        send_pkt();\n"
                "    r.expect(\"boom\");\n"
                "    todo!();\n"
                "    unimplemented!();\n"
                "}\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg09_evs = {h["evidence"] for h in gates.get("CG-09", [])}
            for ev in (
                "src/call.c:2", "src/call.c:3", "src/call.c:4", "src/call.c:5",
                "src/call.c:6", "src/call.c:7", "src/call.c:8",
                "src/swallow.py:4", "src/swallow.py:8",
                "src/rw.rs:10", "src/rw.rs:11", "src/rw.rs:13", "src/rw.rs:14", "src/rw.rs:15",
            ):
                self.assertIn(ev, cg09_evs, f"missing CG-09 {ev} in {sorted(cg09_evs)}")
            self.assertNotIn("src/rw.rs:8", cg09_evs, f"let bound = r.ok(); should not fire: {cg09_evs}")

            cg07_evs = {h["evidence"] for h in gates.get("CG-07", [])}
            for ev in ("src/call.c:9", "src/call.c:10", "src/call.c:11", "src/call.c:12", "src/rw.rs:3"):
                self.assertIn(ev, cg07_evs, f"missing CG-07 {ev} in {sorted(cg07_evs)}")

            cg10_evs = [h["evidence"] for h in gates.get("CG-10", [])]
            self.assertFalse(any("src/rw.rs" in e for e in cg10_evs), cg10_evs)

    def test_cg02_symmetric_dedup_and_sibling_backend_peer_exemption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "src" / "net_pal_lwip.c").write_text("int net_pal_send_pkt(void) { return 1; }\n", encoding="utf-8")
            (repo / "src" / "net_pal_posix.c").write_text("int net_pal_send_pkt(void) { return 2; }\n", encoding="utf-8")
            (repo / "src" / "sys_osal_freertos.h").write_text("static inline int osal_lock_try(void) { return 1; }\n", encoding="utf-8")
            (repo / "src" / "sys_osal_zephyr.h").write_text("static inline int osal_lock_try(void) { return 2; }\n", encoding="utf-8")
            (repo / "src" / "alpha_dup.c").write_text("int shared_calc_hash(int x) { return x + 1; }\n", encoding="utf-8")
            (repo / "src" / "beta_dup.c").write_text("int shared_calc_hash(int x) { return x + 2; }\n", encoding="utf-8")

            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg02 = gates.get("CG-02", [])
            self.assertFalse(any("net_pal_send_pkt" in h["reason"] for h in cg02), cg02)
            self.assertFalse(any("osal_lock_try" in h["reason"] for h in cg02), cg02)
            dup_hits = [h for h in cg02 if "shared_calc_hash" in h["reason"]]
            self.assertEqual(len(dup_hits), 1, dup_hits)
            self.assertEqual(dup_hits[0]["evidence"], "src/alpha_dup.c:1 vs src/beta_dup.c:1")

    def test_is_test_path_recognizes_extracted_test_submodules(self) -> None:
        self.assertTrue(is_test_path("foo/src/bar/tests.rs"))
        self.assertTrue(is_test_path("foo/src/bar/test.rs"))
        self.assertTrue(is_test_path("foo/src/bar_test_support.rs"))
        self.assertFalse(is_test_path("foo/src/contest.rs"))
        self.assertFalse(is_test_path("foo/src/latest_state.rs"))

    def test_ps1_join_path_array_and_unguarded_posix_src_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "scripts").mkdir()
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "scripts" / "bad.ps1").write_text(
                "$p = (Join-Path $dir 'a.c','b.c')\n"
                "$s = 'transport/net_pal_posix.c'\n"
                "# (Join-Path $dir 'comment_a.c','comment_b.c')\n",
                encoding="utf-8",
            )
            (repo / "scripts" / "good.ps1").write_text(
                "$srcs = @('a.c','b.c') | ForEach-Object { Join-Path $dir $_ }\n"
                "$pair = @((Join-Path $dir 'a.c'), (Join-Path $dir 'b.c'))\n"
                "if (-not $IsWindows) { $srcs += 'transport/net_pal_posix.c' }\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg17 = gates.get("CG-17", [])
            self.assertTrue(any(h["evidence"] == "scripts/bad.ps1:1" and "Join-Path" in h["reason"] for h in cg17), cg17)
            self.assertTrue(any(h["evidence"] == "scripts/bad.ps1:2" and "_posix.c" in h["reason"] for h in cg17), cg17)
            self.assertFalse(any(h["evidence"] == "scripts/bad.ps1:3" for h in cg17), cg17)
            self.assertFalse(any(h["evidence"].startswith("scripts/good.ps1:") for h in cg17), cg17)

    def test_cg17_receipt_keeps_touched_ps1_and_sh_visible(self) -> None:
        report = {
            "repo": "/tmp/demo",
            "changed_files": ["ci.yml", "a.c", "b.c", "run.ps1", "run.sh"],
            "triggered_gates": {
                "CG-17": [
                    {"reason": "CI modified", "evidence": ".gitea/workflows/ci.yml"},
                    {"reason": "ifdef branch", "evidence": "src/a.c:10"},
                    {"reason": "ifdef branch", "evidence": "src/b.c:20"},
                    {"reason": "script modified", "evidence": "tests/run.ps1"},
                    {"reason": "script modified", "evidence": "tools/run.sh"},
                ],
            },
        }
        rendered = format_human_report(report)
        receipt_line = next(ln for ln in rendered.splitlines() if ln.startswith("| CG-17 |"))
        self.assertIn(".gitea/workflows/ci.yml", receipt_line)
        self.assertIn("tests/run.ps1", receipt_line)
        self.assertIn("tools/run.sh", receipt_line)

    def test_crlf_to_lf_normalization_avoids_false_positive_added_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            _git(repo, "config", "core.autocrlf", "false")
            (repo / "src").mkdir()
            crlf_src = (
                b"pub fn f(dur: std::time::Duration) {\r\n"
                b"    let _ = send_pkt();\r\n"
                b"    std::thread::sleep(dur);\r\n"
                b"}\r\n"
            )
            (repo / "src" / "keep.rs").write_bytes(crlf_src)
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "crlf base")

            (repo / "src" / "keep.rs").write_bytes(crlf_src.replace(b"\r\n", b"\n"))
            payload = json.loads(_run_triage(repo, "--json").stdout)
            self.assertIn("src/keep.rs", payload["changed_files"])
            self.assertEqual(payload["triggered_gates"], {}, payload["triggered_gates"])

            dirty_crlf = crlf_src.replace(b"}\r\n", b"    let _x = 1;\r\n}\r\n")
            (repo / "src" / "keep.rs").write_bytes(dirty_crlf)
            gates_dirty = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg01 = gates_dirty.get("CG-01", [])
            self.assertTrue(
                any("CR/CRLF" in h["reason"] and h["evidence"] == "src/keep.rs" for h in cg01),
                cg01,
            )

    def test_pub_in_path_field_sprawl_triggers_cg01(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "src" / "state.rs").write_text(
                "\n".join([
                    "pub(in crate::engine) struct State {",
                    "    pub(in crate::engine::sub) f1: u32,",
                    "    pub(in crate::engine::sub) f2: u32,",
                    "    pub(in crate::engine::sub) f3: u32,",
                    "    pub(in crate::engine::sub) f4: u32,",
                    "    pub(in crate::engine::sub) f5: u32,",
                    "    pub(in crate::engine::sub) f6: u32,",
                    "}",
                ]) + "\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg01 = gates.get("CG-01", [])
            self.assertTrue(
                any("pub(super)/pub(in ...)" in h["reason"] and h["evidence"] == "src/state.rs:2" for h in cg01),
                cg01,
            )

    def test_adhoc_script_compiler_loops_trigger_cg17(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "tests").mkdir()
            (repo / "tools").mkdir()
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "tests" / "run_sil.sh").write_text(
                "#!/bin/sh\nclang -O2 src/core.c tests/test_core.c -o build/test_core\n",
                encoding="utf-8",
            )
            (repo / "tests" / "test_ring.ps1").write_text(
                "& clang.exe $srcs -o test_ring.exe\n"
                "& clang.exe --version\n",
                encoding="utf-8",
            )
            (repo / "tools" / "run_gates.ps1").write_text(
                "ctest --test-dir build --output-on-failure\n"
                "cargo nextest run\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg17 = gates.get("CG-17", [])
            self.assertTrue(
                any(h["evidence"] == "tests/run_sil.sh:2" and "CMake + CTest" in h["reason"] for h in cg17),
                cg17,
            )
            self.assertTrue(
                any(h["evidence"] == "tests/test_ring.ps1:1" and "CMake + CTest" in h["reason"] for h in cg17),
                cg17,
            )
            self.assertFalse(
                any(h["evidence"] == "tests/test_ring.ps1:2" for h in cg17),
                cg17,
            )
            self.assertFalse(
                any(h["evidence"].startswith("tools/run_gates.ps1:") and "CMake + CTest" in h["reason"] for h in cg17),
                cg17,
            )

    def test_py_popen_wait_without_communicate_triggers_cg17(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "tools").mkdir()
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "tools" / "bad_pipe.py").write_text(
                "import subprocess\n"
                "def run(cmd):\n"
                "    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)\n"
                "    p.terminate()\n"
                "    p.wait(timeout=4)\n",
                encoding="utf-8",
            )
            (repo / "tools" / "good_comm.py").write_text(
                "import subprocess\n"
                "def run(cmd):\n"
                "    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)\n"
                "    p.terminate()\n"
                "    out, err = p.communicate(timeout=4)\n"
                "    return out, err\n",
                encoding="utf-8",
            )
            (repo / "tools" / "good_nopipe.py").write_text(
                "import subprocess\n"
                "def run(cmd):\n"
                "    p = subprocess.Popen(cmd)\n"
                "    return p.wait(timeout=4)\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg17 = gates.get("CG-17", [])
            self.assertTrue(
                any(h["evidence"] == "tools/bad_pipe.py:5" and "pipe deadlock" in h["reason"] for h in cg17),
                cg17,
            )
            self.assertFalse(any("good_comm.py" in h["evidence"] for h in cg17), cg17)
            self.assertFalse(any("good_nopipe.py" in h["evidence"] for h in cg17), cg17)

    def test_wildcard_teardown_triggers_cg18_only_in_test_or_bench_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "tools" / "live-bench").mkdir(parents=True)
            (repo / "tests").mkdir()
            (repo / "tools" / "ops").mkdir(parents=True)
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            bad_detach_arg = '"usbip-detach", ' + '"all"'
            bad_kill_cmd = "kill" + "all mydaemon"
            bad_taskkill = "task" + "kill /im demo.exe"
            (repo / "tools" / "live-bench" / "verify_probe.py").write_text(
                f"def cleanup(run):\n    run({bad_detach_arg})\n    run('usbip-detach', str(2))\n",
                encoding="utf-8",
            )
            (repo / "tests" / "reset_env.sh").write_text(
                f"#!/bin/sh\n{bad_kill_cmd}\n{bad_taskkill}\n",
                encoding="utf-8",
            )
            (repo / "tools" / "ops" / "admin.sh").write_text(
                f"#!/bin/sh\n{bad_kill_cmd}\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg18 = gates.get("CG-18", [])
            self.assertTrue(
                any(h["evidence"] == "tools/live-bench/verify_probe.py:2" and "wildcard" in h["reason"] for h in cg18),
                cg18,
            )
            self.assertFalse(any(h["evidence"] == "tools/live-bench/verify_probe.py:3" for h in cg18), cg18)
            self.assertTrue(any(h["evidence"] == "tests/reset_env.sh:2" for h in cg18), cg18)
            self.assertTrue(any(h["evidence"] == "tests/reset_env.sh:3" for h in cg18), cg18)
            self.assertFalse(any("tools/ops/admin.sh" in h["evidence"] for h in cg18), cg18)

    def test_ps1_value_returning_fn_uncaptured_cli_triggers_cg17(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "tools").mkdir()
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "tools" / "gates.ps1").write_text(
                "\n".join([
                    "function Invoke-BadBlock {",
                    "    cargo test --workspace",
                    "    return $LASTEXITCODE",
                    "}",
                    "function Invoke-GoodBlock {",
                    "    cargo test --workspace | Out-Host",
                    "    $x = git status -sb",
                    "    return $LASTEXITCODE",
                    "}",
                    "function Invoke-VoidStep {",
                    "    cargo test --workspace",
                    "}",
                    "function Invoke-StdErrOnly {",
                    "    & $runner --flag 2>&1",
                    "    return $LASTEXITCODE",
                    "}",
                    "function Invoke-MultilineOk {",
                    "    cargo test `",
                    "        --locked | Out-Host",
                    "    return $LASTEXITCODE",
                    "}",
                ]) + "\n",
                encoding="utf-8",
            )
            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg17 = gates.get("CG-17", [])
            self.assertTrue(
                any(h["evidence"] == "tools/gates.ps1:2" and "pollutes return pipeline" in h["reason"] for h in cg17),
                cg17,
            )
            self.assertTrue(
                any(h["evidence"] == "tools/gates.ps1:14" and "pollutes return pipeline" in h["reason"] for h in cg17),
                cg17,
            )
            for clean_ln in ("6", "7", "11", "18"):
                self.assertFalse(
                    any(h["evidence"] == f"tools/gates.ps1:{clean_ln}" for h in cg17),
                    cg17,
                )

    def test_parallel_test_isolation_detectors_trigger_cg18_without_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "tests").mkdir()
            (repo / "tools" / "live-bench").mkdir(parents=True)
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "tests" / "bad_cosim.rs").write_text(
                "\n".join([
                    "fn bad_bind() {",
                    '    let _s = UdpSocket::bind("127.0.0.1:19441");',
                    '    let _p = "/tmp/shared_state.bin";',
                    "}",
                ]) + "\n",
                encoding="utf-8",
            )
            (repo / "tests" / "good_cosim.rs").write_text(
                "\n".join([
                    "fn good_bind() {",
                    '    let _s = UdpSocket::bind("127.0.0.1:0");',
                    "    let _d = TempDir::new();",
                    '    let _p = "/tmp/scoped_via_tempdir.bin";',
                    "}",
                ]) + "\n",
                encoding="utf-8",
            )
            (repo / "tools" / "live-bench" / "unlocked_hil.py").write_text(
                "import serial\nser = serial.Serial('COM1', 115200)\n",
                encoding="utf-8",
            )
            (repo / "tools" / "live-bench" / "locked_hil.py").write_text(
                "import fcntl, serial\n# fcntl.flock used\nfcntl.flock(0, 1)\nser = serial.Serial('COM1', 115200)\n",
                encoding="utf-8",
            )

            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg18 = gates.get("CG-18", [])
            self.assertTrue(any(h["evidence"] == "tests/bad_cosim.rs:2" for h in cg18), cg18)
            self.assertTrue(any(h["evidence"] == "tests/bad_cosim.rs:3" for h in cg18), cg18)
            self.assertTrue(any(h["evidence"] == "tools/live-bench/unlocked_hil.py:2" for h in cg18), cg18)
            self.assertFalse(any("good_cosim.rs" in h["evidence"] for h in cg18), cg18)
            self.assertFalse(any(h["evidence"].startswith("tools/live-bench/locked_hil.py") for h in cg18), cg18)

    def test_silent_skip_and_missing_tool_fake_pass_detectors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "tests").mkdir()
            (repo / "scripts").mkdir()
            _git(repo, "add", "-A")
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "tests" / "test_skip.rs").write_text(
                "#[test]\n#[ignore]\nfn skipped_case() {}\n",
                encoding="utf-8",
            )
            (repo / "tests" / "test_skip_py.py").write_text(
                "import pytest\ndef test_a():\n    pytest.skip('missing')\n",
                encoding="utf-8",
            )
            (repo / "scripts" / "verify_bad.py").write_text(
                "import shutil, sys\nif shutil.which('cbmc') is None:\n    sys.exit(0)\n",
                encoding="utf-8",
            )
            (repo / "scripts" / "verify_good.py").write_text(
                "import shutil, sys\nif shutil.which('cbmc') is None:\n    print('PARTIAL / UNVERIFIED')\n    sys.exit(0)\n",
                encoding="utf-8",
            )

            gates = json.loads(_run_triage(repo, "--json").stdout)["triggered_gates"]
            cg18 = gates.get("CG-18", [])
            cg17 = gates.get("CG-17", [])
            self.assertTrue(any(h["evidence"] == "tests/test_skip.rs:2" for h in cg18), cg18)
            self.assertTrue(any(h["evidence"] == "tests/test_skip_py.py:3" for h in cg18), cg18)
            self.assertTrue(any(h["evidence"] == "scripts/verify_bad.py:2" for h in cg17), cg17)
            self.assertFalse(any(h["evidence"].startswith("scripts/verify_good.py:") for h in cg17), cg17)

    def test_zero_hop_kb_provider_resolution_and_disabled_plugin_filtering(self) -> None:
        import os
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg_dir = base / "cfg"
            plugins_root = cfg_dir / "plugins"
            for name in ("global-skill-router", "zephyr-linux-dev", "hardware-pcb-dev", "formal-verification", "cad"):
                (plugins_root / name).mkdir(parents=True)
            (cfg_dir / "config.json").write_text(
                json.dumps(
                    {
                        "plugins": {
                            "cad": {"enabled": False},
                            "zephyr-linux-dev": {"enabled": True},
                            "hardware-pcb-dev": {"enabled": True},
                            "formal-verification": {"enabled": True},
                        }
                    }
                ),
                encoding="utf-8",
            )
            (plugins_root / "hardware-pcb-dev" / "scripts").mkdir()
            (plugins_root / "hardware-pcb-dev" / "scripts" / "kicad_audit.py").write_text("# ok\n", encoding="utf-8")
            (plugins_root / "global-skill-router" / "kb_providers.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "registry": "global-skill-router",
                        "providers": [
                            {
                                "id": "debug-probes-and-usb",
                                "title": "Debug Probes",
                                "match_paths": ["rvdm", "jtag"],
                                "match_tokens": ["sbcs"],
                                "query_tags": ["rvdm", "sba"],
                                "sources": [
                                    {
                                        "kind": "mcp_repo",
                                        "plugin": "zephyr-linux-dev",
                                        "server": "zephyr-linux-dev_deepwiki",
                                        "targets": ["probe-rs/probe-rs"],
                                    },
                                    {
                                        "kind": "workspace_glob",
                                        "globs": ["engineering-howto/debug-protocols/*.md"],
                                    },
                                ],
                                "unanchored_stop": "[BLOCKED_SPEC_UNANCHORED]",
                            },
                            {
                                "id": "hardware-pcb-and-analog",
                                "title": "Hardware PCB",
                                "match_paths": ["kicad_pcb"],
                                "match_tokens": ["ngspice"],
                                "query_tags": ["kicad", "ngspice"],
                                "sources": [
                                    {
                                        "kind": "mcp_tool",
                                        "plugin": "formal-verification",
                                        "server": "formal-verification_z3_smt",
                                        "detail": "prove_property",
                                    },
                                    {
                                        "kind": "local_script",
                                        "plugin": "hardware-pcb-dev",
                                        "scripts": ["scripts/kicad_audit.py"],
                                    },
                                    {
                                        "kind": "mcp_tool",
                                        "plugin": "cad",
                                        "server": "cad_cad",
                                        "detail": "disabled",
                                    },
                                ],
                                "unanchored_stop": "[BLOCKED_SPEC_UNANCHORED]",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )

            ws = base / "ws"
            repo = ws / "terminal"
            repo.mkdir(parents=True)
            _init_repo(repo)
            _git(repo, "commit", "--allow-empty", "-m", "base")
            howto = ws / "engineering-howto" / "debug-protocols"
            howto.mkdir(parents=True)
            rv_doc = (howto / "02-riscv-dm.md").resolve().as_posix()
            (howto / "02-riscv-dm.md").write_text("# RISC-V DM\n", encoding="utf-8")

            env = {**os.environ, "AGY_PLUGINS_ROOT": str(plugins_root)}
            with mock.patch.dict(os.environ, env, clear=True):
                res_rv = json.loads(_run_triage(repo, "--query", "rvdm sba", "--json").stdout)
                res_hw = json.loads(_run_triage(repo, "--query", "kicad ngspice", "--json").stdout)

            skills_rv = {s["skill"] for s in res_rv["routed_skills"]}
            self.assertIn("embedded-usb-debug", skills_rv)
            kb_rv = {k["id"]: k for k in res_rv["knowledge_sources"]}
            self.assertIn("debug-probes-and-usb", kb_rv)
            rv_srcs = kb_rv["debug-probes-and-usb"]["resolved_sources"]
            self.assertTrue(any(s.get("server") == "zephyr-linux-dev_deepwiki" and "probe-rs/probe-rs" in s.get("targets", []) for s in rv_srcs), rv_srcs)
            self.assertTrue(any(s.get("kind") == "workspace_glob" and rv_doc in s.get("paths", []) for s in rv_srcs), rv_srcs)

            kb_hw = {k["id"]: k for k in res_hw["knowledge_sources"]}
            self.assertIn("hardware-pcb-and-analog", kb_hw)
            hw_srcs = kb_hw["hardware-pcb-and-analog"]["resolved_sources"]
            self.assertFalse(any(s.get("server") == "cad_cad" for s in hw_srcs), hw_srcs)
            self.assertTrue(any(s.get("server") == "formal-verification_z3_smt" for s in hw_srcs), hw_srcs)
            self.assertTrue(any(s.get("kind") == "local_script" and any(p.endswith("scripts/kicad_audit.py") for p in s.get("paths", [])) for s in hw_srcs), hw_srcs)


if __name__ == "__main__":
    unittest.main()
