# A release check for support-agent changes

A support maintainer changes the instructions that guide an agent and a draft answer to a common customer question in the same release. In this example, the agent explains how a CedarDesk workspace admin can verify email notifications. One input contains competing output formats and the other claims delivery checks ran without evidence. The release check reports both in one run.

LintLang checks the agent instructions for structural findings. Hermeneutic checks the English draft for wording that warrants evidence. The fictional [product facts](fixtures/product-facts.md) give the maintainer a source for manual verification. The sample instructions are text fixtures that you pass explicitly to the check.

## Try it

Use CPython 3.10–3.14 with pip on a platform that has a wheel for PyYAML 6.0.3. The example was replayed on macOS arm64 with CPython 3.14. Run from this directory. The download needs access to PyPI once. Skip it if you already have a compatible wheelhouse in `wheels/`. Installation from the wheelhouse and both checks can run without network access, credentials, a model, or a local Hermes checkout.

```sh
python3 -m venv .venv
.venv/bin/python -m pip download --only-binary=:all: --dest wheels -r requirements.txt
.venv/bin/python -m pip install --no-index --find-links wheels -r requirements.txt

# Both checks pass. Exit 0.
.venv/bin/python check_release.py fixtures/good/instructions.txt fixtures/good/response.md

# Both checks flag findings. Inspect the JSON report. Exit 1.
.venv/bin/python check_release.py fixtures/bad/instructions.txt fixtures/bad/response.md
```

To check a candidate from your own repo, pass the agent instruction file and a nonempty UTF-8 English draft to the same command. The runner writes one [JSON receipt](example-hold.json) to stdout, suitable for capturing as a CI artifact. Keep receipts for real drafts in the same access scope as the drafts because diagnostics may quote their text.

| Exit | Status | Meaning |
| --- | --- | --- |
| 0 | PASS | Both checks completed under the example policy. Hermeneutic may still include a low-severity advisory. |
| 1 | HOLD | LintLang found an issue at medium severity or higher, or Hermeneutic returned a blocking wording finding. Check the evidence and rerun after a revision. |
| 2 | ERROR | Setup, input, or tool execution prevented a decision. Fix the error and rerun. |

The four fixture pairings isolate each check.

| Instructions | Draft | Result |
| --- | --- | --- |
| Good | Good | PASS |
| Bad | Good | HOLD, instructions |
| Good | Bad | HOLD, draft |
| Bad | Bad | HOLD, both checks |

For this fixture, `Test email sent` means the system queued a test. The workspace admin confirms delivery in their own inbox. Review the product facts separately before sending a draft. These tools flag structural defects and risky wording. The maintainer still verifies the procedure, checks claims against actual evidence, and decides whether to release.

[LintLang 0.9.0](https://pypi.org/project/lintlang/0.9.0/) · [Hermeneutic 0.1.15](https://pypi.org/project/hermeneutic/0.1.15/)
