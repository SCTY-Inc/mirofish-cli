"""Command line, storage and files, against a real temporary directory."""

import json
import os
import subprocess
import sys

import pytest

from mirofish import cli, files, render, store
from mirofish.llm import parse_providers


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("MIROFISH_HOME", str(tmp_path / "home"))
    return tmp_path


def test_want_is_required():
    with pytest.raises(SystemExit) as stop:
        cli.main(["play", "a move"])
    assert stop.value.code == 2


@pytest.mark.parametrize("argv", [
    ["play", " ", "--want", "x"],
    ["play", "m", "--want", " "],
    ["play", "m", "--want", "x", "--file", "/no/such.md"],
    ["play", "m", "--want", "x", "--models", "gpt"],
    ["show", "nope"],
    ["show", "../../etc"],
])
def test_bad_input_exits_2_with_json_error_and_no_run(argv, capsys):
    assert cli.main([*argv, "--json"]) == 2
    assert "error" in json.loads(capsys.readouterr().out)
    assert store.recent() == []


def test_load_by_prefix_last_and_ambiguity():
    first, second = store.create("open a clinic"), store.create("open a school")
    second["created"] = "2999-01-01T00:00:00"
    store.save(second)
    assert store.load("last")["id"] == second["id"]
    assert store.load(first["id"][:20])["id"] == first["id"]
    with pytest.raises(ValueError, match="matches 2 runs"):
        store.load(first["id"][:10])


def test_updating_an_old_run_does_not_make_it_last():
    old, new = store.create("old move"), store.create("new move")
    new["created"] = "2999-01-01T00:00:00"
    store.save(new)
    store.save(old)
    assert store.load("last")["id"] == new["id"]


def test_run_whose_process_died_is_reported_failed():
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    run = store.create("move")
    run.update(status="running", stage="writing the brief", pid=gone.pid)
    store.save(run)
    assert store.load(run["id"])["status"] == "failed"
    run["pid"] = os.getpid()
    store.save(run)
    assert store.load(run["id"])["status"] == "running"


def test_unfinished_run_shows_progress():
    run = store.create("move")
    assert "queued" in render.brief(run)


def test_cannot_fork_or_watch_an_unfinished_run():
    run = store.create("move", models="claude")
    assert cli.main(["fork", run["id"], "rates rise"]) == 2
    assert cli.main(["watch", run["id"]]) == 2


def test_watch_refuses_an_offline_run(capsys):
    run = store.create("move", models="claude", offline=True)
    run["status"] = "done"
    store.save(run)
    assert cli.main(["watch", run["id"]]) == 2
    assert "offline" in capsys.readouterr().err


def test_files_reject_empty_unsupported_and_oversized(tmp_path):
    (tmp_path / "empty.md").write_text("  ")
    (tmp_path / "a.docx").write_text("x")
    (tmp_path / "big.txt").write_text("x" * (files.MAX_CHARS + 1))
    for name in ("empty.md", "a.docx", "big.txt"):
        with pytest.raises(ValueError):
            files.read_all([str(tmp_path / name)])


def test_files_read_non_utf8(tmp_path):
    (tmp_path / "old.txt").write_bytes("Le café a été fermé après une décision très débattue à Orléans.".encode("cp1252"))
    assert "café" in files.read(str(tmp_path / "old.txt"))


def test_providers():
    assert [str(p) for p in parse_providers("claude, codex:gpt-x")] == ["claude:sonnet", "codex:gpt-x"]


def test_table_cells_cannot_break_the_table():
    assert render.cell("a | b\nc") == "a / b c"


def test_reads_pdf_and_rejects_one_without_text(tmp_path):
    import pymupdf

    for name, text in (("real.pdf", "The protocol must be published."), ("scan.pdf", "")):
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), text)
        doc.save(tmp_path / name)
    assert files.quoted_in("protocol must be published", files.read(str(tmp_path / "real.pdf")))
    with pytest.raises(ValueError, match="OCR"):
        files.read(str(tmp_path / "scan.pdf"))
