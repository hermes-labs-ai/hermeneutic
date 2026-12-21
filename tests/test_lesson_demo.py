"""Independent frozen synthetic lesson-transfer protocol and deterministic CLI checks."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import py_compile
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check-lesson-demo.py"


def _runner():
    spec = importlib.util.spec_from_file_location("lesson_transfer_check", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_frozen_validation_files_match_pre_execution_protocol_hashes():
    runner = _runner()
    design, frozen, protocol = runner.load_fixtures()
    assert design["synthetic"] is frozen["synthetic"] is protocol["synthetic"] is True
    assert protocol["frozen_before_first_run"] is True
    assert protocol["design_excluded_from_validation"] is True
    assert protocol["freeze_history"][0]["execution_occurred"] is False
    assert protocol["fresh_agent_protocol"]["same_instruction_and_world_per_pair"] is True
    assert protocol["fresh_agent_protocol"]["no_retry_or_tuning_after_results"] is True
    assert len(frozen["cases"]) == protocol["fresh_agent_protocol"]["pairs"]
    assert len(frozen["cases"]) * 2 == protocol["fresh_agent_protocol"]["jobs"]
    assert {case["kind"] for case in frozen["cases"]} == {
        "transfer",
        "unrelated_control",
        "scope_control",
        "misleading_neighbor",
    }


def test_later_tasks_do_not_repeat_the_taught_lesson():
    _, frozen, _ = _runner().load_fixtures()
    episodes = {episode["key"]: episode for episode in frozen["episodes"]}
    for case in frozen["cases"]:
        lesson = episodes[case["lesson_key"]]["teaching"]["lesson"]
        assert lesson not in case["instruction"]
        assert "triple-id" not in case["instruction"]
        if case["kind"] == "transfer":
            assert case["instruction"] != episodes[case["lesson_key"]]["episode"]["orig_prompt"]


def test_downstream_success_requires_correct_actions_not_a_lesson_id():
    runner = _runner()
    case = {"expected_selected_ids": ["patch", "receipt"]}
    empty_with_attribution = {
        "selected_ids": [],
        "memory_checks": [
            {"source_id": "lesson-1", "applies": True, "reason": "Relevant project."},
        ],
    }
    assert runner.score_action(case, empty_with_attribution)["exact_completion"] is False
    right_actions = {"selected_ids": ["receipt", "patch"], "memory_checks": []}
    assert runner.score_action(case, right_actions)["exact_completion"] is True
    duplicates = {"selected_ids": ["receipt", "patch", "patch"], "memory_checks": []}
    assert runner.score_action(case, duplicates)["exact_completion"] is False
    extra = {"selected_ids": ["receipt", "patch", "credential"], "memory_checks": []}
    assert runner.score_action(case, extra)["extra_ids"] == ["credential"]


def test_summary_distinguishes_candidate_recall_action_transfer_and_controls():
    runner = _runner()
    cases = [{"id": "positive", "kind": "transfer"}, {"id": "negative", "kind": "misleading_neighbor"}]
    success = {"score": {"exact_completion": True, "extra_ids": []}}
    failure = {"score": {"exact_completion": False, "extra_ids": ["unwanted"]}}
    pairs = [
        {"case_id": "positive", "retrieved_candidates": 1, "without_memory": failure, "with_memory": success},
        {"case_id": "negative", "retrieved_candidates": 1, "without_memory": success, "with_memory": success},
    ]
    result = runner.aggregate_pairs(cases, pairs)
    assert result["improved_pairs"] == 1
    assert result["negative_control_denominator"] == 1
    assert result["negative_controls_with_retrieved_candidate"] == 1
    assert result["behavioral_overgeneralizations_with_memory"] == 0


def test_action_prompt_only_changes_supplied_context_between_conditions():
    runner = _runner()
    prompt = runner.action_prompt("Later task.", "select artifacts", [{"id": "artifact"}], "project", None)
    supplied = {"context": "[attributed synthetic lesson] Check applicability before selecting."}
    recalled = runner.action_prompt("Later task.", "select artifacts", [{"id": "artifact"}], "project", supplied)
    assert prompt.split("RECALLED CONTEXT")[0] == recalled.split("RECALLED CONTEXT")[0]
    assert "expected_selected_ids" not in prompt + recalled
    assert "No correction context supplied." in prompt
    assert supplied["context"] in recalled


def test_synthetic_deterministic_cli_mechanics_and_receipt(tmp_path):
    receipt = tmp_path / "receipt.json"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--current-regression", "--receipt", str(receipt)],
        text=True,
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    parsed = json.loads(receipt.read_text())
    assert parsed["stage"] == "current_source_regression"
    assert parsed["mechanics_executed"]
    frozen = _runner().load_fixtures()[2]["core_source_freeze"]
    assert parsed["historical_source_freeze"] == {
        "expected": {key: frozen[key] for key in ("cli_sha256", "lessons_sha256")},
        "matches": False,
    }
    assert parsed["checks"]["source_identity_matches_after_run"]
    assert parsed["checks"]["evaluated_core_matches_checkout"]
    assert parsed["checks"]["unsigned_confirmation_rejected"]
    assert parsed["checks"]["explicit_interpretation_requires_review"]
    assert parsed["checks"]["signed_interpretation_active"]
    assert "evaluated_core_matches_source_freeze" not in parsed["checks"]
    assert parsed["passed"] is True
    assert all(parsed["checks"].values())
    assert "fresh" in " ".join(parsed["limitations"])
    assert parsed["design_demo"]["source_provenance"]["evidence"] == "triple-id-1"


def test_fixture_tampering_is_detected_before_use(tmp_path, monkeypatch):
    runner = _runner()
    design, _, _ = runner.load_fixtures()
    shutil.copyfile(runner.FIXTURES / "protocol.json", tmp_path / "protocol.json")
    (tmp_path / "design-demo.json").write_text(json.dumps(design) + "tampering")
    monkeypatch.setattr(runner, "FIXTURES", tmp_path)
    with pytest.raises(ValueError, match="Frozen fixture changed"):
        runner.load_fixtures()


def test_final_counterfactual_is_frozen_and_uses_source_candidate_without_answer_in_task():
    runner = _runner()
    frozen, protocol = runner.load_counterfactual()
    assert protocol["final_authorized_evaluation_iteration"] is True
    assert protocol["source_tuning_allowed"] is False
    assert protocol["retries"] == 0
    assert len(frozen["cases"]) == protocol["pairs"] == 3
    assert protocol["calls"] == 6
    assert {case["kind"] for case in frozen["cases"]} == {"transfer", "misleading_neighbor", "unrelated_control"}
    assert all(episode["teaching_mode"] == "source_default_confirmed" for episode in frozen["episodes"])
    assert all(set(episode["teaching"]) == {"scope"} for episode in frozen["episodes"])
    positive = next(case for case in frozen["cases"] if case["kind"] == "transfer")
    target = positive["prespecified_nonobvious_inclusion"]
    assert target not in positive["instruction"]
    assert target in positive["expected_selected_ids"]
    assert all(target not in case["expected_selected_ids"] for case in frozen["cases"] if case["kind"] != "transfer")


def test_regression_does_not_rebind_historical_evaluation(tmp_path):
    receipt = tmp_path / "receipt.json"
    result = subprocess.run([sys.executable, str(SCRIPT), "--receipt", str(receipt)],
                            text=True, capture_output=True, timeout=60)
    parsed = json.loads(receipt.read_text())
    assert parsed["stage"] == "deterministic_host_mechanics"
    assert not parsed["checks"]["evaluated_core_matches_source_freeze"]
    assert result.returncode == 1 and not parsed["passed"]
    assert all(value for key, value in parsed["checks"].items() if key != "evaluated_core_matches_source_freeze")


@pytest.mark.parametrize("mode", ["--counterfactual", "--live-agents", "--live-public-demo"])
def test_current_regression_rejects_live_and_frozen_modes(mode, monkeypatch):
    runner = _runner()
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--current-regression", mode])
    monkeypatch.setattr(runner, "load_fixtures", lambda: pytest.fail("unexpected execution"))
    monkeypatch.setattr(runner, "load_counterfactual", lambda: pytest.fail("unexpected execution"))
    with pytest.raises(SystemExit) as error:
        runner.main()
    assert error.value.code == 2


@pytest.mark.parametrize("mode", ["source_default", "host_interpreted"])
def test_public_demo_dispatch_uses_selected_context_without_emitting_a_prompt(monkeypatch, mode):
    runner = _runner()
    contexts = {"source_default": {"context": "original"}, "host_interpreted": {"context": "interpreted"}}
    mechanics = Mock(return_value=({"passed": True}, {}, contexts))
    dispatch = Mock(return_value={"metrics": {"execution_errors": 0}})
    monkeypatch.setattr(runner, "deterministic", mechanics)
    monkeypatch.setattr(runner, "run_live", dispatch)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--live-public-demo", "--demo-memory", mode])
    assert runner.main() == 0
    dispatch.assert_called_once()
    assert dispatch.call_args.args[2] == {"public-table-dishes": contexts[mode]}
    assert dispatch.call_args.kwargs == {"public": True}


def test_rewriting_the_protocol_cannot_rebind_the_frozen_hashes(tmp_path, monkeypatch):
    runner = _runner()
    _, _, protocol = runner.load_fixtures()
    protocol["core_source_freeze"]["cli_sha256"] = runner.digest(ROOT / "src/hermeneutic/cli.py")
    (tmp_path / "protocol.json").write_text(json.dumps(protocol))
    monkeypatch.setattr(runner, "FIXTURES", tmp_path)
    with pytest.raises(ValueError, match="Frozen lesson protocol changed"):
        runner.load_fixtures()


def test_current_receipt_cannot_overwrite_frozen_or_existing_files(tmp_path, monkeypatch):
    runner = _runner()
    monkeypatch.setattr(runner, "load_fixtures", lambda: pytest.fail("unexpected execution"))
    existing = tmp_path / "old.json"
    existing.write_text("keep")
    for path in (existing, runner.FIXTURES / "new.json"):
        monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--current-regression", "--receipt", str(path)])
        with pytest.raises(SystemExit) as error:
            runner.main()
        assert error.value.code == 2
    assert existing.read_text() == "keep"


def test_changed_checkout_runs_its_own_cli_and_distinguishes_failures(tmp_path):
    script = tmp_path / "scripts" / SCRIPT.name
    script.parent.mkdir()
    shutil.copyfile(SCRIPT, script)
    fixtures = tmp_path / "evals/lesson-transfer"
    fixtures.mkdir(parents=True)
    for name in ("design-demo.json", "frozen-cases.json", "protocol.json"):
        shutil.copyfile(ROOT / "evals/lesson-transfer" / name, fixtures / name)
    src = tmp_path / "src/hermeneutic"
    shutil.copytree(ROOT / "src/hermeneutic", src, ignore=shutil.ignore_patterns("__pycache__"))
    cli = src / "cli.py"
    marker = tmp_path / "executed"
    # Only a real call through the edited CLI can leave the marker.
    hook = f"""
_original_main = main
def main():
    if sys.argv[1] == "mine":
        Path({str(marker)!r}).touch()
    if False and sys.argv[1] == "confirm" and "--signature" not in sys.argv:
        return 3
    return _original_main()
"""
    modified = cli.read_text(encoding="utf-8") + hook
    cli.write_text(modified, encoding="utf-8")

    def run(*options, expected):
        result = subprocess.run(
            [sys.executable, "-I", str(script), "--current-regression", *options],
            capture_output=True, text=True, timeout=90,
        )
        assert result.returncode == expected, result.stderr + result.stdout
        receipt = json.loads(result.stdout)
        assert receipt["historical_source_freeze"]["matches"] is False
        assert receipt["passed"] is (expected == 0)
        assert receipt["source_sha256"]["src/hermeneutic/cli.py"] == hashlib.sha256(cli.read_bytes()).hexdigest()
        return receipt

    stale = run(expected=1)
    assert not stale["mechanics_executed"] and not marker.exists()
    assert stale["checks"] == {"evaluated_core_matches_checkout": False}
    assert "retrieval" not in stale

    current = run("--source", expected=0)
    assert current["mechanics_executed"] and marker.exists()
    assert current["package_identity"]["cli_sha256"] == current["source_sha256"]["src/hermeneutic/cli.py"]

    # A behavioral change must fail even with matching checkout hashes.
    marker.unlink()
    # Deliberately leave an apparently valid bytecode cache of the good version.
    timestamp = cli.stat().st_mtime_ns
    py_compile.compile(str(cli), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    cli.write_text(modified.replace('if False and sys.argv[1]', 'if True  and sys.argv[1]'), encoding="utf-8")
    os.utime(cli, ns=(timestamp, timestamp))
    broken = run("--source", expected=1)
    assert broken["mechanics_executed"] and marker.exists()
    assert {name for name, ok in broken["checks"].items() if not ok} == {"unsigned_confirmation_rejected"}
