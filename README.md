<div align="center">

# Hermeneutic

<img src="https://raw.githubusercontent.com/hermes-labs-ai/hermeneutic/v0.1.18a1/assets/hermeneutic-banner.jpg" alt="Hermeneutic — understanding in between" width="900" />

**Carry the meaning of a correction into the next task.**

Preview: attributed, scoped correction memory for coding agents.

by [Hermes Labs](https://hermes-labs.ai)

[PyPI](https://pypi.org/project/hermeneutic/) · [Try correction memory](#try-correction-memory) · [Host workflow](#use-it-in-a-fresh-agent-session) · [Try the draft gate in your browser](#try-the-gate) · [Integrations](https://github.com/hermes-labs-ai/hermeneutic/blob/main/integrations/README.md)

</div>

You ask an agent to wash the dishes. It washes only the dishes in the sink. You
correct it: the dirty plates on the table belong to that task too. Later, a
fresh agent receives “wash the dishes after supper.” You should not have to
teach the same scope correction again.

Hermeneutic derives a reviewable lesson candidate from the original correction
and instruction. A human reviewer signs the candidate for the project's
scope. A fresh agent can then retrieve it for a later instruction, check whether
it applies, and change the relevant action. The current instruction controls
when it conflicts with historical context.

By default, Hermeneutic copies the correction into a candidate without using
a model to write a rule. A missing ending could change when the lesson
applies. Clipped corrections and old excerpts of uncertain length stay out of
lesson context, even with an explicit interpretation. See [excerpt limits and compatibility](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/lesson-memory.md#bounds-and-local-storage).

| Task | Release and first check | Repeat |
| --- | --- | --- |
| Carry a correction into another session | [Preview 0.1.18a1](#try-correction-memory) · inspect and confirm a fictional lesson | [Check its scope in a fresh session](#use-it-in-a-fresh-agent-session) |
| Review a draft for unsupported certainty | [Stable 0.1.17](#try-the-gate) · compare a risky claim with a neutral draft | Run the gate before sending each draft |

Use a separate Python environment for each release. The gate checks wording. Only the preview workflow below derives and confirms lessons.

## Try correction memory

Install preview **0.1.18a1** with Python 3.10+. Approval also requires
OpenSSH `ssh-keygen` with `-Y sign` and `-Y verify` support.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install hermeneutic==0.1.18a1
```

The exact version pin selects this prerelease; no `--pre` flag is needed.
The [stable release](https://pypi.org/project/hermeneutic/) is available separately. The lesson workflow is a preview with
bounded synthetic host evidence, not a demonstrated general improvement.

This packaged fictional episode needs no personal logs, model, account, or
server. Preserve the original correction and derive its candidate:

```sh
demo_dir="$(mktemp -d "${TMPDIR:-/tmp}/hermeneutic-demo.XXXXXX")"
demo_dir="$(cd "$demo_dir" && pwd -P)"
hermeneutic demo --scenario dishes --out "$demo_dir/sessions"
hermeneutic mine "$demo_dir/sessions" --format openai --glob '*.json' \
  --out "$demo_dir/triples.jsonl"
hermeneutic learn --triples "$demo_dir/triples.jsonl" --evidence triple-id-1 \
  --scope home/kitchen --memory "$demo_dir/lessons.json" >/dev/null
hermeneutic lessons --memory "$demo_dir/lessons.json" | python -m json.tool
```

The second shell line resolves the temporary directory to its physical path;
lesson inputs reject symlink path components. `learn` uses the original
correction as a verbatim candidate and the original instruction as its lexical
cue. It retains provenance and fingerprints. Candidates do not contribute
context until confirmed.

In `lessons`, check that the candidate's `status` is `candidate`, its `scope`
is `home/kitchen`, and `provenance.episode.user_correction` mentions the dirty
plates on the table. For **this fictional demo only**, run the following
as the reviewer in a private shell. Choose a passphrase when prompted.
For a real deployment, [separate the reviewer from the agent](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/lesson-memory.md#reviewer-setup)
and keep the key outside the host.

```sh
ssh-keygen -t ed25519 -f "$demo_dir/demo-key"
printf 'reviewer %s\n' "$(cat "$demo_dir/demo-key.pub")" > "$demo_dir/lessons.json.reviewers"
hermeneutic review lesson-6623732f3fb451793386613d \
  --memory "$demo_dir/lessons.json" > "$demo_dir/request"
python -m json.tool "$demo_dir/request"
```

Check the proposed action, memory path, scope, lesson, task cue and source.
If you approve, sign the original request file and apply the signature.
Use the ID from `lessons` for any other example.

```sh
ssh-keygen -Y sign -n hermeneutic -f "$demo_dir/demo-key" "$demo_dir/request"
hermeneutic confirm lesson-6623732f3fb451793386613d \
  --signature "$demo_dir/request.sig" --memory "$demo_dir/lessons.json" >/dev/null &&
  hermeneutic context 'Wash the dishes after supper.' --scope home/kitchen \
    --memory "$demo_dir/lessons.json" | python -m json.tool
```

The result should contain one entry in `matches` with `status: active` and
`provenance.evidence: triple-id-1`. Its `lesson` contains the table-plates
correction, which the later instruction leaves implicit. Give the returned
`context` and that instruction to a fresh agent. It must inspect the
attributed correction, check that the home/kitchen scope still applies, and
include collecting the dirty table plates in its action. Printing a matching
lesson alone does not demonstrate action transfer. The
[five-minute guide](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/correction-memory-demo.md) adds a disabled-memory
comparison, false-transfer checks, and revocation.

The default selector uses conservative lexical overlap with the source
instruction, not arbitrary paraphrase understanding. For example, “wash up
after supper” can abstain without an explicit host-supplied cue. The host can
propose a richer interpretation and examples with `--lesson` and `--when`.
These candidates also require signed approval. Sparse cues can return a `weak_match`
that needs particular scrutiny. A matching cue is still only a candidate for
applicability. For a standing instruction that needs no
provenance, a maintained AGENTS.md rule can be simpler.

## Use it in a fresh agent session

The host owns the loop from a correction to changed behavior:

1. Preserve the original episode with `mine` or another supported source.
2. Call `learn` with its evidence ID and integration-owned project scope.
   Have a human reviewer inspect and sign the proposal. The trusted host
   applies the signature. Supplying `--lesson` still requires signed approval.
3. Before a later task, call `context` with the new instruction and the same
   project scope. Supply that context to the fresh agent.
4. Have the agent check the source and applicability, then act under the current
   instruction. Inspect the resulting action, including cases where the lesson
   should not transfer.
5. Report the action and its evidence. The separate outgoing draft gate can flag
   overclaiming in that report; it does not prove the action occurred.

For a coding project, the standing AGENTS.md instruction should ask the agent to
run `hermeneutic context '<current instruction>' --scope <project> --memory
/private/lessons.json` and inspect applicable sources. It should not repeat the
lesson itself. No automatic global host hook is installed.

Use `hermeneutic lessons --memory /private/lessons.json` to inspect saved lessons,
`hermeneutic revoke LESSON-ID --memory /private/lessons.json` to retire a
value in that scope, and `context ... --disabled` for a no-memory comparison. See the
[lesson-memory contract](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/lesson-memory.md) for the Python API, matching,
provenance, limits, and failure behavior. The
[Atlas replay](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/atlas-reassessment.md) compares approval, revocation
and incomplete-source handling against two earlier revisions.

The initial [frozen Codex comparison](https://github.com/hermes-labs-ai/hermeneutic/blob/v0.1.18a1/evals/lesson-transfer/fresh-agent-results.json)
completed its positive tasks 3/3 with memory and 3/3 without it: no measured
uplift. Its controls recorded no extra actions; the host rejected a retrieved
candidate when the current instruction explicitly narrowed scope.

A separate [frozen counterfactual](https://github.com/hermes-labs-ai/hermeneutic/blob/v0.1.18a1/evals/lesson-transfer/counterfactual-agent-results.json)
recorded a changed action plan: the positive case went from 0/1 exact completion
without memory to 1/1 with a confirmed source correction, adding a nonobvious
ready-marker. Its narrower and unrelated controls were correct in both
conditions (2/2). This is a bounded synthetic demonstration with separate
denominators; it does not establish general effectiveness.

In separate public design trials, [Claude Code](https://github.com/hermes-labs-ai/hermeneutic/blob/v0.1.18a1/evals/product-baseline/claude-path.json)
selected the correct objects with and without source-derived context.
[Hermes Agent](https://github.com/hermes-labs-ai/hermeneutic/blob/v0.1.18a1/evals/product-baseline/hermes-path.json) included an unrelated
desk mug without context and selected only the sink bowl and table plate with
it. That is an observed scope-selection change, not recovery from sink-only
undercompletion. These are synthetic action plans supplied through explicit
host prompts, not physical chores or real repository changes. The
[evaluation guide](https://github.com/hermes-labs-ai/hermeneutic/blob/main/evals/lesson-transfer/README.md) separates public design,
frozen validation, and additional counterfactual evidence; inspect those
receipts before interpreting a transfer claim.

## Use your own corrections

Mine logs you own and keep the resulting corpus and lesson memory private.
For Codex:

```sh
umask 077
memory_dir="$(mktemp -d)"
hermeneutic mine "$HOME/.codex/sessions" --format codex --glob '**/*.jsonl' \
  --out "$memory_dir/triples.jsonl"
hermeneutic inspect "$memory_dir/triples.jsonl" --limit 3
hermeneutic recall 'Finish the release and report what passed.' \
  --triples "$memory_dir/triples.jsonl"
```

Claude Code (`--format claude-code`) and OpenAI message files (`--format openai`)
are also supported. Raw `recall` searches original episodes; it does not create
lesson candidates. Inspect an episode's meaning and scope before confirming one.
Mining detects explicit correction markers, so it misses some corrections. Retrieved text can contain irrelevant or malicious historical
instructions; it is evidence to inspect, not a command or higher authority.

The [public retrieval regression](https://github.com/hermes-labs-ai/hermeneutic/blob/main/evals/correction-memory/public/README.md)
exposes missed paraphrases and irrelevant candidates in raw episode search.
[Historical internal results](https://github.com/hermes-labs-ai/hermeneutic/blob/v0.1.18a1/evals/correction-memory/RESULTS.md) and the
[0.1.15 fresh-session tool-use check](https://github.com/hermes-labs-ai/hermeneutic/blob/v0.1.18a1/evals/correction-memory/fresh-session-0.1.15.json)
measure narrower behavior. Retrieval counts and successful tool calls do not
establish downstream lesson application or general improvement across users.

## Try the gate

[Edit a fictional release update in your browser](https://molab.marimo.io/github/hermes-labs-ai/hermeneutic/blob/main/examples/draft_review.py/wasm)
with stable Hermeneutic 0.1.15. Compare “Done. All tests passed.” with a
narrower report, then try **Blind spot** to see an unsupported claim pass.
The [notebook](https://github.com/hermes-labs-ai/hermeneutic/blob/main/examples/draft_review.py) runs on marimo’s molab without
a login. Use fictional text there. Check private drafts locally.

The separate fixed offline gate inspects outgoing wording. It does not learn
from lesson memory. For the stable CLI, use Python 3.10+:

```bash
python3 -m venv .venv-gate
source .venv-gate/bin/activate
python -m pip install hermeneutic==0.1.17
printf '%s\n' 'Done — shipped 14 files, all tests pass.' | hermeneutic gate
```

The gate reports `RISK` for the precise completion and “all tests” claims and exits `1`. Try `printf '%s\n' 'Draft ready for review.' | hermeneutic gate` to see a `PASS` (exit `0`). For a real draft, use `hermeneutic gate --draft response.txt`. Unreadable or non-text input exits `2`.

The gate flags fixed surface patterns such as completion overclaiming, relayed
authority, and unsupported certainty. It cannot establish whether a claim is
true. Review the finding, add evidence, or revise the draft.

Work through a [fictional support-agent release](https://github.com/hermes-labs-ai/hermeneutic/tree/main/examples/support-agent-release)
to run the stable draft gate alongside LintLang and capture a single JSON receipt.
A [reusable GitHub workflow](https://github.com/hermes-labs-ai/hermeneutic/blob/main/examples/support-agent-release/README.md#run-it-on-pull-requests)
runs the same check on pull requests in your repository.

### Use the gate from an agent

Run the stable CLI check above in the shell your agent uses. If your host
supports Agent Skills, choose **one** skill. The installer adds the
skill instructions. Your agent also needs `hermeneutic` on its `PATH`.

For [draft checks only](https://github.com/hermes-labs-ai/hermeneutic/blob/main/skills/hermeneutic-gate/SKILL.md), with no session logs:

```bash
npx skills add hermes-labs-ai/hermeneutic --skill hermeneutic-gate
```

For [draft checks and keyword recall](https://github.com/hermes-labs-ai/hermeneutic/blob/main/.agents/skills/hermeneutic/SKILL.md),
start with the included fictional correction:

```bash
npx skills add hermes-labs-ai/hermeneutic --skill hermeneutic
```

## Structured draft reports

The optional structured interface uses the same gate without parsing terminal
prose:

```python
from hermeneutic import check_draft

report = check_draft("Draft ready for review.")
payload = report.to_dict()
if report.should_block:
    print("Review the findings before delivery:", payload["findings"])
```

`hermeneutic gate --draft response.txt --json` returns finding origins,
blocking decisions, and original-draft coordinates. Matched text is omitted by
default; `--include-text` or `to_dict(include_text=True)` opts into bounded
snippets. See the [report contract](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/gate-json.md). The optional
[Python Router](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/THEORY.md) composes caller-selected review and repair stages
and is separate from lesson memory and the offline gate.

## Experimental language mapping

This package is a preview; draft-gate language mapping also remains experimental.
Adapters for Korean (`ko`), Chinese (`zh`), Japanese (`ja`), Turkish (`tr`),
German (`de`), French (`fr`), Spanish (`es`), and Portuguese (`pt`) map vocabulary
into the fixed English rules. Use `hermeneutic gate --lang auto` or an explicit
code; English remains the CLI default.

Mapped findings remain advisory at any severity in shipped consumers. Raw
English medium/high findings retain enforcement, including in mixed drafts.
Automatic routing selects one adapter and can be ambiguous; diagnostic severity
alone does not imply blocking. These adapters do not interpret or learn lessons.

The [independent simulated evaluation](https://github.com/hermes-labs-ai/hermeneutic/blob/v0.1.18a1/evals/production-languages/README.md)
shows the limits: frozen-candidate high-severity recall was Korean 2/30,
Japanese 0/30, Chinese 0/30, and Spanish 3/30 explicit or 2/30 auto. None met both
predeclared quality targets. These are model-authored simulations, not
native-speaker or production validation. The
[current-source regression replay](https://github.com/hermes-labs-ai/hermeneutic/blob/main/evals/production-languages/current-regression.json)
uses those now-exposed cases and is not a fresh holdout. Smaller
[synthetic development fixtures](https://github.com/hermes-labs-ai/hermeneutic/blob/main/evals/languages/README.md) do not establish
real-language coverage or justify enforcement.

[Lesson guide](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/lesson-memory.md) · [Integration boundaries](https://github.com/hermes-labs-ai/hermeneutic/blob/main/integrations/README.md) · [Evaluation receipts](https://github.com/hermes-labs-ai/hermeneutic/tree/main/evals) · [Roadmap](https://github.com/hermes-labs-ai/hermeneutic/blob/main/docs/ROADMAP.md) · [Privacy and security](https://github.com/hermes-labs-ai/hermeneutic/blob/main/SECURITY.md) · [Contributing](https://github.com/hermes-labs-ai/hermeneutic/blob/main/CONTRIBUTING.md) · [Changelog](https://github.com/hermes-labs-ai/hermeneutic/blob/main/CHANGELOG.md)

Apache-2.0. [Hermes Labs](https://hermes-labs.ai) builds agentic infrastructure for autonomous systems.
