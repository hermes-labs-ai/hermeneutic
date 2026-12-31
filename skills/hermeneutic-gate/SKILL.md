---
name: hermeneutic-gate
description: >-
  Run the hermeneutic deterministic English drift gate on an assistant draft
  before sending it when the draft contains numeric claims, completion language,
  universal quantifiers, or a summary of delegated work.
compatibility: Requires Python 3.10+ and the hermeneutic CLI on PATH.
---

# Hermeneutic gate

Check the wording of an English draft locally. This skill needs no chat logs,
correction store or model.

## First use

The skill supplies instructions. Run `hermeneutic --help` in the agent's shell
to check for the CLI. If it is missing, the following setup uses Python 3.10+
and a new virtual environment on macOS or Linux.

```bash
python3 -m venv .venv-gate
. .venv-gate/bin/activate
python -m pip install hermeneutic==0.1.17
```

Run this check in the same shell. In a fresh session, activate the environment
again or use the full path to its `bin/hermeneutic` executable.

```bash
printf '%s\n' 'Draft ready for review.' | hermeneutic gate
```

Expect `PASS` and exit status `0`. If the command cannot run, report that the
check was skipped.

## Workflow

1. Identify the exact draft that is about to be sent.
2. Run `hermeneutic gate` with the draft on standard input, for example:

   ```bash
   printf '%s' "$DRAFT" | hermeneutic gate
   ```

3. Inspect the printed verdict as well as the exit code. A low-severity
   `RISK` is advisory and exits 0; medium- and high-severity `RISK` exits 1.
4. If the draft is held, add the missing evidence, hedge the claim, or remove
   the unverifiable text before sending it.

The gate is advisory and does not edit the draft or call an LLM. Do not treat a
pass as proof that a draft is correct, complete, safe, or free of novel drift.
It checks English surface patterns only and does not replace human review.

Use this skill especially when the draft contains numeric claims, says that
work is done or shipped, uses words such as “every” or “always”, or summarizes
work completed by another agent.
