"""Milestone 4: work_jira is now called work_repos. Old settings and old cards must keep working.

Read both words, write only the new one:
- settings.ini: work_repos_folder=, else the old work_jira_folder=.
- cards: new cards say source: work_repos; a card that says source: work_jira is still a work card.
"""
import json
import os
from datetime import datetime


import notes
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

def test_an_old_work_jira_card_still_follows_its_folder():
    assert notes.linked_folder({"source": "work_jira", "folder": "C:\\w\\DEMO-1"}) == "C:\\w\\DEMO-1"
    assert notes.linked_folder({"source": "work_repos", "folder": "C:\\w\\DEMO-1"}) == "C:\\w\\DEMO-1"
    assert notes.linked_folder({"source": "mine", "folder": "C:\\w\\DEMO-1"}) == ""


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


# ---------- the second brain made before the rename ----------

def test_an_old_brain_index_glossary_line_is_not_a_problem(tmp_path):
    import second_brain as sb
    sb.make_starter(tmp_path / sb.BRAIN)
    index = tmp_path / sb.BRAIN / sb.INDEX
    text = index.read_text(encoding="utf-8").replace(sb.TITLE, f"{sb.TITLE}\n\n{sb.OLD_GLOSSARY_LINE}")
    index.write_text(text, encoding="utf-8")
    assert sb.check_index(tmp_path / sb.BRAIN) == []


# ---------- the work folder renamed by hand (README, "Upgrading from work_jira") ----------

