#!/usr/bin/env python3
"""Self-tests for architecture-review rules, skills, gate-auditor, and decision log."""

from __future__ import annotations

import concurrent.futures
import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LOG_PY = REPO_ROOT / "skills" / "show-me-your-work" / "scripts" / "log.py"
AGENTS_MD = REPO_ROOT / "rules" / "AGENTS.md"
AUDITOR_MD = REPO_ROOT / "agents" / "gate-auditor.md"

REMOVED_PATHS = (
    "hooks.json",
    "scripts/diff_gate_triage.py",
    "scripts/pre_commit_hook_gate.py",
    "skills/show-me-your-work/scripts/log.sh",
    "skills/systems-architecture/scripts/_code_masker.py",
    "skills/systems-architecture/scripts/_triage_lang_checks.py",
    "skills/systems-architecture/scripts/_triage_script_checks.py",
    "skills/systems-architecture/scripts/_triage_skill_router.py",
    "skills/systems-architecture/scripts/_triage_test_isolation.py",
    "skills/systems-architecture/scripts/diff_gate_triage.py",
)
STALE_REFS = ("agy-gate", "agy-formal", "diff_gate_triage.py", "audit-pack", "Mandatory Gate Receipt", "stamp.json")
AUDITOR_STALE = ("diff_gate_triage", "stamp.json", "CG-01", "Gate Receipt", "completion-gate-checklist")


def _load_log_module():
    spec = importlib.util.spec_from_file_location("show_me_your_work_log", LOG_PY)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ArchitectureReviewSelfTest(unittest.TestCase):
    def test_rules_budget_and_removed_hooks_and_scripts(self) -> None:
        raw = AGENTS_MD.read_bytes()
        self.assertNotIn(b"\r", raw, "rules/AGENTS.md must use strict LF")
        self.assertLessEqual(len(raw), 1400, f"architecture-review rules/AGENTS.md too large: {len(raw)} B")
        text = raw.decode("utf-8")
        self.assertIn("gate-auditor", text)
        self.assertIn("Circuit-Breaker", text)
        self.assertIn("0->1", text)
        self.assertIn("undo slice edits", text)
        self.assertGreaterEqual(text.count("rm `.task_anchor.md`"), 2)
        self.assertIn("on-disk", text)
        self.assertNotIn("STOP, revert,", text)
        exec_line = next(ln for ln in text.splitlines() if ln.startswith("4. **Exec"))
        self.assertIn("Cut branch", exec_line)
        self.assertIn(".task_anchor.md", exec_line)
        for forbidden in STALE_REFS:
            self.assertNotIn(forbidden, text, f"stale reference '{forbidden}' in rules/AGENTS.md")
        for rel in REMOVED_PATHS:
            self.assertFalse((REPO_ROOT / rel).exists(), f"removed path still exists: {rel}")

    def test_gate_auditor_clean_context_contract(self) -> None:
        raw = AUDITOR_MD.read_bytes()
        self.assertNotIn(b"\r", raw, "gate-auditor.md must use strict LF")
        text = raw.decode("utf-8")
        fm = text.split("\n---\n", 1)[0]
        desc_line = next(ln for ln in fm.splitlines() if ln.startswith("description:"))
        desc_val = desc_line.split(":", 1)[1].strip()
        if ": " in desc_val:
            self.assertTrue(desc_val.startswith('"') and desc_val.endswith('"'), desc_line)
        self.assertIn(".task_anchor.md", text)
        for dead in AUDITOR_STALE:
            self.assertNotIn(dead, text, f"stale reference '{dead}' in gate-auditor.md")

    def test_interrogate_removes_self_blinding_rules(self) -> None:
        reviewer_prompt = (REPO_ROOT / "skills" / "interrogate" / "references" / "reviewer-prompt.md").read_text(encoding="utf-8")
        lead_judgment = (REPO_ROOT / "skills" / "interrogate" / "references" / "lead-judgment.md").read_text(encoding="utf-8")
        self.assertNotIn("Do NOT question the intent itself", reviewer_prompt)
        self.assertNotIn("[ESCALATE_TO_PLANNER]", reviewer_prompt)
        self.assertNotIn("Flagging patterns that are consistent with the rest of the codebase", lead_judgment)

    def test_skills_frontmatter_lf_and_no_stale_refs(self) -> None:
        skills = sorted((REPO_ROOT / "skills").glob("*/SKILL.md"))
        self.assertEqual(len(skills), 7)
        for smd in skills:
            raw = smd.read_bytes()
            self.assertNotIn(b"\r", raw, f"CR/CRLF in {smd}")
            text = raw.decode("utf-8")
            self.assertTrue(text.startswith("---\n") and "name:" in text and "description:" in text, smd)
            for dead in STALE_REFS:
                self.assertNotIn(dead, text, f"stale reference '{dead}' in {smd}")
        ref_files = sorted((REPO_ROOT / "skills").glob("*/references/*.md"))
        self.assertGreaterEqual(len(ref_files), 5)
        for rf in ref_files:
            raw = rf.read_bytes()
            self.assertNotIn(b"\r", raw, f"CR/CRLF in {rf}")
            ref_txt = raw.decode("utf-8")
            self.assertEqual(re.findall(r"CG-\d\d", ref_txt), [], f"legacy CG code left in {rf}")
            for dead in STALE_REFS:
                self.assertNotIn(dead, ref_txt, f"stale reference '{dead}' in {rf}")
        anchor_doc = (REPO_ROOT / "skills" / "systems-architecture" / "references" / "completion-gate-checklist.md").read_text(encoding="utf-8")
        self.assertIn("Circuit-Breaker Abort", anchor_doc)
        self.assertNotIn("parity check (0->1/refactors)", anchor_doc)
        line_targets = list(skills) + list(ref_files) + [AUDITOR_MD]
        for path in line_targets:
            text = path.read_text(encoding="utf-8")
            body = text.split("\n---\n", 1)[1] if text.startswith("---\n") else text
            in_fence = False
            for idx, ln in enumerate(body.splitlines(), 1):
                if ln.lstrip().startswith("```"):
                    in_fence = not in_fence
                    continue
                if not in_fence and not ln.lstrip().startswith("|"):
                    self.assertLess(len(ln), 340, f"{path.relative_to(REPO_ROOT).as_posix()} body line {idx} len={len(ln)} >= 340")

    def test_log_py_formula_escaping_and_concurrency(self) -> None:
        log_mod = _load_log_module()
        with tempfile.TemporaryDirectory() as tmp:
            tsv = Path(tmp) / "decisions.tsv"

            def append_one(idx: int) -> None:
                proc = subprocess.run(
                    [sys.executable, "-B", str(LOG_PY), str(tsv), f"p{idx}", "=cmd()", "why\tline", f"src:{idx}", "ok"],
                    check=False,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                list(ex.map(append_one, range(8)))
            lines = tsv.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 9)
            for row in lines[1:]:
                cols = row.split("\t")
                self.assertEqual(len(cols), 6)
                self.assertTrue(cols[2].startswith("'="), cols[2])
            self.assertTrue(log_mod.clean_cell("+1").startswith("'+"))
            self.assertTrue(log_mod.clean_cell("  -x").startswith("'"))


if __name__ == "__main__":
    unittest.main()
