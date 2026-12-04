---
name: hermeneutic
description: Check an agent's draft for completion overclaims, unsupported numeric claims, relayed authority, or unhedged certainty. Retrieve original human corrections from local session logs when a later task has similar scope.
license: Apache-2.0
compatibility: Requires Python 3.10+ and the hermeneutic CLI. The draft gate and default keyword recall run offline after installation with no model, account, or third-party runtime dependencies.
---

# Hermeneutic

Install the stable CLI in a virtual environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install 'hermeneutic==0.1.15'
```

## Check a draft before sending

```bash
printf '%s\n' 'Done — shipped 14 files, all tests pass.' | hermeneutic gate
```

This example prints `RISK` and exits `1`. To check a draft saved as a file, run
`hermeneutic gate --draft response.txt`.

Read the verdict and exit status. `PASS` and low-severity `RISK` exit `0`.
Medium- and high-severity findings from the English rules exit `1`. Unreadable
or non-text draft input exits `2`. The gate flags wording patterns. Verify
flagged claims against direct evidence and revise or remove unsupported wording
before sending. Establish factual accuracy and any security guarantees separately.

## Retrieve a correction for a later task

The packaged demo uses fictional session data. Mine it into local JSONL, then
query the saved episodes with a related task:

```bash
demo_dir="$(mktemp -d "${TMPDIR:-/tmp}/hermeneutic.XXXXXXXXXX")"
hermeneutic demo --out "$demo_dir/sessions"
hermeneutic mine "$demo_dir/sessions" --format openai --glob '*.json' \
  --out "$demo_dir/triples.jsonl"
hermeneutic recall 'Prepare a widget service release and summarize the verification results.' \
  --triples "$demo_dir/triples.jsonl" --limit 1
```

Expect `triple-id-1` with the original request, correction, and source. Read the
correction and check its original scope against the current task before acting.
In this example, consult the command output before reporting verification. The
current user's instructions control. Keyword search can miss paraphrases and
return partial matches, so treat results as candidate evidence.

For real work, mine only session logs you have permission to use. See
`hermeneutic mine --help` for supported formats and keep both logs and the
resulting corpus private. Query only the corpus selected for the current task.
The draft gate uses fixed rules independently of the correction corpus.

[Hermeneutic documentation](https://github.com/hermes-labs-ai/hermeneutic#readme)
