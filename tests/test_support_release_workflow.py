"""Contract and behavior checks for the reusable support-agent release workflow.

The behavior tests run the workflow's own check-step script with a stand-in
runner, so they exercise the exact bytes GitHub Actions executes without
installing the pinned tools.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).parents[1]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
REUSABLE = WORKFLOWS / "support-agent-release.yml"
EXAMPLE = WORKFLOWS / "support-agent-release-example.yml"
SECRET_PHRASE = "completed 12 delivery checks"

# The source distribution omits .github entirely. A repository checkout that
# lost only the workflow file still runs, and fails, these tests.
pytestmark = pytest.mark.skipif(
    not (REPO_ROOT / ".github").is_dir(), reason="repository workflow contract is not part of the source distribution"
)


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _triggers(workflow: dict) -> dict:
    # PyYAML reads the bare `on` key as boolean True.
    return workflow.get("on", workflow.get(True))


def _check_step() -> dict:
    steps = _load(REUSABLE)["jobs"]["check"]["steps"]
    return next(step for step in steps if step.get("id") == "check")


def _action_refs(workflow: dict) -> list[str]:
    refs = []
    for job in workflow["jobs"].values():
        refs += [ref for ref in [job.get("uses"), *(s.get("uses") for s in job.get("steps", []))] if ref]
    return refs


def test_reusable_workflow_is_call_only_pinned_and_read_only():
    workflow = _load(REUSABLE)
    triggers = _triggers(workflow)
    assert list(triggers) == ["workflow_call"]
    call = triggers["workflow_call"]
    assert "secrets" not in call
    assert set(call["inputs"]) == {"instructions", "draft", "fail-on-hold", "upload-receipt"}
    assert call["inputs"]["upload-receipt"]["default"] is False
    assert call["inputs"]["fail-on-hold"]["default"] is True

    assert workflow["permissions"] == {"contents": "read"}
    job = workflow["jobs"]["check"]
    assert job["permissions"] == {"contents": "read"}
    # A setup failure before the check step still reports a documented status.
    assert job["outputs"]["status"] == "${{ steps.check.outputs.status || 'ERROR' }}"

    refs = _action_refs(workflow)
    assert refs and all(re.fullmatch(r"[^@\s]+@[0-9a-f]{40}", ref) for ref in refs)
    checkouts = [step for step in job["steps"] if str(step.get("uses", "")).startswith("actions/checkout@")]
    assert len(checkouts) == 2
    assert all(step["with"]["persist-credentials"] is False for step in checkouts)
    runner = next(step for step in checkouts if step["with"].get("repository") == "hermes-labs-ai/hermeneutic")
    assert re.fullmatch(r"[0-9a-f]{40}", runner["with"]["ref"])

    text = REUSABLE.read_text(encoding="utf-8")
    assert "secrets." not in text and "secrets:" not in text
    for step in job["steps"]:
        assert "${{" not in step.get("run", ""), f"step {step.get('name')} interpolates into its script"
    install = next(step for step in job["steps"] if step.get("name") == "Install hash-locked tools")["run"]
    assert "--require-hashes" in install and "--only-binary=:all:" in install
    assert len(re.findall(r"==\S+ --hash=sha256:[0-9a-f]{64}", install)) == 3


def test_example_caller_is_read_only_and_checks_each_documented_outcome():
    workflow = _load(EXAMPLE)
    assert workflow["permissions"] == {"contents": "read"}
    calls = {name: job for name, job in workflow["jobs"].items() if "uses" in job}
    assert {job["uses"] for job in calls.values()} == {"./.github/workflows/support-agent-release.yml"}
    pairs = {(job["with"]["instructions"].split("/")[-2], job["with"]["draft"].split("/")[-2]) for job in calls.values()}
    assert pairs == {("good", "good"), ("bad", "good"), ("good", "bad"), ("bad", "bad")}
    for job in calls.values():
        for key in ("instructions", "draft"):
            assert (REPO_ROOT / job["with"][key]).is_file()


def _stand_in_runner(tmp_path: Path, stdout: str, exit_code: int) -> Path:
    runner = tmp_path / "runner.py"
    calls = tmp_path / "runner-calls.json"
    runner.write_text(
        "import json, os, sys\n"
        f"open({str(calls)!r}, 'a').write(json.dumps([os.getcwd(), sys.argv[1:]]) + '\\n')\n"
        f"sys.stdout.write({stdout!r})\n"
        f"sys.exit({exit_code})\n",
        encoding="utf-8",
    )
    return runner


def _receipt(status: str, instructions: str = "PASS", draft: str = "PASS") -> str:
    draft_report = {
        "PASS": "PASS",
        "HOLD": f"RISK \u2014 highest severity: high\n  [high] completion_with_number: '{SECRET_PHRASE}'\n"
        "    why: Completion verb co-occurs with a numeric claim.",
        # Hermeneutic 0.1.15 spells medium severity as "med".
        "MED": f"RISK \u2014 highest severity: med\n  [med] unhedged_certainty: '{SECRET_PHRASE}'\n"
        "    why: Unhedged certainty.",
    }[draft]
    draft_status = "HOLD" if draft == "MED" else draft
    lint_report = {
        "verdict": "PASS" if instructions == "PASS" else "REVIEW",
        "structural_findings": [] if instructions == "PASS" else [
            {"code": "H6", "severity": "medium", "line": 1, "evidence": SECRET_PHRASE},
        ],
    }
    return json.dumps({
        "schema_version": 1,
        "packages": {"lintlang": "0.9.0", "hermeneutic": "0.1.15", "PyYAML": "6.0.3"},
        "status": status,
        "checks": {
            "instructions": {"artifact": "AGENTS.md", "sha256": "a" * 64, "status": instructions,
                             "exit_code": 0 if instructions == "PASS" else 1, "report": lint_report},
            "draft": {"artifact": "draft.md", "sha256": "b" * 64, "status": draft_status, "advisory": False,
                      "exit_code": 0 if draft == "PASS" else 1, "report": draft_report, "diagnostic": ""},
        },
    })


@pytest.fixture
def caller(tmp_path):
    root = tmp_path / "caller"
    (root / "support").mkdir(parents=True)
    (root / "AGENTS.md").write_text("Answer support questions.\n", encoding="utf-8")
    (root / "support" / "draft one.md").write_text(f"I {SECRET_PHRASE}.\n", encoding="utf-8")
    return root


def _run_step(tmp_path, caller, runner, instructions="AGENTS.md", draft="support/draft one.md", **flags):
    script = tmp_path / "step.py"
    script.write_text(_check_step()["run"], encoding="utf-8")
    outputs, summary = tmp_path / "github-output", tmp_path / "step-summary"
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(tmp_path),
        "RELEASE_CHECK_INSTRUCTIONS": instructions,
        "RELEASE_CHECK_DRAFT": draft,
        "RELEASE_CHECK_FAIL_ON_HOLD": flags.get("fail_on_hold", "true"),
        "RELEASE_CHECK_UPLOAD": flags.get("upload", "false"),
        "RELEASE_CHECK_ROOT": str(caller),
        "RELEASE_CHECK_RUNNER": str(runner),
        "RELEASE_CHECK_PYTHON": sys.executable,
        "RELEASE_CHECK_OUTPUT": str(tmp_path / "receipt"),
        "GITHUB_OUTPUT": str(outputs),
        "GITHUB_STEP_SUMMARY": str(summary),
    }
    completed = subprocess.run([sys.executable, "-I", str(script)], env=env, capture_output=True, text=True)
    parsed = dict(line.split("=", 1) for line in outputs.read_text().splitlines()) if outputs.exists() else {}
    return completed, parsed, summary.read_text() if summary.exists() else ""


def test_step_declares_the_isolated_python_shell():
    assert _check_step()["shell"] == "python -I {0}"


def test_pass_runs_runner_with_separated_relative_paths(tmp_path, caller):
    runner = _stand_in_runner(tmp_path, _receipt("PASS"), 0)
    completed, outputs, summary = _run_step(tmp_path, caller, runner)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert outputs["status"] == "PASS"
    assert re.fullmatch(r"support-agent-release-receipt-[0-9a-f]{12}-[0-9a-f]{8}", outputs["receipt-name"])
    cwd, argv = json.loads((tmp_path / "runner-calls.json").read_text())
    assert Path(cwd).resolve() == caller.resolve()
    assert argv == ["--", "AGENTS.md", "support/draft one.md"]
    assert "### Support-agent release check: PASS" in summary
    assert (tmp_path / "receipt" / "receipt.json").read_text() == _receipt("PASS")


def test_each_invocation_names_its_receipt_uniquely(tmp_path, caller):
    runner = _stand_in_runner(tmp_path, _receipt("PASS"), 0)
    first, first_outputs, _ = _run_step(tmp_path, caller, runner, upload="true")
    _, second_outputs, _ = _run_step(tmp_path, caller, runner, upload="true")
    assert first_outputs["receipt-name"] != second_outputs["receipt-name"]
    assert first_outputs["receipt-name"][:42] == second_outputs["receipt-name"][:42]
    assert f"The next step uploads the full receipt as the 7-day artifact {first_outputs['receipt-name']}." in (
        first.stdout
    )


def test_medium_draft_findings_are_listed(tmp_path, caller):
    runner = _stand_in_runner(tmp_path, _receipt("HOLD", draft="MED"), 1)
    completed, outputs, summary = _run_step(tmp_path, caller, runner)
    assert outputs["status"] == "HOLD"
    assert "unhedged_certainty med" in completed.stdout
    assert "unhedged_certainty med" in summary
    assert SECRET_PHRASE not in completed.stdout + summary


@pytest.mark.parametrize(("fail_on_hold", "exit_code"), [("true", 1), ("false", 0)])
def test_hold_reports_codes_without_quoting_inputs(tmp_path, caller, fail_on_hold, exit_code):
    runner = _stand_in_runner(tmp_path, _receipt("HOLD", "HOLD", "HOLD"), 1)
    completed, outputs, summary = _run_step(tmp_path, caller, runner, fail_on_hold=fail_on_hold)
    assert completed.returncode == exit_code
    assert outputs["status"] == "HOLD"
    for shown in (completed.stdout, completed.stderr, summary):
        assert SECRET_PHRASE not in shown
    assert "H6 medium line 1" in completed.stdout
    assert "completion_with_number high" in completed.stdout
    assert "upload-receipt: true" in completed.stdout


def _symlink(link: Path, target: Path, **options) -> None:
    try:
        link.symlink_to(target, **options)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symbolic links are unavailable: {exc}")


@pytest.mark.parametrize("draft", [
    "/etc/hosts", "../caller/AGENTS.md", "support/../AGENTS.md", "./AGENTS.md", "support//draft one.md",
    "-h", "support\\draft one.md", "support/draft\none.md", "draft\u202eone.md", "", "x" * 1025,
    "missing.md", "support", "linked.md",
])
def test_unsafe_or_missing_paths_stop_before_the_runner(tmp_path, caller, draft):
    if draft == "linked.md":
        _symlink(caller / "linked.md", caller / "AGENTS.md")
    runner = _stand_in_runner(tmp_path, _receipt("PASS"), 0)
    completed, outputs, summary = _run_step(tmp_path, caller, runner, draft=draft, upload="true")
    assert completed.returncode == 1
    assert outputs["status"] == "ERROR"
    assert "Input error:" in completed.stdout
    assert "The runner did not write a receipt." in completed.stdout
    assert "### Support-agent release check: ERROR" in summary
    assert not (tmp_path / "runner-calls.json").exists()
    assert not (tmp_path / "receipt").exists()


def test_symlinked_directory_is_not_followed(tmp_path, caller):
    _symlink(caller / "linked", caller / "support", target_is_directory=True)
    runner = _stand_in_runner(tmp_path, _receipt("PASS"), 0)
    completed, outputs, _ = _run_step(tmp_path, caller, runner, draft="linked/draft one.md")
    assert outputs["status"] == "ERROR"
    assert "symbolic link" in completed.stdout
    assert not (tmp_path / "runner-calls.json").exists()


@pytest.mark.parametrize(("stdout", "exit_code"), [
    (_receipt("PASS"), 1),
    (_receipt("HOLD", draft="HOLD"), 0),
    ("usage: check_release.py [-h] instructions draft\n", 0),
    ("", 2),
])
def test_inconsistent_or_missing_receipt_is_an_error(tmp_path, caller, stdout, exit_code):
    runner = _stand_in_runner(tmp_path, stdout, exit_code)
    completed, outputs, _ = _run_step(tmp_path, caller, runner, fail_on_hold="false")
    assert completed.returncode == 1
    assert outputs["status"] == "ERROR"
    assert "without a consistent receipt" in completed.stdout


def test_tool_diagnostics_are_withheld_on_error(tmp_path, caller):
    receipt = json.loads(_receipt("PASS"))
    receipt["status"] = "ERROR"
    receipt["checks"]["draft"].update(status="ERROR", exit_code=2, report="", diagnostic=SECRET_PHRASE)
    runner = _stand_in_runner(tmp_path, json.dumps(receipt), 2)
    completed, outputs, summary = _run_step(tmp_path, caller, runner)
    assert outputs["status"] == "ERROR"
    assert "Tool diagnostics are withheld" in completed.stdout
    assert SECRET_PHRASE not in completed.stdout + summary
