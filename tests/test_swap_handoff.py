"""swap_handoff.py: the one script that moves a handoff (setup rethink M10).

    swap_handoff.py ask swap|finish    records the ask (his_yes) and says what will happen
    swap_handoff.py swap               his yes: HANDOFF.md -> COMPLETED_HANDOFFS/, HANDOFF-new.md -> HANDOFF.md
    swap_handoff.py finish             his yes to "Is <name> finished?": HANDOFF.md -> COMPLETED_HANDOFFS/

Made-up repo in tmp_path, with "new_guards": "on" (on by default from milestone 31; "off" turns the flow off).
"""
import importlib.util
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import pytest

from test_handoff import GOOD

SCRIPTS = Path(__file__).resolve().parent.parent / "ticket-flow" / "scripts"
NOW = datetime(2026, 12, 14, 9, 12)
ALL_TICKED = GOOD.replace("- [ ]", "- [x]")
NEW = GOOD.replace("This session: drew the watering list page.", "This session: next, the sort button.")


def load(name):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


swap = load("swap_handoff")


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "garden"
    (folder / "handoffs").mkdir(parents=True)
    (folder / ".claude").mkdir()
    (folder / ".claude" / "gates.json").write_text(json.dumps({"new_guards": "on"}), encoding="utf-8")
    (folder / "handoffs" / "HANDOFF.md").write_text(ALL_TICKED, encoding="utf-8")
    (folder / "handoffs" / "HANDOFF-new.md").write_text(NEW, encoding="utf-8")
    return folder


def run(repo, *argv, cwd=None):
    """settings.ini next to the repo: missing (no dashboard) unless a test writes one. The real one is never read."""
    return swap.main(list(argv), cwd=cwd or repo, now=NOW, settings_file=repo.parent / "settings.ini")


def his_yes_given(monkeypatch, answer=True):
    """his_yes.py is tested on its own: here only its answer matters."""
    asked = []
    monkeypatch.setattr(swap.his_yes, "given", lambda folder, what: asked.append(what) or answer)
    return asked


def done_file(repo):
    return repo / "COMPLETED_HANDOFFS" / "handoff-20261214-0912.md"


# ---------- ask ----------

def test_ask_swap_records_the_ask_and_says_what_happens(repo, capsys):
    assert run(repo, "ask", "swap") == 0
    out = capsys.readouterr().out
    assert "COMPLETED_HANDOFFS" in out and "yes" in out
    assert json.loads((repo / ".claude" / "state" / "yes.json").read_text())["what"] == "swap"


def test_ask_finish_gives_the_exact_question(repo, capsys):
    (repo / "handoffs" / "HANDOFF-new.md").unlink()
    assert run(repo, "ask", "finish") == 0
    assert "Is garden-planner finished?" in capsys.readouterr().out


def test_ask_swap_without_a_new_handoff_is_refused(repo, capsys):
    (repo / "handoffs" / "HANDOFF-new.md").unlink()
    assert run(repo, "ask", "swap") == 1
    assert "HANDOFF-new.md" in capsys.readouterr().err
    assert not (repo / ".claude" / "state" / "yes.json").exists()


# ---------- swap ----------

def test_swap_with_his_yes_moves_the_old_and_renames_the_new(repo, monkeypatch, capsys):
    asked = his_yes_given(monkeypatch)
    assert run(repo, "swap") == 0
    assert asked == ["swap"]
    assert done_file(repo).read_text(encoding="utf-8") == ALL_TICKED
    assert (repo / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8") == NEW
    assert not (repo / "handoffs" / "HANDOFF-new.md").exists()
    assert "COMPLETED_HANDOFFS/handoff-20261214-0912.md" in capsys.readouterr().out


def test_swap_without_his_yes_moves_nothing(repo, monkeypatch, capsys):
    his_yes_given(monkeypatch, answer=False)
    assert run(repo, "swap") == 1
    assert "yes" in capsys.readouterr().err
    assert (repo / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8") == ALL_TICKED
    assert not (repo / "COMPLETED_HANDOFFS").exists()


def test_swap_with_an_open_box_moves_nothing_and_keeps_his_yes(repo, monkeypatch, capsys):
    asked = his_yes_given(monkeypatch)
    (repo / "handoffs" / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
    assert run(repo, "swap") == 1
    assert "open" in capsys.readouterr().err
    assert asked == []
    assert not (repo / "COMPLETED_HANDOFFS").exists()


def test_swap_with_a_new_handoff_in_the_wrong_shape_is_refused(repo, monkeypatch, capsys):
    his_yes_given(monkeypatch)
    (repo / "handoffs" / "HANDOFF-new.md").write_text(NEW.replace("## Next up\n", ""), encoding="utf-8")
    assert run(repo, "swap") == 1
    assert "## Next up" in capsys.readouterr().err
    assert not (repo / "COMPLETED_HANDOFFS").exists()


def test_swap_never_overwrites_a_moved_handoff(repo, monkeypatch):
    his_yes_given(monkeypatch)
    done_file(repo).parent.mkdir()
    done_file(repo).write_text("older", encoding="utf-8")
    assert run(repo, "swap") == 0
    assert done_file(repo).read_text(encoding="utf-8") == "older"
    assert (repo / "COMPLETED_HANDOFFS" / "handoff-20261214-0912-2.md").read_text(encoding="utf-8") == ALL_TICKED


def test_swap_from_a_folder_below_finds_the_repo(repo, monkeypatch):
    his_yes_given(monkeypatch)
    (repo / "tests").mkdir()
    assert run(repo, "swap", cwd=repo / "tests") == 0
    assert done_file(repo).is_file()


def test_swap_in_a_missing_folder_is_refused(tmp_path, capsys):
    assert swap.main(["swap"], cwd=tmp_path / "gone", now=NOW) == 1
    assert "handoffs/HANDOFF.md" in capsys.readouterr().err


def test_swap_with_a_locked_handoff_moves_nothing(repo, monkeypatch, capsys):
    his_yes_given(monkeypatch)
    real_replace = swap.os.replace

    def locked(source, target):
        if Path(source).name == "HANDOFF.md":
            raise PermissionError("locked")
        real_replace(source, target)

    monkeypatch.setattr(swap.os, "replace", locked)
    assert run(repo, "swap") == 1
    assert "another program" in capsys.readouterr().err
    assert (repo / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8") == ALL_TICKED
    assert (repo / "handoffs" / "HANDOFF-new.md").read_text(encoding="utf-8") == NEW


def test_swap_with_a_locked_new_handoff_puts_the_old_one_back(repo, monkeypatch, capsys):
    his_yes_given(monkeypatch)
    real_replace = swap.os.replace

    def locked(source, target):
        if Path(source).name == "HANDOFF-new.md":
            raise PermissionError("locked")
        real_replace(source, target)

    monkeypatch.setattr(swap.os, "replace", locked)
    assert run(repo, "swap") == 1
    assert "another program" in capsys.readouterr().err
    assert (repo / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8") == ALL_TICKED
    assert not done_file(repo).exists()


def test_swap_is_off_where_the_project_turns_the_new_guards_off(repo, monkeypatch, capsys):
    his_yes_given(monkeypatch)
    (repo / ".claude" / "gates.json").write_text(json.dumps({"new_guards": "off"}), encoding="utf-8")
    assert run(repo, "swap") == 1
    assert "new_guards" in capsys.readouterr().err
    assert not (repo / "COMPLETED_HANDOFFS").exists()


def test_ask_swap_works_in_a_repo_with_no_gates_json(repo, capsys):
    """Every work ticket has no gates.json (ticket_start.py makes none): the flow is on there (final review
    must-fix 1)."""
    (repo / ".claude" / "gates.json").unlink()
    assert run(repo, "ask", "swap") == 0
    assert "COMPLETED_HANDOFFS" in capsys.readouterr().out


def test_swap_is_off_where_the_gates_json_is_broken(repo, monkeypatch, capsys):
    his_yes_given(monkeypatch)
    (repo / ".claude" / "gates.json").write_text("{not json", encoding="utf-8")
    assert run(repo, "swap") == 1
    assert "can't be read" in capsys.readouterr().err
    assert not (repo / "COMPLETED_HANDOFFS").exists()


# ---------- finish ----------

def test_finish_with_his_yes_moves_the_handoff_and_writes_no_new_one(repo, monkeypatch):
    asked = his_yes_given(monkeypatch)
    (repo / "handoffs" / "HANDOFF-new.md").unlink()
    assert run(repo, "finish") == 0
    assert asked == ["finish"]
    assert done_file(repo).read_text(encoding="utf-8") == ALL_TICKED
    assert not (repo / "handoffs" / "HANDOFF.md").exists()


def test_finish_without_his_yes_moves_nothing(repo, monkeypatch):
    his_yes_given(monkeypatch, answer=False)
    assert run(repo, "finish") == 1
    assert (repo / "handoffs" / "HANDOFF.md").is_file()


def test_finish_with_an_open_box_is_refused(repo, monkeypatch):
    his_yes_given(monkeypatch)
    (repo / "handoffs" / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
    assert run(repo, "finish") == 1
    assert not (repo / "COMPLETED_HANDOFFS").exists()


# ---------- the command line ----------

def test_a_bad_command_is_one_plain_sentence(repo, capsys):
    assert run(repo, "jump") == 1
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "swap" in err


def test_the_whole_flow_with_a_real_yes(repo, tmp_path):
    """ask -> his yes (typed, in the transcript) -> swap. his_yes.py is not faked here."""
    talk = tmp_path / "talk.jsonl"
    talk.write_text(json.dumps({"promptId": "p1", "origin": {"kind": "human"}}) + "\n", encoding="utf-8")
    assert run(repo, "ask", "swap") == 0
    swap.his_yes.note({"prompt": "yes", "cwd": str(repo), "prompt_id": "p1", "transcript_path": str(talk)})
    assert run(repo, "swap") == 0
    assert done_file(repo).is_file()


def test_a_failed_put_back_is_one_plain_sentence(repo, monkeypatch, capsys):
    his_yes_given(monkeypatch)
    calls = []
    real_replace = swap.os.replace

    def first_only(source, target):
        calls.append(source)
        if len(calls) > 1:
            raise PermissionError("locked")
        real_replace(source, target)

    monkeypatch.setattr(swap.os, "replace", first_only)
    assert run(repo, "swap") == 1
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "COMPLETED_HANDOFFS" in err


# ---------- the card syncs before the move (M12a: "sync before the move", design review finding 6) ----------

import notes  # noqa: E402
import project_note as pn  # noqa: E402

EARLIER = "- 2026-12-14 — the plant list read from the CSV\n"      # same day, not carried to the new handoff


@pytest.fixture
def carded(tmp_path, repo):
    """The repo as work_repos/garden, with a dashboard card not synced since the old handoff's last lines.

    The old handoff has two Last update lines of the newest day; the new one carries only one of them.
    The card reads the newest day's lines of HANDOFF.md: the earlier one reaches it only from the old handoff.
    """
    work_repos = tmp_path / "work_repos"
    work_repos.mkdir()
    work = work_repos / "garden"
    repo.rename(work)
    projects = tmp_path / "projects"
    projects.mkdir()
    settings = f"projects_folder={projects}\nwork_repos_folder={work_repos}\n"
    (work_repos / "settings.ini").write_text(settings, encoding="utf-8")       # run() reads it: next to the repo
    notes.new_project(projects, "garden")
    old = ALL_TICKED.replace("## Last update\n", "## Last update\n" + EARLIER)
    (work / "handoffs" / "HANDOFF.md").write_text(old, encoding="utf-8")
    return work, projects


def history(projects):
    text = (notes.find_project(projects, "garden") / notes.NOTE_FILE).read_text(encoding="utf-8")
    return [(h["date"], h["text"]) for h in notes.read_history(text)]


def test_the_real_swap_syncs_the_card_before_the_old_handoff_moves(carded, tmp_path):
    """The whole flow, his yes typed for real. The earlier line is only in the old handoff: the card has it only
    when the sync ran before the move."""
    work, projects = carded
    talk = tmp_path / "talk.jsonl"
    talk.write_text(json.dumps({"promptId": "p1", "origin": {"kind": "human"}}) + "\n", encoding="utf-8")
    assert run(work, "ask", "swap") == 0
    swap.his_yes.note({"prompt": "yes", "cwd": str(work), "prompt_id": "p1", "transcript_path": str(talk)})
    assert run(work, "swap") == 0
    assert done_file(work).is_file()
    said = [text for _, text in history(projects)]
    assert any(text.startswith("the plant list read from the CSV") for text in said)
    assert sum(text.startswith("watering list drawn") for text in said) == 1


def test_finish_syncs_the_card_before_the_handoff_moves(carded, monkeypatch):
    work, projects = carded
    his_yes_given(monkeypatch)
    assert run(work, "finish") == 0
    assert any(text.startswith("the plant list read from the CSV") for _, text in history(projects)), history(projects)


def test_a_card_that_cannot_be_written_moves_nothing(carded, monkeypatch, capsys):
    """The card stays the only copy of the older lines once the handoff moves: no sync = no move."""
    work, projects = carded
    his_yes_given(monkeypatch)

    def locked(path, text):
        raise PermissionError("locked")

    monkeypatch.setattr(notes, "safe_write", locked)
    assert run(work, "swap") == 1
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "dashboard card" in err and "Nothing was moved" in err
    assert (work / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8").count(EARLIER) == 1
    assert not (work / "COMPLETED_HANDOFFS").exists()


def test_a_card_that_cannot_be_written_keeps_his_yes(carded, monkeypatch, tmp_path):
    """His yes typed for real (not faked): a locked card refuses, and after he closes note.md, the same yes still
    counts, as the refusal says ("then run this again"). Review finding: the yes was used up before the sync."""
    work, projects = carded
    talk = tmp_path / "talk.jsonl"
    talk.write_text(json.dumps({"promptId": "p1", "origin": {"kind": "human"}}) + "\n", encoding="utf-8")
    assert run(work, "ask", "swap") == 0
    swap.his_yes.note({"prompt": "yes", "cwd": str(work), "prompt_id": "p1", "transcript_path": str(talk)})

    def locked(path, text):
        raise PermissionError("locked")

    with monkeypatch.context() as patch:
        patch.setattr(notes, "safe_write", locked)
        assert run(work, "swap") == 1
    assert not (work / "COMPLETED_HANDOFFS").exists()
    assert run(work, "swap") == 0
    assert done_file(work).is_file()


def test_a_repo_without_a_card_still_swaps(carded, monkeypatch):
    """A repo in work_repos with no dashboard card (or no settings.ini, as in the tests above): nothing to sync."""
    work, projects = carded
    shutil.rmtree(notes.find_project(projects, "garden"))
    his_yes_given(monkeypatch)
    assert run(work, "swap") == 0
    assert done_file(work).is_file()
