# Replaying the Agent Memory Atlas findings

[Atlas's source review](https://github.com/neoneye/agent-memory-atlas/blob/1dad48714afa67f41d04adeefa9e5cc5cb436522/content/systems/hermeneutic.md)
examined the lesson preview at [661d728](https://github.com/hermes-labs-ai/hermeneutic/commit/661d728064ac65349b282169ef4deaa951d17bdd).
[8457c11](https://github.com/hermes-labs-ai/hermeneutic/commit/8457c1170bcd2c00b5d11c9174c85c7f7ff2a861)
landed before this review work. Both sources identify as 0.1.16a2. The
0.1.17 maintenance release has no lesson store.

## Reproduce locally

From a checkout containing [the replay](../scripts/replay-atlas.py), use Python
3.10+ and OpenSSH with `ssh-keygen -Y sign`. The script runs offline in a
temporary directory. It generates fictional sessions and a disposable reviewer
key and a separate unauthorized key. It fails on an unexpected transition or retrieval result.

```sh
(
  set -eu
  d=$(mktemp -d)
  trap 'rm -rf "$d"' EXIT
  for pair in atlas:661d728064ac65349b282169ef4deaa951d17bdd length:8457c1170bcd2c00b5d11c9174c85c7f7ff2a861
  do
    target="$d/${pair%:*}"
    mkdir "$target"
    git archive "${pair#*:}" src > "$d/source.tar"
    tar -xf "$d/source.tar" -C "$target"
    PYTHONPATH="$target/src" python3 scripts/replay-atlas.py --expect "${pair%:*}"
  done
  PYTHONPATH=src python3 scripts/replay-atlas.py
)
```

A shallow clone needs the two commits for comparison. For an installed wheel,
run `python3 scripts/replay-atlas.py` in its environment with `PYTHONPATH` unset.

| Probe | 661d728 | 8457c11 | Reviewed preview |
| --- | --- | --- | --- |
| Host writes an interpretation | Active | Active | Candidate |
| Producer confirms a verbatim candidate unsigned | Active | Active | Refused |
| Re-mine a revoked value after its row shifts | Ordinary confirmation | Ordinary confirmation | Explicit signed reinstatement |
| Change case, whitespace, punctuation and task cue | Active | Active | Ordinary review refused |
| Confirm a clipped correction from mine or harvest → promote | Active | Refused | Refused |
| Supply host text on the same incomplete evidence | Active | Active | Activation refused |
| Compile advice from that prefix with a matching vector | Included | Included | Excluded |

The replay rejects the producer’s signature and reuse of an approval for a
different candidate in the reviewed profile. It checks that the source row
hash stays fixed while the corpus hash changes. A different active lesson stays visible when the first is revoked.
Changing only scope case hides both. A second, complete correction still
supports compile advice using a constant test vector. No hook is installed.

## Boundaries for reassessment

- The [lesson store](lesson-memory.md) keeps content IDs for attribution.
  Revocation also checks normalized values in the exact scope. Normalization
  can group distinct meanings and miss paraphrases. A reviewer can authorize
  a correction or deliberately reinstate a value. No model infers equivalence.
- The signature verifies access to a reviewer key. The replay simulates both
  roles and cannot establish human presence. A trusted host must select the
  store and protect it, its parent directories and reviewer policy. Keep
  signing authority separate from the proposing agent. Audit previously active
  records on upgrade. Complete legacy activations can still be recalled.
  A process able to replace trusted files or choose the consumer’s store
  controls its own result.
- Source length describes the ingested text. It cannot prove that upstream
  logs are complete or authentic. The correction detector skips messages
  beyond its detection limit. Legacy exact-cap excerpts are ambiguous.
  [Mining](../src/hermeneutic/triples.py) and [promotion](../src/hermeneutic/harvest.py) preserve bounded
  evidence. Editing a queue label can change corpus input. A rejected queue
  row is skipped and creates no lesson tombstone.
- Inspection spans scopes. Corpus recall and the optional
  [compile hook](../src/hermeneutic/compile.py) remain separate and unscoped.
  Compile emits fixed advice and evidence IDs, and never checks lesson
  revocations. Isolate corpora or omit this hook where decisions must follow
  lesson policy. The outgoing draft gate reads neither store.
- The replay fills a separate store with revoked records and checks that
  the next proposal fails without changing a byte. There is no automatic eviction,
  event history or time-based validity. A new file starts a new trust history.
  Atomic replacement and lock checks protect cooperative writers. A stale
  lock still requires operator inspection.
- Task matching remains lexical. The [frozen transfer results](../evals/lesson-transfer/README.md)
  retain the original no-improvement comparison, the separate dishes example
  and the later counterfactual with controls. No agent scores were recomputed.
  Private corpora remain private. This replay measures state transitions,
  retrieval and filtering. Only Atlas can assign its marks.
