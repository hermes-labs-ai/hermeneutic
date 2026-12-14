"""Teach/transfer mechanics, provenance, abstention, revocation, and storage safety."""
from __future__ import annotations

import hashlib
import json
import os
import socket
import stat

import pytest

from hermeneutic import confirm_lesson, inspect_lessons, learn_lesson, recall_lessons, render_context, revoke_lesson
from hermeneutic import lessons as module
from hermeneutic.cli import main
from hermeneutic.lessons import LessonMemoryError
from hermeneutic.triples import Triple


@pytest.fixture
def setup(tmp_path):
    corpus = tmp_path / "triples.jsonl"
    corpus.write_text(Triple("fictional-session", "synthetic", "I changed unrelated files.",
                             "No, restrict this repair to the requested parser.",
                             "I will limit this repair to the requested parser.",
                             "Repair the request parser.").to_json() + "\n", encoding="utf-8")
    return {"triples": corpus, "evidence": "triple-id-1", "scope": "project/parser",
            "lesson": "Restrict parser repairs to the requested component; check before expanding scope.",
            "when": ["repair request parser", "fix request parser"], "memory": tmp_path / "lessons.json"}


def approve(setup, sign_review):
    record = learn_lesson(**setup)
    assert record["status"] == "candidate"
    memory = setup["memory"]
    return confirm_lesson(record["id"], memory=memory, signature=sign_review(memory, record["id"]))


def test_learn_context_inspect_revoke_preserves_provenance(setup, sign_review):
    record = approve(setup, sign_review)
    assert record["id"].startswith("lesson-")
    assert record["version"] == 1 and record["status"] == "active"
    original = setup["triples"].read_bytes()
    assert record["provenance"]["corpus_sha256"] == hashlib.sha256(original).hexdigest()
    assert record["provenance"]["record_sha256"] == hashlib.sha256(original).hexdigest()
    assert record["provenance"]["episode"]["user_correction"] == "No, restrict this repair to the requested parser."
    result = render_context("Please fix the request parser today.", scope=setup["scope"], memory=setup["memory"])
    assert result["matches"][0]["id"] == record["id"]
    assert result["matches"][0]["shared_terms"] == ["fix", "parser", "request"]
    assert setup["lesson"] in result["context"]
    assert "Current explicit instructions take precedence" in result["context"]
    assert "do not silently choose" in result["context"]
    assert "I changed unrelated files" not in result["context"]
    before_provenance = record["provenance"]
    revoked = revoke_lesson(record["id"], memory=setup["memory"])
    assert revoked["status"] == "revoked"
    assert revoked["provenance"] == before_provenance
    assert recall_lessons("repair request parser", scope=setup["scope"], memory=setup["memory"]) == []
    assert inspect_lessons(memory=setup["memory"])["lessons"][0] == revoked
    assert setup["triples"].read_bytes() == original


def test_stable_idempotent_and_revoked_lesson_cannot_silently_reactivate(setup):
    record = learn_lesson(**setup)
    initial = setup["memory"].read_bytes()
    assert learn_lesson(**setup) == record
    assert setup["memory"].read_bytes() == initial
    revoke_lesson(record["id"], memory=setup["memory"])
    tombstone = setup["memory"].read_bytes()
    assert learn_lesson(**setup)["status"] == "revoked"
    assert revoke_lesson(record["id"], memory=setup["memory"])["status"] == "revoked"
    assert setup["memory"].read_bytes() == tombstone


def test_source_candidate_requires_confirmation_and_no_duplicate_rule_authoring(setup, sign_review):
    record = learn_lesson(triples=setup["triples"], evidence=setup["evidence"],
                          scope=setup["scope"], memory=setup["memory"])
    assert record["interpretation"] == "source_verbatim"
    assert record["status"] == "candidate"
    assert record["lesson"] == record["provenance"]["episode"]["user_correction"]
    assert record["when"] == ["Repair the request parser."]
    assert recall_lessons("Repair the request parser today.", scope=setup["scope"], memory=setup["memory"]) == []
    confirmed = confirm_lesson(record["id"], memory=setup["memory"],
                               signature=sign_review(setup["memory"], record["id"]))
    assert confirmed["status"] == "active" and confirmed["id"] == record["id"]
    result = render_context("Repair the request parser today.", scope=setup["scope"], memory=setup["memory"])
    assert result["matches"][0]["id"] == record["id"]
    assert record["lesson"] in result["context"]
    revoke_lesson(record["id"], memory=setup["memory"])
    with pytest.raises(LessonMemoryError, match="revoked"):
        confirm_lesson(record["id"], memory=setup["memory"])


def test_cli_source_candidate_confirm_flow(setup, capsys, sign_review):
    assert main(["learn", "--triples", str(setup["triples"]), "--evidence", "triple-id-1",
                 "--scope", setup["scope"], "--memory", str(setup["memory"])]) == 0
    record = json.loads(capsys.readouterr().out)["lesson"]
    assert record["status"] == "candidate"
    signature = sign_review(setup["memory"], record["id"])
    assert main(["confirm", record["id"], "--memory", str(setup["memory"]), "--signature", str(signature)]) == 0
    assert json.loads(capsys.readouterr().out)["lesson"]["status"] == "active"


def test_public_sparse_task_cue_exposes_weak_match_and_requires_host_applicability(setup, sign_review):
    setup["triples"].write_text(Triple("public-fiction", "synthetic", "I washed sink dishes.",
                                      "No, collect the dirty table plates and wash those too.",
                                      "I will collect and wash the table plates.",
                                      "Do the dishes.").to_json() + "\n")
    record = learn_lesson(triples=setup["triples"], evidence=setup["evidence"],
                          scope=setup["scope"], memory=setup["memory"])
    confirm_lesson(record["id"], memory=setup["memory"], signature=sign_review(setup["memory"], record["id"]))
    for instruction in ("Do the dishes.", "Dishes after supper.", "Buy dishes."):
        result = render_context(instruction, scope=setup["scope"], memory=setup["memory"])
        assert result["matches"][0]["weak_match"] is True
        assert result["matches"][0]["shared_terms"] == ["dishes"]
        assert "Single-term overlaps are weak cues" in result["context"]
    # A buying task is a retrieval false match. The host must reject its
    # applicability; lexical retrieval deliberately does not execute a task.
    assert recall_lessons("Wash up.", scope=setup["scope"], memory=setup["memory"]) == []


def test_truncated_source_candidate_cannot_activate_even_with_interpretation(setup):
    setup["triples"].write_text(Triple("synthetic", "t", "prior", "x" * 801,
                                      "repair", "repair request parser").to_json() + "\n")
    record = learn_lesson(triples=setup["triples"], evidence=setup["evidence"],
                          scope=setup["scope"], memory=setup["memory"])
    assert record["provenance"]["truncated"]["user_correction"] is True
    with pytest.raises(LessonMemoryError, match="truncated"):
        confirm_lesson(record["id"], memory=setup["memory"])
    assert inspect_lessons(memory=setup["memory"])["lessons"][0]["status"] == "candidate"
    interpreted = learn_lesson(**setup)
    assert interpreted["interpretation"] == "host_supplied" and interpreted["status"] == "candidate"
    with pytest.raises(LessonMemoryError, match="truncated"):
        confirm_lesson(interpreted["id"], memory=setup["memory"])


@pytest.mark.parametrize("instruction", [
    "parser", "Fix the compiler.", "Please help with this today.", "repair deployment service",
    "Investigate payment latency across production databases and request unrelated parser ownership reviews",
])
def test_conservative_abstention_including_single_term_overlap(setup, instruction, sign_review):
    approve(setup, sign_review)
    assert recall_lessons(instruction, scope=setup["scope"], memory=setup["memory"]) == []


def test_only_when_examples_drive_matching_and_scope_is_exact(setup, sign_review):
    setup["lesson"] = "Always publish payment reports immediately."
    approve(setup, sign_review)
    assert recall_lessons("publish payment reports immediately", scope=setup["scope"], memory=setup["memory"]) == []
    assert recall_lessons("repair request parser", scope="other/project", memory=setup["memory"]) == []
    assert recall_lessons("repair request parser", scope=setup["scope"].upper(), memory=setup["memory"]) == []


def test_multiple_interpretations_are_exposed_without_silent_winner(setup, sign_review):
    first = approve(setup, sign_review)
    second = approve({**setup, "lesson": "Ask the owner before repairing the parser."}, sign_review)
    result = render_context("repair request parser", scope=setup["scope"], memory=setup["memory"])
    assert {item["id"] for item in result["matches"]} == {first["id"], second["id"]}
    assert "If lessons conflict" in result["usage"]


def test_disabled_does_not_read_or_create_memory(setup, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("disabled memory was accessed")
    monkeypatch.setattr(module, "_load", forbidden)
    result = render_context("repair request parser", scope=setup["scope"], memory=setup["memory"], disabled=True)
    assert result["enabled"] is False and result["context"] == "" and result["matches"] == []
    assert not setup["memory"].exists()


def test_missing_memory_abstains_without_writing(setup):
    assert render_context("repair request parser", scope=setup["scope"], memory=setup["memory"])["matches"] == []
    assert inspect_lessons(memory=setup["memory"])["total"] == 0
    assert not setup["memory"].exists()


def test_new_memory_private_permissions_atomic_replacement(setup):
    learn_lesson(**setup)
    assert stat.S_IMODE(setup["memory"].stat().st_mode) == 0o600
    inode = setup["memory"].stat().st_ino
    setup["memory"].chmod(0o644)
    learn_lesson(**{**setup, "lesson": "A different interpreted lesson."})
    assert setup["memory"].stat().st_ino != inode
    assert stat.S_IMODE(setup["memory"].stat().st_mode) == 0o600
    assert not list(setup["memory"].parent.glob(".hermeneutic-*"))


def test_snapshot_bounded_original_hash_retained(setup):
    original = Triple("s" * 500, "t" * 100, "p" * 3000, "c" * 2000, "n" * 3000, "o" * 3000)
    setup["triples"].write_text(original.to_json() + "\n")
    record = learn_lesson(**setup)
    provenance = record["provenance"]
    assert provenance["episode"]["user_correction"] == "c" * 800
    assert provenance["truncated"]["user_correction"] is True
    assert provenance["record_sha256"] == hashlib.sha256(setup["triples"].read_bytes()).hexdigest()


@pytest.mark.parametrize("patch", [
    {"scope": ""}, {"scope": " project"}, {"lesson": " "}, {"lesson": "x" * 1201},
    {"when": []}, {"when": ["x" * 241]}, {"when": ["repair parser"] * 2},
    {"evidence": "triple-id-0"}, {"evidence": "triple-id-99"},
])
def test_invalid_teaching_inputs_leave_memory_untouched(setup, patch):
    with pytest.raises(LessonMemoryError):
        learn_lesson(**{**setup, **patch})
    assert not setup["memory"].exists()


@pytest.mark.parametrize("raw", [
    b"not JSON", b"\xff", b'{"schema_version":1,"schema_version":1}',
    b'{"schema_version":true,"revision":0,"lessons":[]}',
    b'{"schema_version":1,"revision":NaN,"lessons":[]}',
    b'{"schema_version":2,"revision":0,"lessons":[]}',
    b'{"schema_version":1,"revision":0,"lessons":[{}]}',
])
def test_malformed_memory_is_rejected_without_replacement(setup, raw):
    setup["memory"].write_bytes(raw)
    with pytest.raises(LessonMemoryError):
        learn_lesson(**setup)
    with pytest.raises(LessonMemoryError):
        render_context("repair request parser", scope=setup["scope"], memory=setup["memory"])
    assert setup["memory"].read_bytes() == raw
    assert not list(setup["memory"].parent.glob(".hermeneutic-*"))


def test_modified_lesson_identity_is_not_accepted(setup):
    learn_lesson(**setup)
    store = json.loads(setup["memory"].read_bytes())
    store["lessons"][0]["lesson"] = "Tampered lesson"
    setup["memory"].write_text(json.dumps(store))
    with pytest.raises(LessonMemoryError, match="identity"):
        inspect_lessons(memory=setup["memory"])


def test_malformed_corpus_record_after_selected_episode_is_not_ignored(setup):
    with setup["triples"].open("a") as output:
        output.write("{bad record}\n")
    with pytest.raises(LessonMemoryError):
        learn_lesson(**setup)
    assert not setup["memory"].exists()


@pytest.mark.parametrize("which", ["memory", "triples", "parent"])
def test_symlinks_rejected_and_target_unchanged(setup, tmp_path, which):
    original = setup["triples"].read_bytes()
    if which == "memory":
        setup["memory"].symlink_to(setup["triples"])
    elif which == "triples":
        alias = tmp_path / "alias.jsonl"
        alias.symlink_to(setup["triples"])
        setup["triples"] = alias
    else:
        alias = tmp_path / "directory-alias"
        alias.symlink_to(tmp_path, target_is_directory=True)
        setup["memory"] = alias / "memory.json"
    with pytest.raises((OSError, LessonMemoryError)):
        learn_lesson(**setup)
    assert setup["triples"].read_bytes() == original


def test_change_before_replace_is_detected_without_overwriting_external_writer(setup, monkeypatch):
    learn_lesson(**setup)
    expected = module._assert_unchanged
    external = b"external writer must survive"

    def change_then_check(directory, name, token):
        setup["memory"].write_bytes(external)
        expected(directory, name, token)

    monkeypatch.setattr(module, "_assert_unchanged", change_then_check)
    with pytest.raises(LessonMemoryError, match="changed"):
        learn_lesson(**{**setup, "lesson": "New interpretation."})
    assert setup["memory"].read_bytes() == external
    assert not list(setup["memory"].parent.glob(".hermeneutic-*"))


def test_atomic_write_failure_preserves_existing_memory(setup, monkeypatch):
    learn_lesson(**setup)
    before = setup["memory"].read_bytes()

    def fail(*args, **kwargs):
        raise OSError("simulated replacement failure")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        learn_lesson(**{**setup, "lesson": "New interpretation."})
    assert setup["memory"].read_bytes() == before
    assert not list(setup["memory"].parent.glob(".hermeneutic-*"))


def test_lock_collision_fails_without_touching_existing_lock(setup):
    digest = hashlib.sha256(os.fsencode(setup["memory"].name)).hexdigest()[:16]
    lock = setup["memory"].parent / f".hermeneutic-{digest}.lock"
    lock.write_text("existing owner")
    with pytest.raises(LessonMemoryError, match="progress"):
        learn_lesson(**setup)
    assert lock.read_text() == "existing owner"
    assert not setup["memory"].exists()


def test_no_network_and_no_implicit_corpus_learning(setup, monkeypatch, sign_review):
    def forbidden(*args, **kwargs):
        raise AssertionError("lesson memory attempted network")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    assert inspect_lessons(memory=setup["memory"])["lessons"] == []
    approve(setup, sign_review)
    assert render_context("repair request parser", scope=setup["scope"], memory=setup["memory"])["matches"]


def test_cli_loop_returns_json_and_never_requires_rule_restatement(setup, capsys, sign_review):
    assert main(["learn", "--triples", str(setup["triples"]), "--evidence", "triple-id-1",
                 "--lesson", setup["lesson"], "--scope", setup["scope"],
                 "--when", "repair request parser", "--memory", str(setup["memory"])]) == 0
    learned = json.loads(capsys.readouterr().out)["lesson"]
    assert learned["status"] == "candidate"
    confirm_lesson(learned["id"], memory=setup["memory"], signature=sign_review(setup["memory"], learned["id"]))
    assert main(["context", "Repair the request parser.", "--scope", setup["scope"],
                 "--memory", str(setup["memory"])]) == 0
    context = json.loads(capsys.readouterr().out)
    assert context["matches"][0]["id"] == learned["id"]
    assert setup["lesson"] in context["context"]
    assert main(["lessons", "--memory", str(setup["memory"])]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == 1
    assert main(["revoke", learned["id"], "--memory", str(setup["memory"])]) == 0
    assert json.loads(capsys.readouterr().out)["lesson"]["status"] == "revoked"
    assert main(["context", "repair request parser", "--scope", setup["scope"],
                 "--memory", str(setup["memory"]), "--disabled"]) == 0
    assert json.loads(capsys.readouterr().out)["context"] == ""


def test_cli_errors_do_not_echo_private_content(setup, capsys):
    setup["memory"].write_text("private-secret-malformed-memory")
    assert main(["lessons", "--memory", str(setup["memory"])]) == 2
    result = capsys.readouterr()
    assert result.out == ""
    assert "private-secret" not in result.err
    assert "ERROR" in result.err


@pytest.mark.parametrize("limit", [0, 6, True])
def test_context_result_limit_validation(setup, limit):
    with pytest.raises(LessonMemoryError):
        recall_lessons("repair request parser", scope=setup["scope"], memory=setup["memory"], limit=limit)


@pytest.mark.parametrize("route", ["mine", "harvest"])
@pytest.mark.parametrize("length", [799, 800, 801])
def test_extracted_correction_confirmation_boundary(tmp_path, route, length, sign_review):
    from hermeneutic.harvest import harvest_file, promote
    from hermeneutic.memory import recall
    from hermeneutic.triples import mine_file

    session = tmp_path / "synthetic.jsonl"
    correction = "No, " + "é" * (length - 4)
    turns = [("user", "Repair the request parser."), ("assistant", "I changed the project."),
             ("user", correction), ("assistant", "I will check the scope.")]
    session.write_text("".join(json.dumps({
        "type": role, "timestamp": "2026-01-01", "content": {"role": role, "content": text},
    }) + "\n" for role, text in turns))
    if route == "mine":
        triple, = mine_file(session)
    else:
        event, = harvest_file(session)
        event.status = "accepted"
        queue = tmp_path / "queue.jsonl"
        queue.write_text(event.to_json() + "\n")
        triple, = promote(queue)

    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text(triple.to_json() + "\n")
    assert triple.user_correction == correction[:800]
    assert Triple.from_json(triple.to_json()) == triple
    assert recall("request parser", corpus, home=tmp_path)[0]["correction_truncated"] == (length > 800)
    if length < 800:
        assert "correction_source_length" not in triple.to_json()
    else:
        assert triple.correction_source_length == length
    memory = tmp_path / "memory.json"
    source = dict(triples=corpus, evidence="triple-id-1", scope="parser", memory=memory)
    record = learn_lesson(**source)
    if length > 800:
        before = memory.read_bytes()
        with pytest.raises(LessonMemoryError, match="truncated source correction"):
            confirm_lesson(record["id"], memory=memory)
        assert memory.read_bytes() == before
        explicit = learn_lesson(**source, lesson="Check the parser scope.", when=["Repair parser"])
        assert explicit["status"] == "candidate"
        with pytest.raises(LessonMemoryError, match="truncated"):
            confirm_lesson(explicit["id"], memory=memory)
    else:
        signature = sign_review(memory, record["id"])
        assert confirm_lesson(record["id"], memory=memory, signature=signature)["status"] == "active"
    assert record["provenance"]["truncated"]["user_correction"] is (length > 800)


def test_unmarked_boundary_requires_interpretation_and_previous_candidate_is_revocable(setup):
    corpus, memory = setup["triples"], setup["memory"]
    row = json.loads(corpus.read_text())
    row["user_correction"] = "a" * 800
    corpus.write_text(json.dumps(row))
    source = {k: setup[k] for k in ("triples", "memory", "scope", "evidence")}
    from hermeneutic.memory import recall

    match, = recall("request parser", corpus, home=memory.parent)
    assert match["correction_truncated"] is None
    with pytest.raises(LessonMemoryError, match="unknown correction length"):
        learn_lesson(**source)
    assert not memory.exists()
    assert learn_lesson(**setup)["interpretation"] == "host_supplied"

    # A pending record created by a pre-fix reader has no original length.
    row["correction_source_length"] = 800
    corpus.write_text(json.dumps(row))
    learn_lesson(**source)
    store = json.loads(memory.read_text())
    pending = next(item for item in store["lessons"] if item["interpretation"] == "source_verbatim")
    del pending["provenance"]["correction_source_length"]
    pending["id"] = module._lesson_id(pending)
    memory.write_text(json.dumps(store))
    with pytest.raises(LessonMemoryError, match="unknown correction length"):
        confirm_lesson(pending["id"], memory=memory)
    assert revoke_lesson(pending["id"], memory=memory)["status"] == "revoked"


@pytest.mark.parametrize("invalid", [True, None, "801", 799, 800.0])
def test_invalid_correction_length_rejected_even_on_unselected_rows(setup, invalid):
    from hermeneutic import compile as compiler

    corpus = setup["triples"]
    row = json.loads(corpus.read_text())
    row.update(user_correction="x" * 800, correction_source_length=invalid)
    corpus.write_text(corpus.read_text() + json.dumps(row))
    with pytest.raises(ValueError, match="correction_source_length"):
        Triple.from_json(json.dumps(row))
    with pytest.raises(compiler.MalformedTriplesError, match="correction_source_length"):
        compiler._load_triples(corpus)
    with pytest.raises(LessonMemoryError, match="correction_source_length"):
        learn_lesson(**setup)
    assert not setup["memory"].exists()


def test_reinstatement_is_one_exception_and_preserves_refusal(setup, sign_review):
    memory = setup["memory"]
    original = approve(setup, sign_review)
    revoke_lesson(original["id"], memory=memory)
    proof = sign_review(memory, original["id"], True)
    with pytest.raises(LessonMemoryError, match="revoked"):
        confirm_lesson(original["id"], memory=memory, signature=proof)
    restored = confirm_lesson(original["id"], memory=memory, signature=proof, reinstate=True)
    assert restored["reinstated"] is True
    variant = learn_lesson(**{**setup, "lesson": "\uff32" + setup["lesson"][1:].upper() + "…\u200b"})
    with pytest.raises(LessonMemoryError, match="revoked"):
        module.review_request(variant["id"], memory=memory)
    assert [m["id"] for m in recall_lessons("repair request parser", scope=setup["scope"],
                                            memory=memory)] == [original["id"]]
    revoke_lesson(variant["id"], memory=memory)
    assert not recall_lessons("repair request parser", scope=setup["scope"], memory=memory)
    with pytest.raises(LessonMemoryError, match="verification"):
        confirm_lesson(original["id"], memory=memory, signature=proof, reinstate=True)


def test_approval_bound_to_store_revision_and_path(setup, sign_review):
    memory = setup["memory"]
    candidate = learn_lesson(**setup)
    lesson_id = candidate["id"]
    with pytest.raises(LessonMemoryError, match="signature"):
        confirm_lesson(lesson_id, memory=memory)
    proof = sign_review(memory, lesson_id)
    other = memory.with_name("other")
    other.write_bytes(memory.read_bytes())
    other.with_suffix(".reviewers").write_bytes(memory.with_suffix(".json.reviewers").read_bytes())
    with pytest.raises(LessonMemoryError, match="verification"):
        confirm_lesson(lesson_id, memory=other, signature=proof)
    learn_lesson(**{**setup, "scope": "different"})
    before = memory.read_bytes()
    with pytest.raises(LessonMemoryError, match="verification"):
        confirm_lesson(lesson_id, memory=memory, signature=proof)
    assert memory.read_bytes() == before


def test_revocation_covers_preexisting_variants_preserves_scope_and_correction(setup, sign_review):
    memory = setup["memory"]
    first = approve(setup, sign_review)
    alias = approve({**setup, "lesson": setup["lesson"].swapcase()}, sign_review)
    corrected = approve({**setup, "lesson": "Do not restrict parser repairs."}, sign_review)
    other = approve({**setup, "scope": "Project/Parser"}, sign_review)
    revoke_lesson(first["id"], memory=memory)
    rows = {r["id"]: r["status"] for r in inspect_lessons(memory=memory)["lessons"]}
    assert rows == {first["id"]: "revoked", alias["id"]: "revoked",
                    corrected["id"]: "active", other["id"]: "active"}
    # Legacy revoke changed just one ID. Suppress the sibling even before a write.
    store = json.loads(memory.read_text())
    store["lessons"][1]["status"] = "active"
    memory.write_text(json.dumps(store))
    before = memory.read_bytes()
    result = recall_lessons("repair request parser", scope=setup["scope"], memory=memory)
    assert [r["id"] for r in result] == [corrected["id"]]
    assert memory.read_bytes() == before


@pytest.mark.parametrize("supplied,length", [(False, 800), (True, 800), (True, 801)])
def test_incomplete_legacy_activations_remain_inspectable_but_inert(setup, supplied, length):
    memory = setup["memory"]
    if not supplied:
        del setup["lesson"]
    record = learn_lesson(**setup)
    store = json.loads(memory.read_text())
    row = store["lessons"][0]
    row["status"] = "active"
    row["provenance"]["episode"]["user_correction"] = "a" * 800
    if not supplied:
        row["lesson"] = "a" * 800
    if length > 800:
        row["provenance"]["truncated"]["user_correction"] = True
    row["id"] = module._lesson_id(row)
    assert row["id"] != record["id"]
    memory.write_text(json.dumps(store))
    assert not render_context("repair request parser", scope=setup["scope"], memory=memory)["matches"]
    assert inspect_lessons(memory=memory)["lessons"][0]["status"] == "candidate"
    with pytest.raises(LessonMemoryError, match=r"truncated|unknown"):
        module.review_request(row["id"], memory=memory)


@pytest.mark.parametrize("correction", ["x > -1.5", "x < 1.5", "x < -15"])
def test_revoke_does_not_conflate_numeric_corrections(setup, correction, sign_review):
    original = learn_lesson(**{**setup, "lesson": "x < -1.5"})
    revoke_lesson(original["id"], memory=setup["memory"])
    active = approve({**setup, "lesson": correction}, sign_review)
    with pytest.raises(LessonMemoryError, match="already active"):
        confirm_lesson(active["id"], memory=setup["memory"], signature="bogus")
