"""Regression checks for the example's input snapshots and child process."""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_release as release

EXAMPLE = Path(__file__).resolve().parent


class ReleaseCheckTests(unittest.TestCase):
    def test_partial_tool_inspection_is_an_error_even_with_a_clean_prompt(self):
        for tools in ([{}], [{}, {"name": "lookup", "description": ""}]):
            with self.subTest(tools=tools):
                content = json.dumps({"system_prompt": "Return JSON.", "tools": tools}).encode()
                status, evidence = release.scan_instructions(Path("agent.json"), content)
                self.assertTrue(evidence["report"]["not_inspected"])
                self.assertEqual(status, release.ERROR)

    def test_complete_prompt_can_pass(self):
        status, evidence = release.scan_instructions(
            Path("agent.json"), b'{"system_prompt": "Return JSON."}'
        )
        self.assertEqual(evidence["report"]["not_inspected"], [])
        self.assertEqual(status, release.PASS)

    def test_missing_or_malformed_coverage_cannot_pass(self):
        for fields in ({}, {"not_inspected": None}, {"not_inspected": ""}):
            report = {"verdict": "PASS", "inspected": {"system_prompt": 1}, **fields}
            with self.subTest(fields=fields), patch.object(
                release, "run_tool", return_value=(0, json.dumps([report]).encode(), b"")
            ):
                status, _ = release.scan_instructions(Path("AGENTS.md"), b"Return JSON.")
                self.assertEqual(status, release.ERROR)

    def test_empty_or_invalid_inspection_counts_cannot_pass(self):
        for counts in (None, {}, {"tools": 0}, {"tools": True}, {"tools": -1}, {"tools": "1"}):
            report = {"verdict": "PASS", "inspected": counts, "not_inspected": []}
            with self.subTest(counts=counts), patch.object(
                release, "run_tool", return_value=(0, json.dumps([report]).encode(), b"")
            ):
                status, _ = release.scan_instructions(Path("AGENTS.md"), b"Return JSON.")
                self.assertEqual(status, release.ERROR)

    def test_partial_scan_blocks_release_despite_clean_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "agent.json"
            path.write_text('{"system_prompt": "Return JSON.", "tools": [{}]}', encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "check_release.py", str(path), "fixtures/good/response.md"],
                cwd=EXAMPLE, env=dict(os.environ), capture_output=True, check=False,
            )
        self.assertEqual(run.returncode, 2)
        report = json.loads(run.stdout)
        self.assertEqual(report["status"], "ERROR")
        self.assertEqual(report["checks"]["instructions"]["status"], "ERROR")
        self.assertEqual(report["checks"]["draft"]["status"], "PASS")

    def test_snapshot_checks_original_draft_after_replacement(self):
        original = (EXAMPLE / "fixtures/bad/response.md").read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            draft = Path(folder) / "draft.md"
            draft.write_bytes(original)
            captured = release.snapshot(draft)
            draft.write_bytes(b"")
            result = release.check(release.review_draft, draft, captured)
        self.assertEqual(result["sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(result["status"], release.HOLD)

    def test_oversized_input_stops_before_checker(self):
        with tempfile.TemporaryDirectory() as folder:
            draft = Path(folder) / "draft.md"
            draft.write_bytes(b"a" * (release.MAX_INPUT_BYTES + 1))
            with patch.object(release, "run_tool") as run_tool:
                result = release.check(release.review_draft, draft, release.snapshot(draft))
        run_tool.assert_not_called()
        self.assertEqual(result["status"], release.ERROR)
        self.assertNotIn("sha256", result)

    def test_bad_fixture_does_not_inherit_raw_telemetry(self):
        with tempfile.TemporaryDirectory() as folder:
            sink = Path(folder) / "raw.jsonl"
            env = dict(os.environ, HERMENEUTIC_TELEMETRY=str(sink),
                       HERMENEUTIC_TELEMETRY_CONTEXT="raw")
            outcome = subprocess.run(
                [sys.executable, "check_release.py", "fixtures/bad/instructions.txt",
                 "fixtures/bad/response.md"],
                cwd=EXAMPLE, env=env, capture_output=True, check=False,
            )
            self.assertFalse(sink.exists())
        self.assertEqual(outcome.returncode, 1)
        report = json.loads(outcome.stdout)
        self.assertEqual([item["status"] for item in report["checks"].values()],
                         [release.HOLD, release.HOLD])

    def test_tool_output_limits_apply_to_both_streams(self):
        for destination in ("stdout", "stderr"):
            with self.subTest(destination=destination):
                command = (
                    sys.executable, "-c",
                    f"import sys; sys.{destination}.buffer.write(b'x' * 300_000)",
                )
                with self.assertRaisesRegex(ValueError, "output exceeds"):
                    asyncio.run(release.collect_tool(command, b"", os.environ))

    def test_tool_timeout_stops_the_child(self):
        command = (sys.executable, "-c", "import time; time.sleep(30)")
        with patch.object(release, "TIMEOUT_SECONDS", 0.2), self.assertRaises(asyncio.TimeoutError):
            asyncio.run(release.collect_tool(command, b"", os.environ))

    def test_missing_arguments_emit_error_receipt(self):
        outcome = subprocess.run([sys.executable, "check_release.py"], cwd=EXAMPLE,
                                 capture_output=True, check=False)
        self.assertEqual(outcome.returncode, 2)
        self.assertEqual(json.loads(outcome.stdout)["status"], release.ERROR)
