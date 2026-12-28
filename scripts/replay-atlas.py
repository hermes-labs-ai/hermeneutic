"""Offline synthetic replay. Run with the target package installed or on PYTHONPATH."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from hermeneutic import __version__, inspect_lessons, learn_lesson, render_context, revoke_lesson
from hermeneutic.compile import compile_index, compile_prompt
from hermeneutic.harvest import harvest_file, promote
from hermeneutic.lessons import LessonMemoryError

TASK = "Prepare parser release"
SCOPE = "Atlas/demo"
RULE = "No, use the checksum."
LONG = "No, ship the package.".ljust(800, ".") + " Except for private builds."


def check(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, got {actual!r}")


def cli(*args, refused=False):
    result = subprocess.run([sys.executable, "-m", "hermeneutic.cli", *args], capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=15)
    if result.returncode != (2 if refused else 0) or (refused and b"Traceback" in result.stderr):
        raise AssertionError((args, result.returncode, result.stderr.decode()))
    return result.stdout


def session(path, correction):
    turns = [{"role": "user", "content": TASK}, {"role": "assistant", "content": "I prepared the release."},
             {"role": "user", "content": correction}]
    path.write_text(json.dumps(turns), encoding="utf-8")


def saturation(corpus, memory):
    def propose(index):
        return learn_lesson(memory=memory, triples=corpus, scope=SCOPE, evidence="triple-id-1",
                            lesson=f"Review parser rule {index}.")

    for index in range(100):
        revoke_lesson(propose(index)["id"], memory=memory)
    before = memory.read_bytes()
    try:
        propose(100)
    except LessonMemoryError as exc:
        check(str(exc), "lesson capacity reached")
    else:
        raise AssertionError("store silently admitted an extra lesson")
    if memory.read_bytes() != before:
        raise AssertionError("full store changed on refusal")
    records = inspect_lessons(memory=memory, limit=100)["lessons"]
    check([r["status"] for r in records], ["revoked"] * 100)
    return len(records)


def replay(root, profile):
    current = profile == "reviewed"
    logs = root / "logs"
    logs.mkdir()
    corpus = root / "corpus.jsonl"
    memory = root / "memory.json"
    store = ["--memory", memory]
    key = root / "synthetic"
    if current:
        for signer in (key, root / "producer"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", signer], check=True, timeout=15)
        Path(f"{memory}.reviewers").write_text("reviewer " + key.with_suffix(".pub").read_text(), encoding="utf-8")

    def learn(n, *options):
        raw = cli("learn", *store, "--triples", corpus, "--scope", SCOPE, "--evidence", f"triple-id-{n}", *options)
        return json.loads(raw)["lesson"]

    def activate(record, *flags, signer=key, refused=False):
        if current:
            request = cli("review", record["id"], *store, *flags)
            signature = root / (record["id"] + ".sig")
            signed = subprocess.run(["ssh-keygen", "-Y", "sign", "-n", "hermeneutic", "-f", signer],
                                    input=request, capture_output=True, check=True, timeout=15)
            signature.write_bytes(signed.stdout)
            flags = (*flags, "--signature", signature)
        cli("confirm", record["id"], *store, *flags, refused=refused)
        return flags

    def visible(*records):
        matches = render_context(TASK, scope=SCOPE, memory=memory)["matches"]
        check(sorted(r["id"] for r in matches), sorted(r["id"] for r in records))
        check(render_context(TASK, scope=SCOPE.lower(), memory=memory)["matches"], [])

    session(logs / "b.json", RULE)
    mine = ("mine", logs, "--format", "openai", "--glob", "*.json", "--out", corpus)
    cli(*mine)
    retained = saturation(corpus, root / "full.json")
    first = learn(1)
    check(first["status"], "candidate")
    visible()
    if current:
        cli("confirm", first["id"], *store, refused=True)
        activate(first, signer=root / "producer", refused=True)
        visible()
    previous = activate(first)
    visible(first)
    control = learn(1, "--lesson", "Record the release version.")
    check(control["status"], "candidate" if current else "active")
    if current:
        cli("confirm", control["id"], *store, *previous, refused=True)
        visible(first)
        activate(control)
    visible(first, control)
    cli("revoke", first["id"], *store)
    visible(control)
    check(learn(1)["status"], "revoked")
    cli("confirm", first["id"], *store, *previous, refused=True)

    # Re-mine after another session shifts both corpus digest and evidence index.
    session(logs / "a.json", LONG)
    cli(*mine)

    # Equal scores force both corrections above threshold without an embedding service.
    def embed(_text):
        return [1.0]

    compile_index(corpus, home=root, embedder=embed)
    advice = compile_prompt(TASK, corpus, home=root, embedder=embed)
    check("triple-id-2" in advice, True)
    check("triple-id-1" in advice, not current)

    again = learn(2)
    check(again["provenance"]["record_sha256"], first["provenance"]["record_sha256"])
    if again["provenance"]["corpus_sha256"] == first["provenance"]["corpus_sha256"]:
        raise AssertionError("expected a changed corpus")
    variant = learn(2, "--lesson", "NO,  use the checksum!", "--when", TASK + " notes")
    if current:
        for item in (again, variant):
            cli("review", item["id"], *store, refused=True)
        visible(control)
        activate(again, "--reinstate")
        visible(control, again)
    else:
        activate(again)
        visible(control, again, variant)

    # An editable queue label creates corpus evidence. Check what can become context.
    queue = root / "queue.jsonl"
    row, = harvest_file(logs / "a.json", fmt="openai")
    row.status = "rejected"
    queue.write_text(row.to_json(), encoding="utf-8")
    check(list(promote(queue)), [])
    row.status = "accepted"
    queue.write_text(row.to_json(), encoding="utf-8")
    triple, = promote(queue)
    for source in ("mine", "promote"):
        if source == "promote":
            corpus.write_text(triple.to_json() + "\n", encoding="utf-8")
        prefix = learn(1)
        check(prefix["provenance"]["truncated"]["user_correction"], profile != "atlas")
        cli("confirm", prefix["id"], *store, refused=profile != "atlas")
        state = {row["id"]: row["status"] for row in inspect_lessons(memory=memory)["lessons"]}
        check(state[prefix["id"]], "active" if profile == "atlas" else "candidate")
        host = learn(1, "--lesson", "Publish the package.")
        check(host["status"], "candidate" if current else "active")
        if current:
            for item in (prefix, host):
                cli("review", item["id"], *store, refused=True)
            visible(control, again)
    return {"package": __version__, "profile": profile, "host_write": control["status"],
            "retained_revocations": retained,
            "remine_requires_reinstatement": current, "compiled_incomplete": "triple-id-1" in advice,
            "incomplete_verbatim_confirmed": state[prefix["id"]] == "active",
            "incomplete_host_write": host["status"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", choices=("atlas", "length", "reviewed"), default="reviewed")
    with TemporaryDirectory() as temporary:
        print(json.dumps(replay(Path(temporary).resolve(), parser.parse_args().expect), sort_keys=True))
