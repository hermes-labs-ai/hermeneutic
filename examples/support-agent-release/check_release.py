"""Check two support-agent release artifacts using the pinned Hermes tools."""

import argparse
import json
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

PASS, HOLD, ERROR = "PASS", "HOLD", "ERROR"
EXIT_CODES = {PASS: 0, HOLD: 1, ERROR: 2}
PINS = {"lintlang": "0.9.0", "hermeneutic": "0.1.15", "PyYAML": "6.0.3"}
TIMEOUT_SECONDS = 15
TOOL_ARGS = {
    "lintlang": ("scan", "--format", "json", "--fail-on", "review", "--"),
    "hermeneutic": ("gate",),
}


def package_versions():
    installed = {}
    for package in PINS:
        try:
            installed[package] = version(package)
        except PackageNotFoundError:
            installed[package] = None
    return installed


def run_tool(tool, artifact):
    command = Path(sys.executable).parent / tool
    artifact_arg = str(artifact)
    if tool == "lintlang" and artifact_arg == "-":
        artifact_arg = "./-"
    if tool == "hermeneutic":
        artifact_arg = f"--draft={artifact_arg}"
    try:
        return subprocess.run(
            [str(command), *TOOL_ARGS[tool], artifact_arg],
            shell=False,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
        raise ValueError(f"{tool} could not run: {exc}") from exc


def scan_instructions(instructions):
    result = run_tool("lintlang", instructions)
    try:
        reports = json.loads(result.stdout)
    except json.JSONDecodeError:
        return ERROR, {"exit_code": result.returncode, "diagnostic": result.stderr.strip()}
    if not isinstance(reports, list) or len(reports) != 1 or not isinstance(reports[0], dict):
        return ERROR, {"exit_code": result.returncode, "diagnostic": "Expected one lint report."}

    report = reports[0]
    evidence = {"exit_code": result.returncode, "report": report}
    expected = {
        ("PASS", 0): PASS,
        ("REVIEW", 1): HOLD,
        ("FAIL", 1): HOLD,
    }
    if report.get("input_error") or report.get("skipped"):
        return ERROR, evidence
    return expected.get((report.get("verdict"), result.returncode), ERROR), evidence


def review_draft(draft):
    if not draft.read_text(encoding="utf-8").strip():
        return ERROR, {"diagnostic": "Response draft is empty."}

    result = run_tool("hermeneutic", draft)
    lines = result.stdout.splitlines()
    heading = lines[0].split(maxsplit=1)[0] if lines and lines[0].strip() else ""
    expected = {("PASS", 0): PASS, ("RISK", 0): PASS, ("RISK", 1): HOLD}
    status = expected.get((heading, result.returncode), ERROR)
    return status, {
        "exit_code": result.returncode,
        "advisory": heading == "RISK" and result.returncode == 0,
        "report": result.stdout.strip(),
        "diagnostic": result.stderr.strip(),
    }


def check(checker, artifact):
    try:
        if not artifact.is_file():
            raise ValueError("Expected a regular input file.")
        status, evidence = checker(artifact)
    except (OSError, UnicodeError, ValueError) as exc:
        status, evidence = ERROR, {"diagnostic": str(exc)}
    return {"artifact": str(artifact), "status": status, **evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instructions", type=Path, help="Agent instruction file, such as AGENTS.md")
    parser.add_argument("draft", type=Path, help="Nonempty UTF-8 English response draft")
    args = parser.parse_args()

    installed = package_versions()
    report = {"schema_version": 1, "packages": installed}
    if installed != PINS:
        report.update(status=ERROR, diagnostic="Install the exact versions in requirements.txt.")
    else:
        checks = {
            "instructions": check(scan_instructions, args.instructions),
            "draft": check(review_draft, args.draft),
        }
        report.update(
            status=max((entry["status"] for entry in checks.values()), key=EXIT_CODES.get),
            checks=checks,
        )

    print(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True))
    return EXIT_CODES[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
