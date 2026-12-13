"""Milestone 4: work_jira is now called work_repos. Old settings and old cards must keep working.

Read both words, write only the new one:
- settings.ini: work_repos_folder=, else the old work_jira_folder=.
- cards: new cards say source: work_repos; a card that says source: work_jira is still a work card.
"""
import json
import os
from datetime import datetime

import pytest

import notes
import project_note as pn
from check_setup import pasted_hook_events

NOW = datetime(2026, 12, 13, 9, 0)


def ini(tmp_path, text):
    file = tmp_path / "settings.ini"
    file.write_text("projects_folder=C:\\p\n" + text, encoding="utf-8")
    return notes.load_settings(file)


# ---------- settings.ini ----------

def test_new_settings_name_is_read(tmp_path):
    assert ini(tmp_path, "work_repos_folder=C:\\new\n")["work_repos_folder"] == "C:\\new"


def test_old_settings_name_still_works(tmp_path):
    assert ini(tmp_path, "work_jira_folder=C:\\old\n")["work_repos_folder"] == "C:\\old"


def test_new_settings_name_wins_when_both_are_there(tmp_path):
    settings = ini(tmp_path, "work_jira_folder=C:\\old\nwork_repos_folder=C:\\new\n")
    assert settings["work_repos_folder"] == "C:\\new"


def test_no_work_folder_line_at_all_stays_missing(tmp_path):
    assert "work_repos_folder" not in ini(tmp_path, "")


# ---------- cards ----------

def card(root, name, source):
    folder = notes.new_project(root, name)
    note = folder / notes.NOTE_FILE
    note.write_text(notes.set_fields(note.read_text(encoding="utf-8"),
                                     {"source": source, "folder": str(root.parent / "work" / name)}), encoding="utf-8")
    return folder


def test_new_cards_say_work_repos(tmp_path):
    work = tmp_path / "work_repos" / "DEMO-1"
    work.mkdir(parents=True)
    projects = tmp_path / "projects"
    projects.mkdir()
    made, _ = pn.create(projects, work, "", "", NOW)
    fields = notes.parse_note((made / notes.NOTE_FILE).read_text(encoding="utf-8"))[0]
    assert fields["source"] == "work_repos"


def test_an_old_work_jira_card_still_follows_its_folder():
    assert notes.linked_folder({"source": "work_jira", "folder": "C:\\w\\DEMO-1"}) == "C:\\w\\DEMO-1"
    assert notes.linked_folder({"source": "work_repos", "folder": "C:\\w\\DEMO-1"}) == "C:\\w\\DEMO-1"
    assert notes.linked_folder({"source": "mine", "folder": "C:\\w\\DEMO-1"}) == ""


def test_archive_check_moves_an_old_work_jira_card_whose_folder_left(tmp_path):
    projects, work = tmp_path / "projects", tmp_path / "work"
    projects.mkdir()
    (work / "DEMO-1").mkdir(parents=True)                 # still here
    card(projects, "DEMO-1", "work_jira")
    card(projects, "DEMO-2", "work_jira")                 # its folder left (moved to prod)
    card(projects, "DEMO-3", "work_repos")                # its folder left too
    assert pn.archive_gone(projects, work, NOW) == ["DEMO-2", "DEMO-3"]


# ---------- check_setup: hooks pasted by hand before the plugin ----------

def test_pasted_hooks_are_found_under_both_file_names(tmp_path):
    file = tmp_path / "settings.json"
    groups = {"Stop": [{"hooks": [{"command": "python C:\\wa\\work_jira_hooks.py stop"}]}],
              "SessionStart": [{"hooks": [{"command": "python C:\\wa\\work_repos_hooks.py session-start"}]}],
              "PreToolUse": [{"hooks": [{"command": "python other.py"}]}]}
    file.write_text(json.dumps({"hooks": groups}), encoding="utf-8")
    assert sorted(pasted_hook_events(file)) == ["SessionStart", "Stop"]
    assert os.path.exists(file)


# ---------- History lines written before the rename ----------

OLD_MOVED = "Folder left work_jira (moved to prod): archived automatically"
OLD_BACK = "Folder back in work_jira: restored automatically"


def with_history(root, name, said):
    folder = notes.new_project(root, name)
    note = folder / notes.NOTE_FILE
    note.write_text(notes.add_history(note.read_text(encoding="utf-8"), said, "2026-11-02", who=pn.WHO),
                    encoding="utf-8")
    return folder


def test_an_old_moved_to_prod_line_still_counts(tmp_path):
    assert pn.last_event(with_history(tmp_path, "DEMO-1", OLD_MOVED) / notes.NOTE_FILE) == pn.MOVED_TO_PROD
    assert pn.last_event(with_history(tmp_path, "DEMO-2", OLD_BACK) / notes.NOTE_FILE) == pn.BACK_FROM_PROD


def test_completed_tab_shows_moved_to_prod_and_its_date_for_an_old_line(tmp_path):
    row = pn.completed_row(with_history(tmp_path, "DEMO-1", OLD_MOVED))
    assert (row["ended"], row["finished"]) == ("Moved to prod", "2026-11-02")


# ---------- the second brain made before the rename ----------

def test_an_old_brain_index_glossary_line_is_not_a_problem(tmp_path):
    import second_brain as sb
    sb.make_starter(tmp_path / sb.BRAIN)
    index = tmp_path / sb.BRAIN / sb.INDEX
    text = index.read_text(encoding="utf-8").replace(sb.TITLE, f"{sb.TITLE}\n\n{sb.OLD_GLOSSARY_LINE}")
    index.write_text(text, encoding="utf-8")
    assert sb.check_index(tmp_path / sb.BRAIN) == []


# ---------- the work folder renamed by hand (README, "Upgrading from work_jira") ----------

def test_a_card_gets_its_new_folder_path_after_the_parent_folder_is_renamed(tmp_path):
    from test_project_note import projects, work_project
    work = work_project(tmp_path, "ABC-1")
    made, _ = pn.create(projects(tmp_path), work, "", "", NOW)
    note = made / notes.NOTE_FILE
    old = str(tmp_path / "work_jira" / "ABC-1")              # what the card said before the rename
    note.write_text(notes.set_fields(note.read_text(encoding="utf-8"), {"folder": old}), encoding="utf-8")
    assert pn.sync_all(projects(tmp_path), work.parent, NOW) == ["ABC-1"]
    assert notes.linked_folder(notes.parse_note(note.read_text(encoding="utf-8"))[0]) == str(work)
    assert pn.sync_all(projects(tmp_path), work.parent, NOW) == []      # once fixed, no sync on every refresh


@pytest.mark.skipif(os.name == "nt", reason="making a folder link on Windows needs admin rights")
def test_the_same_folder_by_another_path_is_no_reason_to_sync_again(tmp_path):
    from test_project_note import projects, work_project
    work = work_project(tmp_path, "ABC-1")
    pn.create(projects(tmp_path), work.resolve(), "", "", NOW)     # the hooks save the resolved path
    pn.sync_all(projects(tmp_path), work.parent, NOW)
    link = tmp_path / "link_to_work"
    link.symlink_to(work.parent, target_is_directory=True)          # settings.ini names the folder another way
    assert pn.sync_all(projects(tmp_path), link, NOW) == []


def test_fixing_only_the_folder_path_keeps_the_cards_days_ago(tmp_path):
    from test_project_note import projects, work_project
    work = work_project(tmp_path, "ABC-1")
    made, _ = pn.create(projects(tmp_path), work, "", "", NOW)
    note = made / notes.NOTE_FILE
    old = str(tmp_path / "work_jira" / "ABC-1")
    note.write_text(notes.set_fields(note.read_text(encoding="utf-8"), {"folder": old}), encoding="utf-8")
    twenty_days_ago = note.stat().st_mtime - 20 * 24 * 3600
    os.utime(note, (twenty_days_ago, twenty_days_ago))           # the card was last touched 20 days ago
    assert pn.sync_all(projects(tmp_path), work.parent, NOW) == ["ABC-1"]
    assert str(work) in note.read_text(encoding="utf-8")          # the path is fixed ...
    assert note.stat().st_mtime == twenty_days_ago                # ... and the card still looks 20 days old
