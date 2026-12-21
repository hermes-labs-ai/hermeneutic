"""`hermeneutic bucket` reports an unreadable triples file as one ERROR line."""
from __future__ import annotations

import json

import pytest

from hermeneutic.cli import main


def _line(correction: str) -> str:
    return json.dumps({"session": "synthetic-session", "user_correction": correction})


def _assert_one_error_line(capsys, *expected: str) -> None:
    result = capsys.readouterr()
    assert result.out == ""
    lines = result.err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("ERROR: ")
    assert "Traceback" not in result.err
    for part in expected:
        assert part in lines[0]


def test_bucket_counts_valid_triples(tmp_path, capsys):
    source = tmp_path / "triples.jsonl"
    source.write_text(
        "\n".join([
            _line("no scope creep"),
            "",
            _line("you fabricated that"),
            _line("perfectly fine"),
            json.dumps({"session": "no-correction-field"}),
        ]) + "\n",
        encoding="utf-8",
    )

    assert main(["bucket", str(source)]) == 0

    result = capsys.readouterr()
    assert result.err == ""
    lines = result.out.splitlines()
    assert lines[0] == "total: 4"
    counts = {line.split()[0]: int(line.split()[-1]) for line in lines[1:]}
    assert counts["scope_creep"] == 1
    assert counts["fabrication"] == 1
    assert counts["(unbucketed)"] == 2
    assert sum(counts.values()) == 4
    assert lines[1] == f"  {'scope_creep':20s} {1:5d}"
    assert lines[-1] == f"  {'(unbucketed)':20s} {2:5d}"


def test_bucket_reports_a_missing_file(tmp_path, capsys):
    source = tmp_path / "missing.jsonl"
    assert main(["bucket", str(source)]) == 2
    _assert_one_error_line(capsys, "cannot read triples file", ascii(str(source)))


def test_bucket_reports_an_unreadable_path(tmp_path, capsys):
    assert main(["bucket", str(tmp_path)]) == 2
    _assert_one_error_line(capsys, "cannot read triples file", ascii(str(tmp_path)))


@pytest.mark.parametrize(
    ("bad_line", "reason"),
    [
        (b"not json", "invalid JSON"),
        (b'["a"]', "record must be a JSON object"),
        (b'"text"', "record must be a JSON object"),
        (b"\xff\xfe", "invalid UTF-8"),
        (b'{"user_correction": 7}', "field 'user_correction' must be a string"),
    ],
)
def test_bucket_reports_the_line_and_reason_for_a_bad_record(bad_line, reason, tmp_path, capsys):
    source = tmp_path / "triples.jsonl"
    source.write_bytes(_line("no scope creep").encode() + b"\n\n" + bad_line + b"\n")

    assert main(["bucket", str(source)]) == 2

    _assert_one_error_line(capsys, ascii(str(source)), "line 3", reason)


@pytest.mark.parametrize("separator", [b"\n", b"\r\n", b"\r"])
def test_bucket_reads_records_split_by_any_newline(separator, tmp_path, capsys):
    # the old text reader used universal newlines, so a bare \r separated records too
    source = tmp_path / "triples.jsonl"
    records = [_line("no scope creep"), _line("café — don't change the test"), _line("plain")]
    source.write_bytes(separator.join(r.encode("utf-8") for r in records) + separator)

    assert main(["bucket", str(source)]) == 0

    result = capsys.readouterr()
    assert result.err == ""
    assert "total: 3" in result.out


def test_bucket_reports_a_bad_record_after_a_bare_carriage_return_by_its_line(tmp_path, capsys):
    source = tmp_path / "triples.jsonl"
    source.write_bytes(_line("no scope creep").encode() + b"\r\rnot json\r")

    assert main(["bucket", str(source)]) == 2

    _assert_one_error_line(capsys, "line 3", "invalid JSON")


def test_bucket_reports_a_plain_value_error_from_the_decoder(tmp_path, capsys):
    # an integer past the digit limit raises ValueError, not JSONDecodeError
    source = tmp_path / "triples.jsonl"
    source.write_bytes(b'{"user_correction": "x", "n": ' + b"1" * 5000 + b"}\n")

    assert main(["bucket", str(source)]) == 2

    _assert_one_error_line(capsys, ascii(str(source)), "line 1", "invalid JSON")


def test_bucket_reports_any_value_error_from_json_loads(monkeypatch, tmp_path, capsys):
    source = tmp_path / "triples.jsonl"
    source.write_text(_line("no scope creep") + "\n", encoding="utf-8")

    def refuse(_text, *args, **kwargs):
        raise ValueError("decoder refused the input")

    monkeypatch.setattr("hermeneutic.cli.json.loads", refuse)

    assert main(["bucket", str(source)]) == 2

    _assert_one_error_line(capsys, "line 1", "invalid JSON")
