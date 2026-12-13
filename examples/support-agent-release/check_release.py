"""Check two support-agent release artifacts using the pinned Hermes tools."""

import argparse
import asyncio
import hashlib
import json
import os
import stat
import sys
from contextlib import suppress
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

PASS, HOLD, ERROR = "PASS", "HOLD", "ERROR"
EXIT_CODES = {PASS: 0, HOLD: 1, ERROR: 2}
PINS = {"lintlang": "0.10.0", "hermeneutic": "0.1.17", "PyYAML": "6.0.3"}
TIMEOUT_SECONDS = 15
MAX_INPUT_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 256 * 1024


def package_versions():
    installed = {}
    for package in PINS:
        try:
            installed[package] = version(package)
        except PackageNotFoundError:
            installed[package] = None
    return installed


async def read_output(stream):
    try:
        await stream.readexactly(MAX_OUTPUT_BYTES + 1)
    except asyncio.IncompleteReadError as exc:
        return exc.partial
    raise ValueError(f"Tool output exceeds {MAX_OUTPUT_BYTES} bytes per stream.")


async def discard_output(stream):
    while await stream.read(16 * 1024):
        pass


async def write_input(stream, content):
    try:
        stream.write(content)
        await stream.drain()
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        stream.close()


async def collect_tool(command, content, env):
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    tasks = [asyncio.create_task(operation) for operation in (
        read_output(process.stdout), read_output(process.stderr),
        write_input(process.stdin, content), process.wait(),
    )]
    try:
        stdout, stderr, _, exit_code = await asyncio.wait_for(
            asyncio.gather(*tasks), TIMEOUT_SECONDS,
        )
        return exit_code, stdout, stderr
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        # Drain the transport after stopping the pinned process, including when
        # a pipe paused while its bounded reader was being cancelled.
        await asyncio.gather(
            discard_output(process.stdout), discard_output(process.stderr), process.wait(),
        )


def run_tool(tool, args, content):
    suffix = ".exe" if os.name == "nt" else ""
    launcher = Path(sys.executable).parent / f"{tool}{suffix}"
    child_env = {
        key: value for key, value in os.environ.items()
        if not key.startswith("HERMENEUTIC_TELEMETRY")
        and key not in {"PYTHONHOME", "PYTHONPATH"}
    }
    child_env["PYTHONIOENCODING"] = "utf-8"
    try:
        return asyncio.run(collect_tool((str(launcher), *args), content, child_env))
    except (OSError, asyncio.TimeoutError, ValueError) as exc:
        detail = str(exc) or f"timed out after {TIMEOUT_SECONDS} seconds"
        raise ValueError(f"{tool} could not run: {detail}") from exc


def scan_instructions(instructions, content):
    virtual_path = f"--stdin-filename={instructions}"
    exit_code, stdout, stderr = run_tool(
        "lintlang", ("scan", "--format", "json", "--fail-on", "review", virtual_path, "-"),
        content,
    )
    try:
        reports = json.loads(stdout)
    except (json.JSONDecodeError, UnicodeError):
        diagnostic = (stderr.strip() or stdout.strip()).decode("utf-8", "replace")
        return ERROR, {"exit_code": exit_code, "diagnostic": diagnostic}
    if not isinstance(reports, list) or len(reports) != 1 or not isinstance(reports[0], dict):
        return ERROR, {"exit_code": exit_code, "diagnostic": "Expected one lint report."}

    report = reports[0]
    evidence = {"exit_code": exit_code, "report": report}
    expected = {
        ("PASS", 0): PASS,
        ("REVIEW", 1): HOLD,
        ("FAIL", 1): HOLD,
    }
    counts = report.get("inspected")
    if (
        report.get("input_error") or report.get("skipped")
        or report.get("not_inspected") != []
        or not isinstance(counts, dict)
        or not all(type(n) is int and n >= 0 for n in counts.values())
        or not any(counts.values())
    ):
        return ERROR, evidence
    return expected.get((report.get("verdict"), exit_code), ERROR), evidence


def review_draft(_draft, content):
    if not content.decode("utf-8").strip():
        return ERROR, {"diagnostic": "Response draft is empty."}

    exit_code, stdout, stderr = run_tool("hermeneutic", ("gate",), content)
    report = stdout.decode("utf-8")
    lines = report.splitlines()
    heading = lines[0].split(maxsplit=1)[0] if lines and lines[0].strip() else ""
    expected = {("PASS", 0): PASS, ("RISK", 0): PASS, ("RISK", 1): HOLD}
    status = expected.get((heading, exit_code), ERROR)
    return status, {
        "exit_code": exit_code,
        "advisory": heading == "RISK" and exit_code == 0,
        "report": report.strip(),
        "diagnostic": stderr.decode("utf-8", "replace").strip(),
    }


def snapshot(artifact):
    try:
        fd = os.open(artifact, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise ValueError("Expected a regular input file.")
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
