"""tools/demo_ticket.py: made-up ticket folders (and their cards) for ticket-flow live tries."""

import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

import notes
import project_note as pn
import work_repos_hooks as hooks
from tools import demo_ticket as demo

NOW = datetime(2026, 12, 5, 10, 30)


@pytest.fixture
def folders(tmp_path):
    work_repos, projects = tmp_path / "work_repos", tmp_path / "projects"
    work_repos.mkdir()
    projects.mkdir()
    return work_repos, projects


@pytest.mark.parametrize("state", demo.STATES)
def test_each_state_reads_back_as_that_state_through_the_hooks(folders, state):
    work_repos, projects = folders
    folder, _ = demo.make(work_repos, projects, state, NOW)
    assert hooks.ticket_state(folder) == state


def test_all_eight_hook_states_are_covered():
    assert set(demo.STATES) == {"new", "old", "waiting", "plan", "build", "done", "reopened", "closed"}


def test_old_state_has_milestone_lines_so_claude_asks_all_four_questions(folders):
    work_repos, projects = folders
    folder, _ = demo.make(work_repos, projects, "old", NOW)
    assert pn.folder_milestones(folder)
    assert hooks.next_step(folder, "old").startswith(hooks.OLD_TICKET_BOTH.format(name=folder.name)[:60])


def test_new_state_is_what_new_project_makes_only_ticket_md(folders):
    work_repos, projects = folders
    folder, _ = demo.make(work_repos, projects, "new", NOW)
    assert [p.name for p in folder.iterdir()] == [pn.TICKET]


@pytest.mark.parametrize("state", [s for s in demo.STATES if s != "new"])
def test_tracking_log_has_the_three_headings_the_sync_reads(folders, state):
    work_repos, projects = folders
    folder, _ = demo.make(work_repos, projects, state, NOW)
    text = (folder / pn.TRACKING_LOG).read_text(encoding="utf-8")
    for heading in pn.HEADINGS.values():
        assert heading + "\n" in text


@pytest.mark.parametrize("state", ["old", "build", "done", "reopened", "closed"])
def test_a_ticket_with_a_plan_has_a_small_script_to_read(folders, state):
    work_repos, projects = folders
    folder, _ = demo.make(work_repos, projects, state, NOW)
    assert (folder / "script" / "x.py").is_file()


@pytest.mark.parametrize("state", ["old", "build", "done", "reopened", "closed"])
def test_the_tests_a_ticked_milestone_names_are_there_and_pass(folders, state):
    """0.2.8: a live try in "done" had Claude notice M2's test_writes_report did not exist."""
    work_repos, projects = folders
    folder, _ = demo.make(work_repos, projects, state, NOW)
    named = {name for _, ticked, rest in pn.milestone_lines(pn.requirements_text(folder)) if ticked
             for name in re.findall(r"\btest_\w+", rest)}
    assert named                                     # every one of these states has a ticked milestone with tests
    code = "".join(p.read_text(encoding="utf-8") for p in (folder / "script").glob("test_*.py"))
    assert {name for name in named if f"def {name}(" not in code} == set()
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(folder / "script")],
                         capture_output=True, text=True, cwd=folder)
    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.parametrize("state", demo.STATES)
def test_make_also_makes_a_dashboard_card_that_follows_the_folder(folders, state):
    work_repos, projects = folders
    folder, card = demo.make(work_repos, projects, state, NOW)
    assert card == projects / folder.name
    fields = notes.parse_note((card / notes.NOTE_FILE).read_text(encoding="utf-8"))[0]
    assert fields["source"] == pn.SOURCE
    assert fields["folder"] == str(folder)


def test_names_count_up_from_9001_and_skip_taken_ones(folders):
    work_repos, projects = folders
    (projects / notes.ARCHIVE_FOLDER / "DEMO-9002 (2026-12-01 09-00)").mkdir(parents=True)
    first, _ = demo.make(work_repos, projects, "new", NOW)
    second, _ = demo.make(work_repos, projects, "closed", NOW)
    assert (first.name, second.name) == ("DEMO-9001", "DEMO-9003")


def test_remove_deletes_the_folder_the_card_and_archived_card_copies(folders):
    work_repos, projects = folders
    folder, card = demo.make(work_repos, projects, "closed", NOW)
    archived = projects / notes.ARCHIVE_FOLDER / f"{folder.name} (2026-12-05 10-31)"
    archived.mkdir(parents=True)
    keep = projects / notes.ARCHIVE_FOLDER / "DEMO-90011"
    keep.mkdir()

    removed = demo.remove(work_repos, projects, folder.name)

    assert set(removed) == {folder, card, archived}
    assert not folder.exists() and not card.exists() and not archived.exists()
    assert keep.exists()


def test_remove_with_nothing_there_removes_nothing(folders):
    work_repos, projects = folders
    assert demo.remove(work_repos, projects, "DEMO-9001") == []


@pytest.mark.parametrize("name", ["my-real-project", "DEMO-", "demo-9001", "DEMO-9001/..", "../DEMO-9001",
                                  "DEMO-9001 (2026-12-05 10-31)", ""])
def test_remove_refuses_any_name_that_is_not_demo_and_digits(folders, name):
    work_repos, projects = folders
    keep = work_repos / "my-real-project"
    keep.mkdir()
    with pytest.raises(demo.DemoError, match="DEMO-"):
        demo.remove(work_repos, projects, name)
    assert keep.exists()


def test_make_never_writes_over_an_existing_folder(folders, monkeypatch):
    work_repos, projects = folders
    (work_repos / "DEMO-9001").mkdir()
    (work_repos / "DEMO-9001" / "mine.txt").write_text("keep", encoding="utf-8")
    monkeypatch.setattr(demo, "next_name", lambda *_: "DEMO-9001")
    with pytest.raises(demo.DemoError, match="already exists"):
        demo.make(work_repos, projects, "closed", NOW)
    assert [p.name for p in (work_repos / "DEMO-9001").iterdir()] == ["mine.txt"]


def test_main_makes_and_removes_using_the_settings_folders(folders, tmp_path, capsys):
    work_repos, projects = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"projects_folder={projects}\nwork_repos_folder={work_repos}\n", encoding="utf-8")

    assert demo.main(["build"], settings=settings, now=NOW) == 0
    assert (work_repos / "DEMO-9001").is_dir()
    assert "DEMO-9001" in capsys.readouterr().out

    assert demo.main(["--remove", "DEMO-9001"], settings=settings, now=NOW) == 0
    assert not (work_repos / "DEMO-9001").exists()
    assert not (projects / "DEMO-9001").exists()


def test_main_prints_a_try_command_that_can_read_the_plugin_and_the_folder_above(folders, tmp_path, capsys):
    """Retro 2026-12-05: without --add-dir, claude -p could not read the side files; without --, it ate the prompt."""
    work_repos, projects = folders
    settings = tmp_path / "settings.ini"
    brain = tmp_path / "_2nd_brain"
    settings.write_text(f"projects_folder={projects}\nwork_repos_folder={work_repos}\nbrain_folder={brain}\n",
                        encoding="utf-8")

    assert demo.main(["new"], settings=settings, now=NOW) == 0
    out = capsys.readouterr().out
    plugin = Path(demo.__file__).resolve().parent.parent / "ticket-flow"
    line = next(row for row in out.splitlines() if "claude -p" in row)
    assert f'--add-dir "{plugin}"' in line and f'--add-dir "{work_repos}"' in line
    assert f'--add-dir "{brain}"' in line                               # 0.2.16: the brain has its own place
    assert line.rstrip().endswith('-- "<your message>"')
    assert "--continue" in out                                         # how to send the next turn
    assert str(work_repos / "DEMO-9001") in out                         # where to run it


def test_main_says_what_to_do_when_work_repos_folder_is_not_set(folders, tmp_path, capsys):
    _, projects = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"projects_folder={projects}\n", encoding="utf-8")
    assert demo.main(["new"], settings=settings, now=NOW) == 1
    assert "work_repos_folder=" in capsys.readouterr().out


def test_main_refusal_is_plain_english_and_exits_1(folders, tmp_path, capsys):
    work_repos, projects = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"projects_folder={projects}\nwork_repos_folder={work_repos}\n", encoding="utf-8")
    assert demo.main(["--remove", "my-real-project"], settings=settings, now=NOW) == 1
    assert "DEMO-" in capsys.readouterr().out


# ---------- review round 1: missing folders and failed writes or deletes are plain English ----------

def test_main_with_a_missing_projects_folder_says_so_and_leaves_no_folder_behind(folders, tmp_path, capsys):
    work_repos, _ = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"projects_folder={tmp_path / 'no-such-folder'}\nwork_repos_folder={work_repos}\n",
                        encoding="utf-8")
    assert demo.main(["closed"], settings=settings, now=NOW) == 1
    assert "projects_folder=" in capsys.readouterr().out
    assert list(work_repos.iterdir()) == []


def test_make_that_fails_to_make_the_card_takes_the_folder_away_again(folders, monkeypatch):
    work_repos, projects = folders

    def locked(*_):
        raise PermissionError(13, "Permission denied", str(projects / "DEMO-9001"))

    monkeypatch.setattr(demo.pn, "create", locked)
    with pytest.raises(demo.DemoError, match="Nothing was made"):
        demo.make(work_repos, projects, "closed", NOW)
    assert list(work_repos.iterdir()) == []


def test_remove_that_fails_on_a_locked_file_says_what_went_and_what_stayed(folders, monkeypatch):
    work_repos, projects = folders
    folder, card = demo.make(work_repos, projects, "closed", NOW)
    real_rmtree = demo.shutil.rmtree

    def rmtree(path):
        if path == card:
            raise PermissionError(13, "Permission denied", str(card / "note.md"))
        real_rmtree(path)

    monkeypatch.setattr(demo.shutil, "rmtree", rmtree)
    with pytest.raises(demo.DemoError) as err:
        demo.remove(work_repos, projects, folder.name)
    said = str(err.value)
    assert f"Deleted {folder}" in said and f"Could not delete {card}" in said and "run this again" in said


def test_make_that_cannot_make_the_folder_deletes_nothing(folders, monkeypatch):
    work_repos, projects = folders
    other = work_repos / "DEMO-9001"

    def appears(self, *args, **kwargs):     # someone else makes the folder just before this run does
        os.mkdir(other)                     # not Path.mkdir: that is this fake
        (other / "theirs.txt").write_text("keep", encoding="utf-8")
        raise FileExistsError(17, "File exists", str(other))

    monkeypatch.setattr(demo.Path, "mkdir", appears)
    with pytest.raises(demo.DemoError, match="Nothing was made"):
        demo.make(work_repos, projects, "closed", NOW)
    monkeypatch.undo()
    assert (other / "theirs.txt").is_file()


# ---------- review round 2: a card made before the failure goes too, and a failed clean-up is told ----------

def test_make_that_fails_after_the_card_exists_takes_card_and_folder_away(folders, monkeypatch):
    work_repos, projects = folders

    def locked(card, name):
        raise PermissionError(13, "Permission denied", str(card / "note.md"))

    monkeypatch.setattr(demo.pn, "fill_jira", locked)       # runs after notes.new_project made the card
    with pytest.raises(demo.DemoError, match="Nothing was made"):
        demo.make(work_repos, projects, "closed", NOW)
    assert list(work_repos.iterdir()) == [] and list(projects.iterdir()) == []


def test_make_whose_clean_up_fails_says_what_stayed_and_how_to_remove_it(folders, monkeypatch):
    work_repos, projects = folders

    def locked(card, name):
        raise PermissionError(13, "Permission denied", str(card / "note.md"))

    def stuck(path, *args, **kwargs):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(demo.pn, "fill_jira", locked)
    monkeypatch.setattr(demo.shutil, "rmtree", stuck)
    with pytest.raises(demo.DemoError) as err:
        demo.make(work_repos, projects, "closed", NOW)
    said = str(err.value)
    assert "Nothing was made" not in said
    assert str(work_repos / "DEMO-9001") in said and str(projects / "DEMO-9001") in said
    assert "--remove DEMO-9001" in said
