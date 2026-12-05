# Hermeneutic × Gemini CLI

## Install the stable extension

With Gemini CLI and Python 3.10 or newer, install the released extension and
check that it is enabled:

```bash
gemini extensions install https://github.com/hermes-labs-ai/hermeneutic --ref v0.1.15
gemini extensions list
```

[Gemini's extension gallery](https://geminicli.com/extensions/) also lists
Hermeneutic. In the December 5 check, the gallery displayed 0.1.16a2. Its
install command and the explicit tag both installed 0.1.15 on Gemini CLI
0.72.0. The
[offline host receipt](../../evals/gemini-cli/stable-0.1.15.json) records the
install and scripted checks. It uses Gemini CLI's fake responses with networking
disabled.

## What the hook reviews

Gemini CLI's native `AfterAgent` hook supplies `prompt_response` after
generation. The root `gemini-extension.json` and `hooks/hooks.json` register
Hermeneutic's deterministic draft check.

The adapter allows responses without findings. On the first response with raw
English findings it requests one evidence-focused revision. On a retry,
`stop_hook_active` bounds the loop. The adapter allows the response and shows a
warning if the supplied text still contains findings. Malformed input and
internal errors fail open with a warning.

In the Gemini CLI 0.72.0 replay, `stream-json` emitted the original text before
the revision, and the retry's `prompt_response` included both drafts. A
retry warning can therefore refer to wording from the first draft. Review
the output and its evidence before treating the revision as ready.

## Test a source checkout

From an exact source checkout, validate and link the extension locally:

```bash
gemini extensions validate .
gemini extensions link .
gemini extensions list
```

Exercise the adapter directly without a model call:

```bash
printf '%s\n' '{"prompt_response":"Done — shipped 14 files, all tests pass.","stop_hook_active":false}' \
  | python3 integrations/gemini-cli/hermeneutic_after_agent.py
```

Uninstall the linked extension with:

```bash
gemini extensions uninstall hermeneutic
```

The extension uses the source bundled in its own checkout and does not read the
optional personal correction corpus, call a model, or send response text over
the network. Hermeneutic flags surface wording; it does not establish whether a
claim is true.

In the development checkout, experimental language mappings produce visible
advisories and allow the response. Raw English findings retain the bounded
repair policy, including in mixed-language drafts.
