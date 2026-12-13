# A release check for support-agent changes

A support maintainer changes the instructions that guide an agent and a draft answer to a common customer question in the same release. In this example, the agent explains how a CedarDesk workspace admin can verify email notifications. One input contains competing output formats and the other claims delivery checks ran without evidence. The release check reports both in one run.

LintLang checks the agent instructions for structural findings. Hermeneutic checks the English draft for wording that warrants evidence. The fictional [product facts](fixtures/product-facts.md) give the maintainer a source for manual verification. The sample instructions are text fixtures that you pass explicitly to the check.

## Try it

The commands below use the POSIX virtual-environment layout. Use Python 3.10 or newer with a compatible PyYAML wheel for your platform. Check `python3 --version` before creating the environment. If it reports 3.9, use an explicit supported executable such as `python3.14` in the `-m venv` command. Run from this directory. The download needs access to PyPI once. Skip it if you already have a compatible wheelhouse in `wheels/`. Installation from the wheelhouse and both checks can run without network access, credentials, a model, or a local Hermes checkout.

```sh
python3 -m venv .venv
.venv/bin/python -m pip download --only-binary=:all: --dest wheels -r requirements.txt
.venv/bin/python -m pip install --no-index --find-links wheels -r requirements.txt

# Both checks pass. Exit 0.
.venv/bin/python check_release.py fixtures/good/instructions.txt fixtures/good/response.md

# Both checks flag findings. Inspect the JSON report. Exit 1.
.venv/bin/python check_release.py fixtures/bad/instructions.txt fixtures/bad/response.md
```

To check a candidate from your own repo, pass the agent instruction file and a nonempty UTF-8 English draft to the same command. The runner reads each input once before starting either tool and limits each input to 64 KiB. Each tool has a 15-second deadline and a 256 KiB limit on each output stream. Timeouts and oversize output produce an error receipt. The [JSON receipt](example-hold.json) includes the SHA-256 of the bytes reviewed for each artifact. Compare those hashes with the intended release inputs before relying on the receipt. Hermeneutic telemetry is disabled in the child process. Keep receipts for real drafts in the same access scope as the drafts because diagnostics may quote their text.

| Exit | Status | Meaning |
| --- | --- | --- |
| 0 | PASS | Both checks completed under the example policy. Hermeneutic may still include a low-severity advisory. |
| 1 | HOLD | LintLang found an issue at medium severity or higher, or Hermeneutic returned a blocking wording finding. Check the evidence and rerun after a revision. |
| 2 | ERROR | Setup, input, or tool execution prevented a decision. Fix the error and rerun. |

A partial instruction scan returns ERROR even when the inspected portion passes. Check `checks.instructions.report.not_inspected` in the local receipt for skipped content. Resolve the gap and run the check again. A missing coverage list or an empty inspection count also prevents a release decision.

The four fixture pairings isolate each check.

| Instructions | Draft | Result |
| --- | --- | --- |
| Good | Good | PASS |
| Bad | Good | HOLD, instructions |
| Good | Bad | HOLD, draft |
| Bad | Bad | HOLD, both checks |

For this fixture, `Test email sent` means the system queued a test. The workspace admin confirms delivery in their own inbox. Review the product facts separately before sending a draft. These tools flag structural defects and risky wording. The maintainer still verifies the procedure, checks claims against actual evidence, and decides whether to release.

## Run it on pull requests

Call the reusable workflow from your repository to run the same check when a pull request changes the agent instructions or the draft. Replace `COMMIT_SHA` with a full 40-character commit from this repository's `main` branch, such as the first field printed by `git ls-remote https://github.com/hermes-labs-ai/hermeneutic refs/heads/main`. The pin fixes the workflow, the runner, and the tool versions until you change it.

```yaml
name: Support-agent release check

on:
  pull_request:
    paths:
      - AGENTS.md
      - support/drafts/email-notifications.md

permissions:
  contents: read

jobs:
  release-check:
    uses: hermes-labs-ai/hermeneutic/.github/workflows/support-agent-release.yml@COMMIT_SHA
    with:
      instructions: AGENTS.md
      draft: support/drafts/email-notifications.md
```

| Input | Default | Meaning |
| --- | --- | --- |
| `instructions` | Required | Repository-relative path to the agent instruction file. |
| `draft` | Required | Repository-relative path to a nonempty UTF-8 English response draft. |
| `fail-on-hold` | `true` | Set to `false` to report HOLD without failing the job. ERROR always fails the job. |
| `upload-receipt` | `false` | Upload the full JSON receipt as an artifact kept for 7 days. |

The `status` output is `PASS`, `HOLD`, or `ERROR`, with the exit meanings above. The job runs on `ubuntu-24.04` with Python 3.12. It checks out your repository without saved credentials, requests only `contents: read`, and uses no secrets, so do not pass `secrets: inherit`. Trigger it from `pull_request` rather than `pull_request_target`. It installs the three pinned wheels from PyPI by SHA-256 hash and runs this directory's `check_release.py` from a fixed commit after verifying its hash.

Each path must be normalized and relative to the repository root. The workflow reports ERROR before either tool runs for an absolute path, an empty, `.` or `..` segment, a leading `-`, a backslash or control character, a symbolic link, or anything other than a regular file.

The log and job summary show each check's status, the input path from your workflow file, the SHA-256 of the reviewed bytes, and finding codes such as `H6 medium` or `completion_with_number high`. They omit tool diagnostics because those can quote the draft. With `upload-receipt: true`, anyone who can read the repository's workflow runs can download the full receipt, so leave it off for drafts that should stay private.

This repository calls the workflow on all four fixture pairings in [`support-agent-release-example.yml`](../../.github/workflows/support-agent-release-example.yml) and compares the results with the table above.

[LintLang 0.10.0](https://pypi.org/project/lintlang/0.10.0/) · [Hermeneutic 0.1.17](https://pypi.org/project/hermeneutic/0.1.17/)
