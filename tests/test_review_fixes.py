"""Tests for what the code reviews of the safety, sync and settings pieces found (2026-11-18),
and for the two choices made after them: a History line that grows is replaced, and a notes folder
that can't be reached does not stop the app from starting.

All folders are fake (tmp_path), all IDs are made up, nothing touches the network.
"""
import logging
import os
from datetime import datetime

import pytest

import app as app_module
import brain_projects
import claude_chat
import notes
import second_brain
from app import create_app

NOW = datetime(2026, 10, 23, 9, 30)

NOTE = "---\ntitle: Demo\nstatus: active\n---\nbody text\n\n## History\n- 2026-10-01 · you · first\n"
CP1252_NOTE = "---\ntitle: Café\n---\nbody\n".encode("cp1252")


def make_project(root, folder="DEMO-1", data=NOTE):
    path = root / folder
    path.mkdir(parents=True)
    (path / "note.md").write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return path


def client_for(folder, **kwargs):
    app = create_app(folder, **kwargs)
    app.config.update(TESTING=True)
    return app.test_client()


def make_brain(tmp_path):
    """A made-up second brain: its index and an empty projects/ folder."""
    brain = tmp_path / "brain"
    (brain / "projects").mkdir(parents=True)
    (brain / "index.md").write_text(second_brain.starter_index(), encoding="utf-8")
    return brain


def log_text(last, now="M3 — email the report", after="nothing after it"):
    return f"# DEMO-42 — Tracking log\n\n## Now working on\n{now}\n\n## Next up\n{after}\n\n## Last update\n{last}\n"


# ---------- safety review 1: a broken link in a project must not blank the list ----------

def test_a_dangling_link_in_a_project_does_not_blank_the_dashboard(tmp_path):
    brain = make_brain(tmp_path)
    folder = brain_projects.new_project(brain, "DEMO-1", "Demo", "A goal.")
    try:
        (folder / "gone.md").symlink_to(tmp_path / "nowhere.md")
    except OSError:
        pytest.skip("this machine cannot make symlinks")
    assert [p["id"] for p in brain_projects.list_projects(brain, "", datetime.now())] == ["DEMO-1"]
    answer = client_for(brain).get("/api/projects")
    assert answer.status_code == 200 and [p["id"] for p in answer.json["projects"]] == ["DEMO-1"]


# ---------- safety review 2: one bad note must not stop the global Ask Claude page ----------

def test_all_context_skips_a_page_that_is_not_utf8_and_names_it(tmp_path):
    brain = make_brain(tmp_path)
    brain_projects.new_project(brain, "DEMO-1", "Demo", "A goal.")
    bad = brain / "projects" / "DEMO-2"
    bad.mkdir()
    (bad / "overview.md").write_bytes(CP1252_NOTE)
    blocks, skipped = claude_chat.all_projects_context(brain, "", NOW)
    all_text = "\n".join(b["text"] for b in blocks)
    assert "A goal." in all_text                        # the good project is still sent
    assert len(skipped) == 1 and skipped[0].startswith("DEMO-2") and "UTF-8" in skipped[0]


# ---------- safety review 3: the last net says the real reason and leaves a trace ----------

def test_a_file_error_caught_by_the_last_net_says_why_and_is_logged(tmp_path, monkeypatch, caplog):
    brain = make_brain(tmp_path)

    def disk_full(*args, **kwargs):
        raise OSError(28, "No space left on device", str(brain / "completed_projects" / "DEMO-1" / "overview.md"))
    monkeypatch.setattr(brain_projects, "find_project", disk_full)
    with caplog.at_level(logging.ERROR):
        response = client_for(brain).post("/api/completed/DEMO-1/restore")
    assert response.status_code == 400
    assert "No space left on device" in response.json["error"] and "overview.md" in response.json["error"]
    assert "open in another program" not in response.json["error"]     # that would be a guess, and a wrong one
    assert any(record.exc_info for record in caplog.records)           # the traceback is in the terminal


def test_a_locked_file_caught_by_the_last_net_keeps_the_locked_message(tmp_path, monkeypatch, caplog):
    brain = make_brain(tmp_path)

    def locked(*args, **kwargs):
        raise notes.Locked(notes.LOCKED.format("overview.md"))
    monkeypatch.setattr(brain_projects, "find_project", locked)
    with caplog.at_level(logging.ERROR):
        response = client_for(brain).post("/api/completed/DEMO-1/restore")
    assert response.status_code == 400 and response.json["error"] == notes.LOCKED.format("overview.md")
    assert caplog.records


def test_a_bad_encoding_caught_by_the_last_net_is_logged(tmp_path, monkeypatch, caplog):
    brain = make_brain(tmp_path)

    def not_utf8(*args, **kwargs):
        return b"\xe9".decode("utf-8")
    monkeypatch.setattr(brain_projects, "find_project", not_utf8)
    with caplog.at_level(logging.ERROR):
        response = client_for(brain).post("/api/completed/DEMO-1/restore")
    assert response.status_code == 400 and "UTF-8" in response.json["error"]
    assert any(record.exc_info for record in caplog.records)


# ---------- safety review 4: create's Goal write really goes through the safe save ----------

# ---------- sync review 2 (the user's choice): a log entry that grows replaces its History line ----------

# ---------- sync review 3: how deep "days ago" looks into a work folder ----------

def aged(path, days):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")
    stamp = NOW.timestamp() - days * 86400
    os.utime(path, (stamp, stamp))
    return stamp


def test_newest_change_stops_at_the_depth_it_is_given(tmp_path):
    old = aged(tmp_path / "top.txt", 9)
    near = aged(tmp_path / "a" / "b" / "near.txt", 5)             # 2 folder levels down: counts
    aged(tmp_path / "a" / "b" / "c" / "deep.txt", 1)              # 3 levels down: not looked at
    assert notes.newest_change(tmp_path, 2) == pytest.approx(near)
    assert notes.newest_change(tmp_path, 0) == pytest.approx(old)
    assert notes.newest_change(tmp_path) > near                   # no limit: the deep file is the newest


def test_a_work_cards_days_ago_looks_two_levels_into_its_work_folder(tmp_path):
    work = tmp_path / "work_repos" / "DEMO-42"
    aged(work / "src" / "pkg" / "near.py", 5)
    aged(work / "src" / "pkg" / "deep" / "deep.py", 1)
    card = {"id": "DEMO-42", "status": "active", "priority": "normal", "source": "work_repos",
            "folder": str(work), "updated": NOW.timestamp() - 9 * 86400}
    assert notes.dashboard([card], NOW)[0]["days_ago"] == 5


# ---------- settings review 1: one bad note must not stop the start or crash the setup check ----------

def settings_file(tmp_path, body):
    path = tmp_path / "settings.ini"
    path.write_text(body, encoding="utf-8")
    return path


def test_the_settings_check_counts_work_repos_folders_without_opening_any_page(tmp_path, monkeypatch):
    brain = make_brain(tmp_path)
    work = tmp_path / "work_repos"
    for name in ("DEMO-1", "DEMO-2", ".hidden", "_old"):
        (work / name).mkdir(parents=True)

    def locked(*args, **kwargs):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(brain_projects, "read_overview", locked)       # every page is open in another program
    monkeypatch.setattr(notes, "read_project", locked)
    ini = settings_file(tmp_path, f"brain_folder={brain}\nwork_repos_folder={work}\n")
    _, _, findings = app_module.validate_settings(ini)
    assert [f.text for f in findings if f.level == "bad"] == []
    assert any("(2 project folders)" in f.text for f in findings)


# ---------- the user's choice: a work_repos folder that can't be reached does not stop the start ----------

def test_a_work_repos_folder_that_is_away_is_bad_for_check_setup_but_does_not_stop_the_app(tmp_path):
    brain = make_brain(tmp_path)
    ini = settings_file(tmp_path, f"brain_folder={brain}\nwork_repos_folder={tmp_path / 'nope'}\n")
    _, _, findings = app_module.validate_settings(ini)
    bad = [f for f in findings if f.level == "bad"]
    assert len(bad) == 1 and "does not exist" in bad[0].text and not bad[0].stops_app


def test_a_brain_folder_that_goes_away_after_the_start_says_what_to_do_and_a_reload_fixes_it(tmp_path):
    """The VPN drops while the app runs: the page says what to check, and works again when the folder is back."""
    brain = make_brain(tmp_path)
    brain_projects.new_project(brain, "DEMO-1", "Demo", "A goal.")
    app = app_module.create_app(brain)
    app.config.update(TESTING=True)
    away = brain.with_name("brain-away")
    brain.rename(away)
    response = app.test_client().get("/api/projects")
    assert response.status_code == 500 and "Can't open your second brain folder" in response.json["error"]
    away.rename(brain)                                             # the VPN is back: a reload is enough
    assert app.test_client().get("/api/projects").status_code == 200


# ---------- second review: the grown entry picks the right line, only of the same day, and sync problems leave a trace ----------

def write_log(work, last):
    (work / "tracking_log.md").write_text(log_text(last), encoding="utf-8")


def warnings_in(caplog):
    return [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]


def test_a_note_that_is_not_utf8_is_logged_once(tmp_path, caplog):
    make_project(tmp_path, "DEMO-2", CP1252_NOTE)
    with caplog.at_level(logging.WARNING):
        notes.list_projects(tmp_path)
        notes.list_projects(tmp_path)
    told = warnings_in(caplog)
    assert len(told) == 1 and "DEMO-2" in told[0] and "UTF-8" in told[0]


# ---------- third review: an empty-looking log line, and a card that could not be archived ----------

