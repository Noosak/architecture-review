#!/usr/bin/env python3
"""Unit tests for deterministic skill routing, lifecycle pairing, and PreToolUse commit gate."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
TRIAGE_SCRIPTS = REPO_ROOT / "skills" / "systems-architecture" / "scripts"

sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(TRIAGE_SCRIPTS))

import _triage_skill_router  # noqa: E402
import diff_gate_triage  # noqa: E402
import pre_commit_hook_gate  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class PreCommitHookAndRouterTest(unittest.TestCase):
    def test_skill_router_and_paired_lifecycle_hints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Test")
            _git(repo, "config", "user.email", "t@example.com")
            (repo / "src").mkdir()
            (repo / "tools" / "live-bench").mkdir(parents=True)
            (repo / "src" / "jtag_hal.c").write_text(
                "void jtag_hal_connect(int p) {\n    (void)p;\n}\n"
                "void jtag_hal_isolate(int p) {\n    (void)p;\n}\n",
                encoding="utf-8",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "base")

            (repo / "src" / "jtag_hal.c").write_text(
                "void jtag_hal_connect(int p) {\n    int cap = 0;\n    (void)cap;\n    (void)p;\n}\n"
                "void jtag_hal_isolate(int p) {\n    (void)p;\n}\n",
                encoding="utf-8",
            )
            (repo / "tools" / "live-bench" / "hil_probe.py").write_text(
                "print(f'THROUGHPUT={1.2:.2f} MB/s')\n",
                encoding="utf-8",
            )
            report = diff_gate_triage.analyze_repo(repo)
            skill_names = {s["skill"] for s in report["routed_skills"]}
            self.assertIn("benchmark-checklist", skill_names)
            self.assertIn("simulation-testing", skill_names)
            self.assertIn("embedded-usb-debug", skill_names)
            self.assertIn("rust-c-cpp-engineering", skill_names)
            self.assertTrue(
                any("jtag_hal_connect" in h and "jtag_hal_isolate" in h for h in report["paired_lifecycle_hints"]),
                report["paired_lifecycle_hints"],
            )
            human = diff_gate_triage.format_human_report(report)
            self.assertIn("Required Domain Skills to Read", human)
            self.assertIn("Paired Lifecycle Counterparts to Inspect Together", human)

    def test_pre_commit_hook_gate_stamp_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "proj"
            stamp_dir = base / "stamps"
            fake_exempt = base / "other_temp"
            fake_exempt.mkdir()
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Test")
            _git(repo, "config", "user.email", "t@example.com")
            (repo / "a.txt").write_text("v1\n", encoding="utf-8")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "c1")

            non_commit = {
                "toolCall": {"name": "run_command", "args": {"CommandLine": "git status -sb"}},
                "cwd": str(repo),
            }
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(
                    non_commit, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
                )["decision"],
                "allow",
            )

            commit_payload = {
                "toolCall": {"name": "run_command", "args": {"CommandLine": 'git commit -m "c2"'}},
                "cwd": str(repo),
            }
            # Temp-exempt repos are always allowed.
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(
                    commit_payload, stamp_dir=stamp_dir, exempt_temp_root=base
                )["decision"],
                "allow",
            )
            # Non-exempt repo without triage stamp is denied.
            denied = pre_commit_hook_gate.evaluate_hook_payload(
                commit_payload, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
            )
            self.assertEqual(denied["decision"], "deny")
            self.assertIn("diff_gate_triage.py", denied["reason"])

            # Writing a fresh stamp for current HEAD allows commit.
            _triage_skill_router.write_triage_stamp(repo, [], stamp_dir=stamp_dir)
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(
                    commit_payload, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
                )["decision"],
                "allow",
            )

            # Advancing HEAD invalidates the previous stamp until re-triaged.
            (repo / "a.txt").write_text("v2\n", encoding="utf-8")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "c2")
            denied_after = pre_commit_hook_gate.evaluate_hook_payload(
                commit_payload, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
            )
            self.assertEqual(denied_after["decision"], "deny")

    def test_pre_commit_hook_gate_tracks_cd_and_location_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            super_repo = base / "super"
            child_repo = super_repo / "child"
            stamp_dir = base / "stamps"
            fake_exempt = base / "other_temp"
            fake_exempt.mkdir()
            child_repo.mkdir(parents=True)
            for repo in (super_repo, child_repo):
                _git(repo, "init", "-b", "main")
                _git(repo, "config", "user.name", "Test")
                _git(repo, "config", "user.email", "t@example.com")
                (repo / "f.txt").write_text("v1\n", encoding="utf-8")
                _git(repo, "add", "f.txt")
                _git(repo, "commit", "-m", "init")

            # No False Deny: parent unstamped, child stamped -> cd / Push-Location allowed.
            _triage_skill_router.write_triage_stamp(child_repo, [], stamp_dir=stamp_dir)
            for cmd in (
                'cd child && git commit -m "ok"',
                'Push-Location child; git commit -m "ok"',
            ):
                payload = {
                    "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                    "cwd": str(super_repo),
                }
                res = pre_commit_hook_gate.evaluate_hook_payload(
                    payload, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
                )
                self.assertEqual(res["decision"], "allow", f"unexpected deny for {cmd}: {res}")

            # No False Allow: parent stamped, child unstamped -> cd child denied on child.
            fresh_stamps = base / "stamps2"
            _triage_skill_router.write_triage_stamp(super_repo, [], stamp_dir=fresh_stamps)
            sneak_payload = {
                "toolCall": {"name": "run_command", "args": {"CommandLine": 'cd child && git commit -m "sneak"'}},
                "cwd": str(super_repo),
            }
            denied = pre_commit_hook_gate.evaluate_hook_payload(
                sneak_payload, stamp_dir=fresh_stamps, exempt_temp_root=fake_exempt
            )
            self.assertEqual(denied["decision"], "deny")
            self.assertIn("child", denied["reason"])

    def test_simulation_testing_precision_and_checklist_slice_and_disabled_plugin_wakeup(self) -> None:
        # Positive case A: tests/ file with FSM signal routes simulation-testing.
        fsm_skills = {
            s["skill"]
            for s in _triage_skill_router.route_domain_skills(
                ["tests/test_motor_fsm.py"],
                {"tests/test_motor_fsm.py": [(1, "def test_step(): assert step_fsm(0) == 1")]},
                {},
            )
        }
        self.assertIn("simulation-testing", fsm_skills)

        # Benign near-miss control B: ordinary unit test + unrelated doc mentioning fsm do NOT route.
        cli_skills = {
            s["skill"]
            for s in _triage_skill_router.route_domain_skills(
                ["tests/test_cli_parser.py", "docs/notes.md"],
                {
                    "tests/test_cli_parser.py": [(1, 'self.assertEqual(parse_kv("a=1"), {"a": "1"})')],
                    "docs/notes.md": [(1, "mentions fsm and pwm in prose")],
                },
                {},
            )
        }
        self.assertNotIn("simulation-testing", cli_skills)

        # Checklist slice extraction populates inline CG-11 (and preserves pipe inside CG-17).
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Test")
            _git(repo, "config", "user.email", "t@example.com")
            _git(repo, "commit", "--allow-empty", "-m", "base")
            (repo / "src").mkdir()
            (repo / "src" / "clk.py").write_text(
                "import time\nnow = time.time()\n",
                encoding="utf-8",
                newline="\n",
            )
            report = diff_gate_triage.analyze_repo(repo)
            self.assertIn("CG-11", report["triggered_checklist_actions"])
            self.assertIn("local monotonic clocks", report["triggered_checklist_actions"]["CG-11"])
            cg17 = _triage_skill_router.extract_triggered_checklist_actions({"CG-17": []})
            self.assertIn('Workspace: "share"|"branch"', cg17["CG-17"])
            human = diff_gate_triage.format_human_report(report)
            self.assertIn("Canonical Checklist Slice", human)

            # Disabled-plugin wakeup via plugin.json "disabled": true and config.json overrides.
            plugins_root = Path(tmp) / "plugins"
            cfg_path = Path(tmp) / "config.json"
            edr = plugins_root / "embedded-debug-re"
            skill_dir = edr / "skills" / "embedded-usb-debug"
            skill_dir.mkdir(parents=True)
            (edr / "plugin.json").write_text(
                '{"name": "embedded-debug-re", "disabled": true}\n',
                encoding="utf-8",
                newline="\n",
            )
            (skill_dir / "SKILL.md").write_text(
                "---\nname: embedded-usb-debug\ndescription: usb\n---\n",
                encoding="utf-8",
                newline="\n",
            )
            routed = [{"skill": "embedded-usb-debug", "evidence": "src/usb.c"}]
            disabled = _triage_skill_router.find_disabled_routed_plugins(routed, plugins_root=plugins_root)
            self.assertEqual(
                disabled,
                [{"skill": "embedded-usb-debug", "plugin": "embedded-debug-re", "link": "customization://embedded-debug-re"}],
            )
            # config.json enabled=true overrides plugin.json disabled=true.
            cfg_path.write_text(
                json.dumps({"plugins": {"embedded-debug-re": {"enabled": True}}}),
                encoding="utf-8",
                newline="\n",
            )
            self.assertEqual(
                _triage_skill_router.find_disabled_routed_plugins(routed, plugins_root=plugins_root),
                [],
            )
            # config.json enabled=false disables an otherwise enabled plugin.json.
            (edr / "plugin.json").write_text(
                '{"name": "embedded-debug-re"}\n',
                encoding="utf-8",
                newline="\n",
            )
            cfg_path.write_text(
                json.dumps({"plugins": {"embedded-debug-re": {"enabled": False}}}),
                encoding="utf-8",
                newline="\n",
            )
            self.assertEqual(
                _triage_skill_router.find_disabled_routed_plugins(routed, plugins_root=plugins_root),
                [{"skill": "embedded-usb-debug", "plugin": "embedded-debug-re", "link": "customization://embedded-debug-re"}],
            )
            lines = _triage_skill_router.format_routing_and_kb_lines(
                {"routed_skills": routed, "changed_files": ["a", "b", "c", "d"], "disabled_routed_plugins": disabled}
            )
            self.assertTrue(any(">=4 files" in ln for ln in lines), lines)
            self.assertTrue(
                any("[embedded-debug-re](customization://embedded-debug-re)" in ln for ln in lines),
                lines,
            )

    def test_masked_skill_routing_ignores_comments_strings_and_markdown_prose(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Test")
            _git(repo, "config", "user.email", "t@example.com")
            _git(repo, "commit", "--allow-empty", "-m", "base")
            (repo / "src").mkdir()
            (repo / "src" / "parser.py").write_text(
                "# TODO: compare FreeRTOS, Linux GFP_KERNEL, swd, and native_sim\n"
                'REGEX = r"swd|openocd|xTaskCreate|GFP_KERNEL"\n',
                encoding="utf-8",
                newline="\n",
            )
            (repo / "README.md").write_text(
                "Supports USB/SWD/JTAG on Linux at 50 MB/s.\n",
                encoding="utf-8",
                newline="\n",
            )
            benign = diff_gate_triage.analyze_repo(repo, write_stamp=False)
            benign_skills = {s["skill"] for s in benign["routed_skills"]}
            for unwanted in ("freertos-dev", "linux-dev", "embedded-usb-debug", "zephyr-dev", "benchmark-checklist"):
                self.assertNotIn(unwanted, benign_skills, f"unexpected {unwanted} in {benign_skills}")

            (repo / "src" / "swd_hal.c").write_text(
                "void start_rtos(void) { xTaskCreate(0, 0, 0, 0, 0, 0); swd_transfer(); }\n",
                encoding="utf-8",
                newline="\n",
            )
            pos = diff_gate_triage.analyze_repo(repo, write_stamp=False)
            pos_skills = {s["skill"] for s in pos["routed_skills"]}
            for expected in ("freertos-dev", "embedded-usb-debug", "rust-c-cpp-engineering"):
                self.assertIn(expected, pos_skills, f"missing {expected} in {pos_skills}")

    def test_split_checklist_clauses_formats_numbered_atomic_items(self) -> None:
        actions = _triage_skill_router.load_checklist_actions()
        cg06_clauses = _triage_skill_router.split_checklist_clauses(actions["CG-06"])
        self.assertGreaterEqual(len(cg06_clauses), 6, cg06_clauses)
        self.assertTrue(any("vTaskDelete(other)" in c and "TerminateThread" in c for c in cg06_clauses), cg06_clauses)

        human_cg06 = diff_gate_triage.format_human_report(
            {
                "changed_files": ["src/a.c"],
                "routed_skills": [],
                "triggered_gates": {"CG-06": [{"reason": "demo", "evidence": "src/a.c:1"}]},
                "triggered_checklist_actions": {"CG-06": actions["CG-06"]},
            }
        )
        self.assertIn("Canonical Checklist Slice", human_cg06)
        self.assertIn("      (1) ", human_cg06)
        self.assertIn("      (2) ", human_cg06)

        human_zero = diff_gate_triage.format_human_report(
            {"changed_files": ["src/a.py"], "routed_skills": [], "triggered_gates": {}}
        )
        self.assertIn("Fast-Path Receipt (0 gates triggered)", human_zero)

    def test_post_tool_use_and_stop_hook_state_machine(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "proj"
            stamp_dir = base / "stamps"
            fake_exempt = base / "other_temp"
            fake_exempt.mkdir()
            (repo / "src").mkdir(parents=True)
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Test")
            _git(repo, "config", "user.email", "t@example.com")
            (repo / "src" / "risky.py").write_text("import time\nnow = time.time()\n", encoding="utf-8", newline="\n")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "base")

            # Case A: Pure Q&A in an already-dirty repo without prior PostToolUse -> allow.
            (repo / "src" / "risky.py").write_text("import time\nnow = time.time() + 1\n", encoding="utf-8", newline="\n")
            stop_qa = {
                "hookEventName": "Stop",
                "conversationId": "conv-qa",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
                "fullyIdle": True,
            }
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(stop_qa, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt)["decision"],
                "allow",
            )

            # Case B: Clean small edit (0 CG-* gates) -> Stop allows WITHOUT writing head_sha PreToolUse stamp.
            clean_file = repo / "src" / "clean.py"
            (repo / "src" / "risky.py").write_text("import time\nnow = time.time()\n", encoding="utf-8", newline="\n")
            clean_file.write_text("x = 1\n", encoding="utf-8", newline="\n")
            post_clean = {
                "hookEventName": "PostToolUse",
                "conversationId": "conv-clean",
                "toolCall": {"name": "edit_file", "args": {"Path": str(clean_file)}},
            }
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(post_clean, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt),
                {},
            )
            stop_clean = {
                "hookEventName": "Stop",
                "conversationId": "conv-clean",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
                "fullyIdle": True,
            }
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(stop_clean, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt)["decision"],
                "allow",
            )
            self.assertFalse(_triage_skill_router.stamp_path_for_repo(str(repo), stamp_dir=stamp_dir).is_file())
            # Repeat Stop on clean diff stays allow via nudged_digest.
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(stop_clean, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt)["decision"],
                "allow",
            )
            # Case B2: Subsequent risky edit on same HEAD still triggers Stop->continue & PreToolUse deny.
            risky_file = repo / "src" / "risky.py"
            risky_file.write_text("import time\nnow = time.time() + 9\n", encoding="utf-8", newline="\n")
            post_after_clean = {
                "hookEventName": "PostToolUse",
                "conversationId": "conv-clean",
                "toolCall": {"name": "edit_file", "args": {"Path": str(risky_file)}},
            }
            pre_commit_hook_gate.evaluate_hook_payload(post_after_clean, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt)
            res_after_clean = pre_commit_hook_gate.evaluate_hook_payload(stop_clean, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt)
            self.assertEqual(res_after_clean["decision"], "continue")
            self.assertIn("CG-11", res_after_clean["reason"])
            # Case B3: Guard branches (fullyIdle=False, non-NO_TOOL_CALL, artifactDirectoryPath, PostToolUse error).
            stamp_dir_guards = base / "stamps_g"
            art_dir = repo / "artifacts"
            art_dir.mkdir(exist_ok=True)
            art_file = art_dir / "note.md"
            art_file.write_text("note\n", encoding="utf-8", newline="\n")
            pre_commit_hook_gate.evaluate_hook_payload(
                {
                    "hookEventName": "PostToolUse",
                    "conversationId": "conv-g",
                    "artifactDirectoryPath": str(art_dir),
                    "toolCall": {"name": "write_file", "args": {"Path": str(art_file)}},
                },
                stamp_dir=stamp_dir_guards,
                exempt_temp_root=fake_exempt,
            )
            pre_commit_hook_gate.evaluate_hook_payload(
                {
                    "hookEventName": "PostToolUse",
                    "conversationId": "conv-g",
                    "error": "edit failed",
                    "toolCall": {"name": "edit_file", "args": {"Path": str(risky_file)}},
                },
                stamp_dir=stamp_dir_guards,
                exempt_temp_root=fake_exempt,
            )
            self.assertFalse(pre_commit_hook_gate._session_state_path("conv-g", stamp_dir_guards).is_file())
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload({**stop_clean, "fullyIdle": False}, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt)["decision"],
                "allow",
            )
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload({**stop_clean, "terminationReason": "MAX_INVOCATIONS"}, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt)["decision"],
                "allow",
            )

            # Case C: Risky edit triggers Stop->continue once, never loops, and does NOT stamp PreToolUse.
            stamp_dir_c = base / "stamps_c"
            risky_file.write_text("import time\nnow = time.time() + 2\n", encoding="utf-8", newline="\n")
            post_risky = {
                "hookEventName": "PostToolUse",
                "conversationId": "conv-risky",
                "toolCall": {"name": "write_file", "args": {"Path": str(risky_file)}},
            }
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(post_risky, stamp_dir=stamp_dir_c, exempt_temp_root=fake_exempt),
                {},
            )
            stop_risky = {
                "hookEventName": "Stop",
                "conversationId": "conv-risky",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
                "fullyIdle": True,
            }
            res1 = pre_commit_hook_gate.evaluate_hook_payload(stop_risky, stamp_dir=stamp_dir_c, exempt_temp_root=fake_exempt)
            self.assertEqual(res1["decision"], "continue")
            self.assertIn("CG-11", res1["reason"])
            # PreToolUse git commit MUST still deny (write_stamp=False prevented premature stamping).
            commit_payload = {
                "toolCall": {"name": "run_command", "args": {"CommandLine": 'git commit -m "sneak"'}},
                "cwd": str(repo),
            }
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(commit_payload, stamp_dir=stamp_dir_c, exempt_temp_root=fake_exempt)["decision"],
                "deny",
            )
            # Repeat Stop on same diff or continuationActive=True -> allow.
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(stop_risky, stamp_dir=stamp_dir_c, exempt_temp_root=fake_exempt)["decision"],
                "allow",
            )
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload({**stop_risky, "continuationActive": True}, stamp_dir=stamp_dir_c, exempt_temp_root=fake_exempt)["decision"],
                "allow",
            )

            # Case D: Fresh triage stamp matching cur_digest -> Stop allows immediately.
            stamp_dir_d = base / "stamps_d"
            post_d = {**post_risky, "conversationId": "conv-d"}
            stop_d = {**stop_risky, "conversationId": "conv-d"}
            pre_commit_hook_gate.evaluate_hook_payload(post_d, stamp_dir=stamp_dir_d, exempt_temp_root=fake_exempt)
            _triage_skill_router.write_triage_stamp(repo, [], stamp_dir=stamp_dir_d)
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(stop_d, stamp_dir=stamp_dir_d, exempt_temp_root=fake_exempt)["decision"],
                "allow",
            )
            # Backward NTP jump (future stamp timestamp) fails closed on PreToolUse.
            sp_d = _triage_skill_router.stamp_path_for_repo(str(repo), stamp_dir=stamp_dir_d)
            d_obj = json.loads(sp_d.read_text(encoding="utf-8"))
            d_obj["ts"] = d_obj["ts"] + 120.0
            sp_d.write_text(json.dumps(d_obj) + "\n", encoding="utf-8")
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(commit_payload, stamp_dir=stamp_dir_d, exempt_temp_root=fake_exempt)["decision"],
                "deny",
            )


if __name__ == "__main__":
    unittest.main()
