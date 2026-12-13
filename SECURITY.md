# Security policy

## Supported releases

Security fixes target the latest stable release. Users of the
opt-in 0.1.16a2 preview can report issues through the same channel. See the
[release history](https://github.com/hermes-labs-ai/hermeneutic/releases) for
current release and preview status.

## Reporting

Email **roli@hermes-labs.ai** with the subject `[security] hermeneutic`.
Please report suspected vulnerabilities privately. Include the package
version, the command or integration in use, what you observed, and the
disclosure timing you prefer. Use a synthetic example or redact transcripts,
correction memory, and credentials before sharing. The organization maintains
a [current security contact](https://hermes-labs.ai/.well-known/security.txt).

## Data and trust boundaries

- The deterministic draft gate reads text from stdin or a file. The preview's
  structured report omits matched text by default. Mining, inspection, harvesting, promotion,
  and offline keyword recall can read or emit excerpts of private session logs
  and correction corpora. Keep inputs and outputs in a directory you control.
- Preview lesson memory uses an explicit local file. `learn` can store an
  original correction verbatim with attributed source evidence. `context`
  emits bounded, confirmed lessons for one exact scope. `revoke` disables
  a lesson and retains its evidence. A host that includes this output in
  prompts can expose it to its configured provider or retain it in transcripts.
  Check relevance and authorization before passing retrieved text along.
- Compile, indexing, and semantic or hybrid recall can send prompt or original
  instruction text to Ollama over HTTP. The CLI's endpoint is
  `127.0.0.1:11434`. The Python `ollama_embed()` URL is configurable.
  Index files live under `~/.hermeneutic/` by default, with a
  `HERMENEUTIC_HOME` override. Protect the index and review any alternate
  Ollama endpoint's transport and data policy.
- The opt-in compile installer writes a script under `~/.claude/hooks/`
  and registers it in `~/.claude/settings.json`. The compatibility-only
  Stop installer can edit the same settings. Installed hooks run with
  the host user's privileges. Review the
  [integration inventory](integrations/README.md) before enabling an adapter.
- Telemetry is off by default. `HERMENEUTIC_TELEMETRY` names a local JSONL
  file. The optional `raw` context mode can record draft windows and prompt
  excerpts even when a command's stdout omits text. Version 0.1.17 and
  updated preview source request POSIX mode `0600` for new sinks. On POSIX,
  raw records require a regular file owned by the caller with no group or
  other permission bits. Keep the sink in a private directory with
  filesystem access controls appropriate for your environment.
- The optional Python Router can invoke the configured rubric executable,
  judge, and repair callbacks. Their network, credential, and storage
  behavior depends on the embedding application.
- The separate browser demo runs in a notebook loaded by Molab. Use the
  packaged CLI for private drafts.

Use bounded inputs in shared environments. The gate checks fixed text patterns.
It provides no sandbox for untrusted logs and no factuality guarantee.

## Supply chain

The wheel and source distribution have zero required Python runtime
dependencies. The [CycloneDX SBOM](sbom.cdx.json) describes the package and
its declared runtime dependencies. Host tools, optional Router providers,
and build and development dependencies are outside its scope. Published files
and attestations are available on [PyPI](https://pypi.org/project/hermeneutic/#files).
