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
