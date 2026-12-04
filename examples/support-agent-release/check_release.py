"""Check two support-agent release artifacts using the pinned Hermes tools."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

PASS, HOLD, ERROR = "PASS", "HOLD", "ERROR"
EXIT_CODES = {PASS: 0, HOLD: 1, ERROR: 2}
PINS = {"lintlang": "0.9.0", "hermeneutic": "0.1.15", "PyYAML": "6.0.3"}
TIMEOUT_SECONDS = 15
MAX_INPUT_BYTES = 64 * 1024

def package_versions():
    installed = {}
    for package in PINS:
        try:
            installed[package] = version(package)
        except PackageNotFoundError:
            installed[package] = None
    return installed


def run_tool(tool, args, content):
    suffix = ".exe" if os.name == "nt" else ""
    command = Path(sys.executable).parent / f"{tool}{suffix}"
    child_env = {
        key: value for key, value in os.environ.items()
        if not key.startswith("HERMENEUTIC_TELEMETRY")
    }
    child_env["PYTHONIOENCODING"] = "utf-8"
    try:
        return subprocess.run(
            [str(command), *args],
            shell=False,
            input=content,
            capture_output=True,
            env=child_env,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"{tool} could not run: {exc}") from exc


def scan_instructions(instructions, content):
    virtual_path = f"--stdin-filename={instructions}"
    result = run_tool(
        "lintlang", ("scan", "--format", "json", "--fail-on", "review", virtual_path, "-"),
        content,
    )
    try:
        reports = json.loads(result.stdout)
    except (json.JSONDecodeError, UnicodeError):
        diagnostic = (result.stderr.strip() or result.stdout.strip()).decode("utf-8", "replace")
        return ERROR, {"exit_code": result.returncode, "diagnostic": diagnostic}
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


def review_draft(_draft, content):
    if not content.decode("utf-8").strip():
        return ERROR, {"diagnostic": "Response draft is empty."}

    result = run_tool("hermeneutic", ("gate",), content)
    report = result.stdout.decode("utf-8")
    lines = report.splitlines()
    heading = lines[0].split(maxsplit=1)[0] if lines and lines[0].strip() else ""
    expected = {("PASS", 0): PASS, ("RISK", 0): PASS, ("RISK", 1): HOLD}
    status = expected.get((heading, result.returncode), ERROR)
    return status, {
        "exit_code": result.returncode,
        "advisory": heading == "RISK" and result.returncode == 0,
        "report": report.strip(),
        "diagnostic": result.stderr.decode("utf-8", "replace").strip(),
    }


def snapshot(artifact):
    try:
        if not artifact.is_file():
            raise ValueError("Expected a regular input file.")
        with artifact.open("rb") as source:
            content = source.read(MAX_INPUT_BYTES + 1)
        if len(content) > MAX_INPUT_BYTES:
            raise ValueError(f"Input exceeds {MAX_INPUT_BYTES} bytes.")
        return content, None
    except (OSError, ValueError) as exc:
        return None, str(exc)


def check(checker, artifact, captured):
    content, error = captured
    report = {"artifact": str(artifact)}
    if error is not None:
        return {**report, "status": ERROR, "diagnostic": error}
    report["sha256"] = hashlib.sha256(content).hexdigest()
    try:
        status, evidence = checker(artifact, content)
    except (UnicodeError, ValueError) as exc:
        status, evidence = ERROR, {"diagnostic": str(exc)}
    return {**report, "status": status, **evidence}


class ReceiptArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main():
    parser = ReceiptArgumentParser(description=__doc__)
    parser.add_argument("instructions", type=Path, help="Agent instruction file, such as AGENTS.md")
    parser.add_argument("draft", type=Path, help="Nonempty UTF-8 English response draft")
    installed = package_versions()
    report = {"schema_version": 1, "packages": installed}
    try:
        args = parser.parse_args()
    except ValueError as exc:
        report.update(status=ERROR, diagnostic=str(exc))
        print(json.dumps(report, indent=2, sort_keys=True))
        return EXIT_CODES[ERROR]

    if installed != PINS:
        report.update(status=ERROR, diagnostic="Install the exact versions in requirements.txt.")
    else:
        instructions = snapshot(args.instructions)
        draft = snapshot(args.draft)
        checks = {
            "instructions": check(scan_instructions, args.instructions, instructions),
            "draft": check(review_draft, args.draft, draft),
        }
        report.update(
            status=max((entry["status"] for entry in checks.values()), key=EXIT_CODES.get),
            checks=checks,
        )

    print(json.dumps(report, indent=2, sort_keys=True))
    return EXIT_CODES[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
