"""Slice 2: the Flask app serves the dashboard page and the projects as JSON.

Since M3b every route reads and writes the second brain: a made-up brain in tmp, a made-up work_repos, a fake
Claude, no network. (The write buttons are also tested in test_dashboard_writes.py.)
"""
import io
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

import app as app_module
import brain_projects
import notes
import second_brain
import slack_inbox
from app import create_app, load_settings

TODAY = f"{date.today():%Y-%m-%d}"


def make_brain(tmp_path):
    """A made-up second brain: its index with the projects and completed_projects headings, and projects/."""
    brain = tmp_path / "brain"
    (brain / "projects").mkdir(parents=True)
    (brain / "index.md").write_text(second_brain.starter_index(), encoding="utf-8")
    return brain


def make_brain_project(brain, name, title="", priority="normal", jira="", days_ago=0, goal="A goal.", **extra):
    """Create brain/projects/NAME/ (overview.md and its index line), last changed `days_ago` days ago."""
    folder = brain_projects.new_project(brain, name, title, goal, jira=jira)
    changes = {"priority": priority, **extra}
    brain_projects.set_overview(folder, changes)
    stamp = (datetime.now() - timedelta(days=days_ago)).timestamp()     # calendar days: right across a clock change
    os.utime(folder / "overview.md", (stamp, stamp))
    return folder


def page(folder, name):
    return (folder / name).read_text(encoding="utf-8")


@pytest.fixture
def brain(tmp_path):
    return make_brain(tmp_path)


@pytest.fixture
def client(tmp_path, brain):
    app = create_app(brain, home=tmp_path / "home")
    app.config.update(TESTING=True)
    return app.test_client()


# ---------- pages ----------

def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Your projects" in response.text


# ---------- /api/projects ----------

def test_api_projects_empty_folder_gives_empty_list(client):
    assert client.get("/api/projects").json["projects"] == []


def test_api_projects_returns_dashboard_rows(brain, client):
    old = make_brain_project(brain, "DEMO-1111", title="Old one", days_ago=10)
    (old / "requirements.md").write_text("# req\n\n## Milestones\n- [ ] M1 — go · Done when: 1 test\n", encoding="utf-8")
    stamp = (datetime.now() - timedelta(days=10)).timestamp()
    os.utime(old / "requirements.md", (stamp, stamp))      # an idea is never "quiet": it needs a requirements.md
    make_brain_project(brain, "DEMO-2222", title="Hot one", priority="critical")

    rows = client.get("/api/projects").json["projects"]

    assert [r["id"] for r in rows] == ["DEMO-2222", "DEMO-1111"]   # critical first
    assert rows[1]["quiet"] is True
    assert rows[1]["days_ago"] == 10
    assert "body" not in rows[0]        # the list doesn't need the page text


def test_api_projects_sends_today_for_the_page_header(client):
    assert client.get("/api/projects").json["today"] == time.strftime("%Y-%m-%d")


# ---------- settings.ini ----------

def test_load_settings_reads_windows_path_without_section_header(tmp_path):
    ini = tmp_path / "settings.ini"
    ini.write_text("brain_folder=C:\\Users\\me\\Desktop\\_2nd_brain\n"
                   "jira_url=https://jira.example.com\n", encoding="utf-8")
    settings = load_settings(ini)
    assert settings["brain_folder"] == "C:\\Users\\me\\Desktop\\_2nd_brain"
    assert settings["jira_url"] == "https://jira.example.com"


def test_load_settings_missing_file_explains_what_to_do(tmp_path):
    with pytest.raises(SystemExit, match="settings.ini.example"):
        load_settings(tmp_path / "settings.ini")


# ---------- slice 3: one project card ----------

def open_card(client, project_id="DEMO-1111"):
    return client.get(f"/api/projects/{project_id}").json


FORM = {"title": "Fix alarms", "priority": "high", "tags": "sql", "working_on": "M2 — parse", "next": "call vendor",
        "jira": "DEMO-1111"}


def test_api_project_returns_fields_text_stamp_and_history(brain, client):
    make_brain_project(brain, "DEMO-1111", title="Fix alarms", days_ago=2)
    card = open_card(client)
    assert card["project"]["title"] == "Fix alarms"
    assert card["project"]["days_ago"] == 2
    assert card["text"].startswith("---\ntitle: Fix alarms\n")
    assert card["stamp"]
    assert card["history"] == []


def test_api_project_unknown_or_unsafe_id_is_404(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    second_brain.move_project_folder(brain, "DEMO-1111", done=True)       # a finished project is not an open card
    for bad in ["missing", "completed_projects", "..", ".hidden", "DEMO-1111"]:
        assert client.get(f"/api/projects/{bad}").status_code == 404, bad


def test_save_fields_writes_the_pages_and_the_dashboard_sees_it(brain, client):
    folder = make_brain_project(brain, "DEMO-1111", title="Old")
    stamp = open_card(client)["stamp"]
    response = client.post("/api/projects/DEMO-1111/fields", json={"fields": FORM, "stamp": stamp})
    assert response.status_code == 200
    assert response.json["stamp"] != stamp
    row = open_card(client)["project"]
    assert (row["title"], row["priority"], row["tags"], row["jira"]) == ("Fix alarms", "high", "sql", "DEMO-1111")
    assert (row["working_on"], row["next"]) == ("M2 — parse", "call vendor")     # no repo: they go to handoff.md
    assert brain_projects.read_overview(folder)["title"] == "Fix alarms"


def test_save_fields_needs_a_title_and_a_known_priority(brain, client):
    folder = make_brain_project(brain, "DEMO-1111", title="Old")
    before = page(folder, "overview.md")
    stamp = open_card(client)["stamp"]
    for bad in [{"title": "  "}, {"priority": "urgent"}]:
        response = client.post("/api/projects/DEMO-1111/fields", json={"fields": {**FORM, **bad}, "stamp": stamp})
        assert response.status_code == 400, bad
        assert response.json["error"]
    assert page(folder, "overview.md") == before and not (folder / "handoff.md").exists()


def test_save_fields_conflict_then_save_mine_anyway(brain, client):
    folder = make_brain_project(brain, "DEMO-1111", title="Old")
    stamp = open_card(client)["stamp"]
    brain_projects.add_update(folder, "Claude wrote this", date(2026, 12, 18))      # someone saves a page
    handoff = folder / "handoff.md"
    os.utime(handoff, ns=(5_000_000_000, 5_000_000_000))

    first = client.post("/api/projects/DEMO-1111/fields", json={"fields": FORM, "stamp": stamp})
    assert first.status_code == 409
    assert "title: Old" in page(folder, "overview.md")       # nothing written yet

    forced = client.post("/api/projects/DEMO-1111/fields", json={"fields": FORM, "stamp": stamp, "force": True})
    assert forced.status_code == 200
    assert "title: Fix alarms" in page(folder, "overview.md")
    assert "Claude wrote this" in page(folder, "handoff.md")        # their line is still there


def test_add_history_line(brain, client):
    """The card's Note button (it took the place of "Add a line to the history"). More: test_two_way_page.py."""
    folder = make_brain_project(brain, "DEMO-1111", title="Old")
    response = client.post("/api/projects/DEMO-1111/message",
                           json={"kind": "note", "text": "Senior said: Northeast only"})
    assert response.status_code == 200
    first = open_card(client)["history"][0]
    assert first == {"date": TODAY, "text": "Dashboard note: Senior said: Northeast only"}
    assert page(folder, "handoff.md").splitlines()[-1] == f"- {TODAY} — Dashboard note: Senior said: Northeast only"


def test_the_old_history_and_raw_note_routes_are_gone(brain, client):
    make_brain_project(brain, "DEMO-1111", title="Old")
    assert client.post("/api/projects/DEMO-1111/history", json={"text": "x", "stamp": "x"}).status_code == 404
    assert client.post("/api/projects/DEMO-1111/note", json={"text": "x", "stamp": "x"}).status_code == 404


# ---------- slice 4: meetings, drafts and raw files ----------

def make_file(brain, dir, name, data=b"hello\n"):
    path = brain / "projects" / "DEMO-1111" / dir / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    return path


URL = "/api/projects/DEMO-1111/files"


def test_card_lists_meeting_draft_and_raw_files(brain, client):
    """The card lists the brain's meetings, drafts and raw folders (more: test_dashboard_values.py)."""
    folder = make_brain_project(brain, "DEMO-1111", title="P")
    (folder / "meetings").mkdir()
    (folder / "meetings" / "2026-10-15.md").write_bytes(b"hello\n")
    assert open_card(client)["files"] == {"meetings": [{"name": "2026-10-15.md", "size": 6}], "drafts": [], "raw": []}


def test_open_text_file_image_bytes_and_bad_paths(brain, client):
    folder = make_brain_project(brain, "DEMO-1111", title="P")
    (folder / "raw").mkdir()
    (folder / "raw" / "a b.txt").write_bytes(b"text\n")
    (folder / "raw" / "shot.png").write_bytes(b"\x89PNG")
    (folder / "raw" / ".hidden").write_bytes(b"x")
    opened = client.get(f"{URL}/raw/a%20b.txt").json
    assert (opened["kind"], opened["text"]) == ("text", "text\n") and opened["stamp"]
    assert client.get(f"{URL}/raw/shot.png").json["kind"] == "image"
    assert client.get(f"{URL}/raw/shot.png/bytes").data == b"\x89PNG"
    for bad in ["raw/missing.txt", "archive/a%20b.txt", "sessions/a%20b.txt", "raw/..%2Foverview.md", "raw/.hidden"]:
        assert client.get(f"{URL}/{bad}").status_code == 404, bad


def test_new_file_cleans_the_name_and_refuses_a_taken_one(brain, client):
    folder = make_brain_project(brain, "DEMO-1111", title="P")
    response = client.post(f"{URL}/meetings", json={"name": "my notes?.md"})
    assert response.json["name"] == "my_notes.md"
    assert (folder / "meetings" / "my_notes.md").is_file()
    assert client.post(f"{URL}/meetings", json={"name": "my notes?.md"}).status_code == 400
    assert client.post(f"{URL}/meetings", json={"name": ".."}).status_code == 400
    assert client.post(f"{URL}/archive", json={"name": "x.md"}).status_code == 404
    assert client.post(f"{URL}/sessions", json={"name": "x.md"}).status_code == 404


def test_save_file_conflict_then_save_mine_anyway(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    path = make_file(brain, "meetings", "s.md", b"old\n")
    stamp = notes.file_stamp(path)
    path.write_text("theirs\n", encoding="utf-8")
    os.utime(path, ns=(5_000_000_000, 5_000_000_000))
    assert client.post(f"{URL}/meetings/s.md", json={"text": "mine\n", "stamp": stamp}).status_code == 409
    forced = client.post(f"{URL}/meetings/s.md", json={"text": "mine\n", "stamp": stamp, "force": True})
    assert forced.status_code == 200 and forced.json["stamp"]
    assert path.read_text(encoding="utf-8") == "mine\n"


def test_save_refuses_a_file_that_is_not_text(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    path = make_file(brain, "raw", "shot.png", b"\x89PNG")
    stamp = notes.file_stamp(path)
    assert client.post(f"{URL}/raw/shot.png", json={"text": "oops", "stamp": stamp}).status_code == 400
    assert path.read_bytes() == b"\x89PNG"


def test_rename_and_delete_file(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    make_file(brain, "raw", "a.txt")
    make_file(brain, "raw", "b.txt")
    assert client.post(f"{URL}/raw/a.txt/rename", json={"name": "b.txt"}).status_code == 400
    assert client.post(f"{URL}/raw/a.txt/rename", json={"name": "c d.txt"}).json["name"] == "c_d.txt"
    assert client.post(f"{URL}/raw/c_d.txt/delete").status_code == 200
    project = brain / "projects" / "DEMO-1111"
    assert (project / "archive" / "raw" / "c_d.txt").is_file()
    assert [f["name"] for f in brain_projects.list_files(project)["raw"]] == ["b.txt"]


def test_upload_goes_to_raw_and_never_overwrites(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    make_file(brain, "raw", "shot.png", b"old")
    response = client.post("/api/projects/DEMO-1111/upload", content_type="multipart/form-data",
                           data={"files": [(io.BytesIO(b"new"), "shot.png"), (io.BytesIO(b"t"), "my log.txt")]})
    names = response.json["names"]
    assert names[0].startswith("shot (") and names[1] == "my_log.txt"
    assert (brain / "projects" / "DEMO-1111" / "raw" / "shot.png").read_bytes() == b"old"


def test_upload_too_big_gives_a_clear_error(brain):
    app = create_app(brain)
    app.config.update(TESTING=True, MAX_CONTENT_LENGTH=10)
    make_brain_project(brain, "DEMO-1111", title="P")
    response = app.test_client().post("/api/projects/DEMO-1111/upload", content_type="multipart/form-data",
                                      data={"files": [(io.BytesIO(b"x" * 100), "big.bin")]})
    assert response.status_code == 413 and "too big" in response.json["error"]


# ---------- slice 4 review fixes ----------

def test_requests_from_other_websites_are_refused(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    make_file(brain, "raw", "a.txt")
    evil = client.post(f"{URL}/raw/a.txt/delete", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    assert (brain / "projects" / "DEMO-1111" / "raw" / "a.txt").is_file()
    ours = client.post(f"{URL}/raw/a.txt/delete", headers={"Origin": "http://localhost"})
    assert ours.status_code == 200


def test_bytes_only_serves_images(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    make_file(brain, "raw", "page.html", b"<script>alert(1)</script>")
    assert client.get(f"{URL}/raw/page.html/bytes").status_code == 404


def test_locked_file_gives_a_clear_error(brain, client, monkeypatch):
    make_brain_project(brain, "DEMO-1111", title="P")
    make_file(brain, "raw", "a.txt")
    def locked(*args, **kwargs):
        raise PermissionError("in use")
    monkeypatch.setattr(notes, "archive_file", locked)
    monkeypatch.setattr(notes, "rename_file", locked)
    for path, body in [("delete", None), ("rename", {"name": "b.txt"})]:
        response = client.post(f"{URL}/raw/a.txt/{path}", json=body)
        assert response.status_code == 400 and "open in another program" in response.json["error"], path


# ---------- slice 5, now the Completed tab (G2): ✓ Complete, Restore ----------

def test_complete_then_completed_list_then_restore(brain, client):
    make_brain_project(brain, "DEMO-1111", title="Old work")

    assert client.post("/api/projects/DEMO-1111/complete").status_code == 200
    assert not (brain / "projects" / "DEMO-1111").exists()                   # the folder left projects/ ...
    done = brain / "completed_projects" / "DEMO-1111"                        # ... for completed_projects/
    assert brain_projects.read_overview(done)["title"] == "Old work"
    data = client.get("/api/projects").json
    assert data["projects"] == []
    assert [(row["id"], row["title"], row["ended"]) for row in data["completed"]] == [("DEMO-1111", "Old work", "Completed")]

    restored = client.post("/api/completed/DEMO-1111/restore")
    assert restored.json == {"id": "DEMO-1111"}
    assert (brain / "projects" / "DEMO-1111" / "overview.md").is_file() and not done.exists()
    assert [h["text"] for h in open_card(client)["history"]] == ["Restored from Completed", "Completed"]
    assert client.get("/api/projects").json["completed"] == []


def test_restore_unknown_or_unsafe_targets_is_404(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    assert client.post("/api/completed/DEMO-1111/restore").status_code == 404   # open, not completed
    assert client.post("/api/completed/nope/restore").status_code == 404
    assert client.post("/api/completed/..%2FDEMO-1111/restore").status_code == 404
    assert client.post("/api/projects/nope/complete").status_code == 404


def test_complete_and_restore_locked_give_a_clear_error(brain, client, monkeypatch):
    folder = make_brain_project(brain, "DEMO-1111", title="P")
    def locked(*args, **kwargs):
        raise PermissionError("in use")
    monkeypatch.setattr(notes.os, "rename", locked)
    response = client.post("/api/projects/DEMO-1111/complete")
    assert response.status_code == 400 and "open in another program" in response.json["error"]
    assert (folder / "overview.md").is_file()           # the folder stayed where it was
    assert not (folder / "handoff.md").exists()         # and the "Completed" line was taken back
    assert not (brain / "completed_projects" / "DEMO-1111").exists()
    monkeypatch.undo()
    client.post("/api/projects/DEMO-1111/complete")
    monkeypatch.setattr(notes.os, "rename", locked)
    again = client.post("/api/completed/DEMO-1111/restore")
    assert again.status_code == 400 and "open in another program" in again.json["error"]
    assert (brain / "completed_projects" / "DEMO-1111" / "overview.md").is_file()


def test_complete_requests_from_other_websites_are_refused(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    evil = client.post("/api/projects/DEMO-1111/complete", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    assert (brain / "projects" / "DEMO-1111" / "overview.md").is_file()


# ---------- slice 6: Open notes folder, Open in Jira ----------

def test_open_folder_asks_the_computer_to_open_the_project_folder(brain, client, monkeypatch):
    opened = []
    monkeypatch.setattr(app_module, "open_in_file_manager", opened.append)   # fake: no real window in tests
    make_brain_project(brain, "DEMO-1111", title="P")
    assert client.post("/api/projects/DEMO-1111/open-folder").json == {"ok": True}
    assert opened == [brain / "projects" / "DEMO-1111"]


def test_open_folder_unknown_project_or_other_website_does_nothing(brain, client, monkeypatch):
    opened = []
    monkeypatch.setattr(app_module, "open_in_file_manager", opened.append)
    make_brain_project(brain, "DEMO-1111", title="P")
    assert client.post("/api/projects/nope/open-folder").status_code == 404
    evil = client.post("/api/projects/DEMO-1111/open-folder", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    assert opened == []


def test_open_folder_failure_gives_a_clear_error(brain, client, monkeypatch):
    def broken(path):
        raise OSError("no file manager")
    monkeypatch.setattr(app_module, "open_in_file_manager", broken)
    make_brain_project(brain, "DEMO-1111", title="P")
    response = client.post("/api/projects/DEMO-1111/open-folder")
    assert response.status_code == 400 and "Could not open" in response.json["error"]


def test_card_sends_jira_url_without_trailing_slash(brain):
    app = create_app(brain, jira_url="https://jira.example.com/")
    make_brain_project(brain, "DEMO-1111", title="P")
    assert app.test_client().get("/api/projects/DEMO-1111").json["jira_url"] == "https://jira.example.com"


def test_card_jira_url_is_empty_when_not_set(brain, client):
    make_brain_project(brain, "DEMO-1111", title="P")
    assert client.get("/api/projects/DEMO-1111").json["jira_url"] == ""


def test_jira_url_without_https_counts_as_not_set(brain):
    """'jira.example.com' alone would open as a page of this app, not Jira."""
    app = create_app(brain, jira_url="jira.example.com")
    make_brain_project(brain, "DEMO-1111", title="P")
    assert app.test_client().get("/api/projects/DEMO-1111").json["jira_url"] == ""


def test_open_in_file_manager_uses_explorer_on_windows_and_open_on_mac(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(app_module.os, "startfile", calls.append, raising=False)   # only exists on Windows
    monkeypatch.setattr(app_module.subprocess, "run", lambda args, check: calls.append(args))
    monkeypatch.setattr(app_module.sys, "platform", "win32")
    app_module.open_in_file_manager(tmp_path)
    monkeypatch.setattr(app_module.sys, "platform", "darwin")
    app_module.open_in_file_manager(tmp_path)
    assert calls == [tmp_path, ["open", str(tmp_path)]]


# ---------- + New project ----------

def test_new_project_creates_it_and_cleans_the_name(brain, client):
    response = client.post("/api/projects", json={"id": "my idea", "title": ""})
    assert response.json == {"id": "my_idea"}
    overview = brain_projects.read_overview(brain / "projects" / "my_idea")      # the saved page
    assert (overview["title"], overview["priority"], overview["jira"]) == ("my_idea", "normal", "")
    assert "(projects/my_idea/overview.md)" in page(brain, "index.md")


def test_new_work_project_fills_jira_for_ticket_ids(brain, tmp_path):
    (tmp_path / "work_repos").mkdir()
    client = create_app(brain, work_repos_folder=str(tmp_path / "work_repos")).test_client()
    client.post("/api/projects", json={"id": "ABC-123", "title": "Fix alarms", "work": True})
    assert brain_projects.read_overview(brain / "projects" / "ABC-123")["jira"] == "ABC-123"


def test_new_project_name_taken_is_a_clear_error_and_changes_nothing(brain, client):
    folder = make_brain_project(brain, "P", title="old")
    before, index = page(folder, "overview.md"), page(brain, "index.md")
    response = client.post("/api/projects", json={"id": "P", "title": "new"})
    assert response.status_code == 400
    assert "already exists" in response.json["error"]
    assert page(folder, "overview.md") == before and page(brain, "index.md") == index


@pytest.mark.parametrize("body", [{"id": "???"}, {}, {"id": None}, ["ABC-123"], "ABC-123"])
def test_new_project_bad_input_is_refused_and_changes_nothing(brain, client, body):
    index = page(brain, "index.md")
    response = client.post("/api/projects", json=body)
    assert response.status_code == 400 and response.json["error"]
    assert list((brain / "projects").iterdir()) == [] and page(brain, "index.md") == index


@pytest.fixture
def work_client(tmp_path, brain):
    (tmp_path / "work_repos").mkdir()
    app = create_app(brain, work_repos_folder=str(tmp_path / "work_repos"))
    app.config.update(TESTING=True)
    return app.test_client()


def test_new_work_project_also_makes_the_work_repos_folder(brain, tmp_path, work_client):
    response = work_client.post("/api/projects", json={"id": "ABC-123", "title": "Alarms", "work": True,
                                                       "description": "Fix it.", "created_by": "Mike"})
    assert response.json == {"id": "ABC-123"}
    folder = brain / "projects" / "ABC-123"
    ticket = page(folder, "requirements.md")             # the pasted ticket goes to the brain, not to the repo
    assert "## The ticket, as pasted (never change)\nCreated by: Mike" in ticket and "Fix it." in ticket
    repo = tmp_path / "work_repos" / "ABC-123"
    assert "second brain, projects/ABC-123/" in page(repo, "CLAUDE.md")
    assert not (repo / "requirements.md").exists() and not (repo / "ticket.md").exists()
    assert brain_projects.read_overview(folder)["jira"] == "ABC-123"


def test_new_work_project_with_a_lowercase_ticket_id_uses_capitals_everywhere(brain, tmp_path, work_client):
    response = work_client.post("/api/projects", json={"id": "abc-123", "title": "Alarms", "work": True})
    assert response.json == {"id": "ABC-123"}
    assert [f.name for f in (tmp_path / "work_repos").iterdir()] == ["ABC-123"]
    assert [f.name for f in (brain / "projects").iterdir()] == ["ABC-123"]
    assert brain_projects.read_overview(brain / "projects" / "ABC-123")["jira"] == "ABC-123"


def test_new_personal_project_name_is_never_capitalised(work_client):
    assert work_client.post("/api/projects", json={"id": "phase-2"}).json == {"id": "phase-2"}


def test_new_personal_project_stays_out_of_work_repos(brain, tmp_path, work_client):
    work_client.post("/api/projects", json={"id": "my idea", "work": False})
    assert list((tmp_path / "work_repos").iterdir()) == []
    assert (brain / "projects" / "my_idea" / "overview.md").is_file()


def test_new_work_project_keeps_an_existing_work_repos_folder(brain, tmp_path, work_client):
    (tmp_path / "work_repos" / "ABC-1").mkdir()
    (tmp_path / "work_repos" / "ABC-1" / "notes.md").write_text("mine", encoding="utf-8")
    response = work_client.post("/api/projects", json={"id": "ABC-1", "work": True, "description": "x"})
    assert [p.name for p in (tmp_path / "work_repos" / "ABC-1").iterdir()] == ["notes.md"]
    assert (brain / "projects" / "ABC-1" / "overview.md").is_file()
    assert "already existed" in response.json["note"]      # the page tells the person the folder was kept as it was


def test_new_work_project_in_a_new_folder_has_no_note(work_client):
    response = work_client.post("/api/projects", json={"id": "ABC-2", "work": True})
    assert "note" not in response.json


def test_new_work_project_without_the_setting_is_refused_and_changes_nothing(brain, tmp_path, client):
    index = page(brain, "index.md")
    response = client.post("/api/projects", json={"id": "ABC-1", "work": True})
    assert response.status_code == 400 and "work_repos_folder=" in response.json["error"]
    assert list((brain / "projects").iterdir()) == [] and page(brain, "index.md") == index
    assert list(tmp_path.iterdir()) == [brain]


def test_new_work_project_name_taken_leaves_work_repos_alone(brain, tmp_path, work_client):
    make_brain_project(brain, "P", title="old")
    response = work_client.post("/api/projects", json={"id": "P", "work": True})
    assert response.status_code == 400 and list((tmp_path / "work_repos").iterdir()) == []


def test_home_page_greys_the_work_box_without_the_setting(client, work_client):
    assert b'id="np-work" disabled' in client.get("/").data
    assert b'id="np-work" checked' in work_client.get("/").data


def test_new_project_null_title_means_no_title(brain, client):
    client.post("/api/projects", json={"id": "P", "title": None})
    assert brain_projects.read_overview(brain / "projects" / "P")["title"] == "P"


@pytest.mark.parametrize("error, says", [(PermissionError("no"), "open in another program"),
                                         (OSError(28, "No space left on device"), "No space left on device"),
                                         (ValueError("that name has a bracket"), "that name has a bracket")])
def test_new_project_other_failures_give_a_readable_json_error(client, monkeypatch, error, says):
    def broken(*args, **kwargs):
        raise error
    monkeypatch.setattr(brain_projects, "new_project", broken)
    response = client.post("/api/projects", json={"id": "P"})
    assert response.status_code == 400 and says in response.json["error"]


# ---------- Ask Claude (project panel) ----------

from tests.test_claude_chat import FakeClaude      # noqa: E402  (same fake as the claude_chat tests)
import claude_chat                                  # noqa: E402


@pytest.fixture
def fake_claude():
    return FakeClaude()


@pytest.fixture
def claude_client(brain, fake_claude):
    make_brain_project(brain, "DEMO-1", title="Demo")        # what Claude reads and Approve saves into
    app = create_app(brain, claude=lambda: fake_claude, model="claude-test")
    app.config.update(TESTING=True)
    return app.test_client()


def test_ask_answers_with_claudes_reply(claude_client, fake_claude):
    response = claude_client.post("/api/projects/DEMO-1/ask", json={"question": "What's next?", "history": []})
    assert response.status_code == 200
    assert response.json["reply"] == "Next: ask the vendor."
    assert response.json["skipped"] == []
    assert fake_claude.request["model"] == "claude-test"
    assert "title: Demo" in fake_claude.request["messages"][0]["content"][0]["text"]


def test_ask_needs_a_question(claude_client):
    assert claude_client.post("/api/projects/DEMO-1/ask", json={"question": "  "}).status_code == 400


def test_ask_unknown_project_is_404(claude_client):
    assert claude_client.post("/api/projects/NOPE/ask", json={"question": "hi"}).status_code == 404


def test_ask_ignores_a_malformed_history(claude_client, fake_claude):
    for bad in ([{"role": "system", "text": "x"}], ["junk"], [{"role": "user", "text": 5}],
                [{"role": "assistant", "text": "starts with Claude"}],
                [{"role": "user", "text": "a"}, {"role": "user", "text": "b"}]):
        assert claude_client.post("/api/projects/DEMO-1/ask",
                                  json={"question": "q", "history": bad}).status_code == 400
    ok = [{"role": "user", "text": "a"}, {"role": "assistant", "text": "b"}]
    assert claude_client.post("/api/projects/DEMO-1/ask", json={"question": "q", "history": ok}).status_code == 200


def test_ask_shows_claude_errors_in_plain_english(brain):
    make_brain_project(brain, "DEMO-1", title="Demo")

    def no_login():
        raise claude_chat.ClaudeError("No Claude login found.")

    client = create_app(brain, claude=no_login).test_client()
    response = client.post("/api/projects/DEMO-1/ask", json={"question": "q"})
    assert response.status_code == 502
    assert response.json["error"] == "No Claude login found."


def test_text_limit_setting_reaches_both_ask_routes(brain, fake_claude):
    folder = make_brain_project(brain, "DEMO-1", title="Demo")
    (folder / "raw").mkdir()
    (folder / "raw" / "log.txt").write_text("x" * 500, encoding="utf-8")
    client = create_app(brain, claude=lambda: fake_claude, text_limit=" 300 ").test_client()
    assert client.post("/api/projects/DEMO-1/ask", json={"question": "q"}).json["skipped"] == [
        "raw/log.txt (over the 300-character limit: raise text_limit= in settings.ini)"]
    small = create_app(brain, claude=lambda: fake_claude, text_limit="10").test_client()
    assert small.post("/api/ask", json={"question": "q"}).json["skipped"] == [
        "DEMO-1/overview.md (over the 10-character limit: raise text_limit= in settings.ini)"]


def test_text_limit_blank_means_the_default(brain, fake_claude):
    folder = make_brain_project(brain, "DEMO-1", title="Demo")
    (folder / "raw").mkdir()
    (folder / "raw" / "log.txt").write_text("x" * 500, encoding="utf-8")
    client = create_app(brain, claude=lambda: fake_claude, text_limit="").test_client()
    assert client.post("/api/projects/DEMO-1/ask", json={"question": "q"}).json["skipped"] == []


@pytest.mark.parametrize("bad", ["abc", "200,000", "0", "-5", "1.5"])
def test_text_limit_that_is_not_a_whole_number_stops_the_app_with_a_clear_message(brain, bad):
    with pytest.raises(SystemExit, match="text_limit="):
        create_app(brain, text_limit=bad)


def test_model_defaults_to_sonnet(brain, fake_claude):
    make_brain_project(brain, "DEMO-1", title="Demo")
    client = create_app(brain, claude=lambda: fake_claude).test_client()
    client.post("/api/projects/DEMO-1/ask", json={"question": "q"})
    assert fake_claude.request["model"] == "claude-sonnet-5-5"


# ---------- Ask Claude: the global page asks about every open project ----------

def test_global_ask_reads_every_open_project_and_answers(brain, fake_claude):
    make_brain_project(brain, "DEMO-1", title="Report")
    make_brain_project(brain, "DEMO-2", title="Parser")
    client = create_app(brain, claude=lambda: fake_claude, model="claude-test").test_client()
    response = client.post("/api/ask", json={"question": "Which projects are blocked?", "history": []})
    assert response.status_code == 200
    assert response.json["reply"] == "Next: ask the vendor."
    assert response.json["skipped"] == []
    sent = "\n".join(b["text"] for b in fake_claude.request["messages"][0]["content"] if b["type"] == "text")
    assert "title: Report" in sent and "title: Parser" in sent
    assert fake_claude.request["system"] == claude_chat.ALL_SYSTEM
    assert "tools" not in fake_claude.request          # answers only: no proposals here


def test_global_ask_never_returns_a_proposal(brain):
    make_brain_project(brain, "DEMO-1", title="Report")
    fake = FakeClaude(text="Done.", proposal=PROPOSAL)
    response = create_app(brain, claude=lambda: fake).test_client().post("/api/ask", json={"question": "q"})
    assert "proposal" not in response.json


def test_global_ask_checks_question_and_history(claude_client):
    assert claude_client.post("/api/ask", json={"question": " "}).status_code == 400
    bad = [{"role": "assistant", "text": "starts with Claude"}]
    assert claude_client.post("/api/ask", json={"question": "q", "history": bad}).status_code == 400


def test_global_ask_shows_claude_errors_in_plain_english(brain):
    def no_login():
        raise claude_chat.ClaudeError("No Claude login found.")

    response = create_app(brain, claude=no_login).test_client().post("/api/ask", json={"question": "q"})
    assert response.status_code == 502 and response.json["error"] == "No Claude login found."


# ---------- Ask Claude: Approve applies a proposal ----------

PROPOSAL = {"fields": [{"field": "next", "value": "send the report"}, {"field": "title", "value": "Demo report"}],
            "history_line": "Vendor replied", "session_note": "## Today\nRead the vendor reply."}


def test_ask_lets_the_project_panel_propose_and_returns_the_proposal(brain):
    folder = make_brain_project(brain, "DEMO-1", title="Demo")
    fake = FakeClaude(text="My update:", proposal=PROPOSAL)
    client = create_app(brain, claude=lambda: fake).test_client()
    response = client.post("/api/projects/DEMO-1/ask", json={"question": "Update it"})
    assert fake.request["tools"][0]["name"] == "propose_changes"
    assert response.json["proposal"] == PROPOSAL
    assert response.json["stamp"] == brain_projects.card_stamp(folder)


def stamp_of(brain):
    return brain_projects.card_stamp(brain / "projects" / "DEMO-1")


def apply(client, brain, proposal=PROPOSAL, stamp=None):
    return client.post("/api/projects/DEMO-1/apply", json={"proposal": proposal, "stamp": stamp or stamp_of(brain)})


def test_apply_saves_fields_history_line_and_meeting_note(brain, claude_client):
    folder = brain / "projects" / "DEMO-1"
    response = apply(claude_client, brain)
    assert response.status_code == 200
    assert brain_projects.read_overview(folder)["title"] == "Demo report"
    handoff = brain_projects.read_handoff(page(folder, "handoff.md"))
    assert handoff["next"] == "send the report"                       # no repo: Next goes into handoff.md
    assert f"- {TODAY} — Claude (you approved): Vendor replied" in page(folder, "handoff.md")
    meeting = folder / "meetings" / response.json["session"]
    assert meeting.read_text(encoding="utf-8") == "## Today\nRead the vendor reply.\n"
    assert response.json["session"].endswith(".md") and response.json["session"][:4].isdigit()
    assert response.json["stamp"] == stamp_of(brain)


def test_apply_without_a_meeting_note_creates_no_file(brain, claude_client):
    response = apply(claude_client, brain, {**PROPOSAL, "session_note": ""})
    assert response.status_code == 200 and response.json["session"] is None
    assert not (brain / "projects" / "DEMO-1" / "meetings").exists()


def test_apply_never_overwrites_a_meeting_file_from_the_same_day(brain, claude_client):
    first = apply(claude_client, brain)
    second = apply(claude_client, brain, stamp=first.json["stamp"])
    assert first.json["session"] != second.json["session"]
    assert len(list((brain / "projects" / "DEMO-1" / "meetings").iterdir())) == 2


def test_apply_refuses_when_the_pages_changed_since_claude_read_them(brain, claude_client):
    folder = brain / "projects" / "DEMO-1"
    before = page(folder, "overview.md")
    response = apply(claude_client, brain, stamp="old-stamp")
    assert response.status_code == 409 and "ask" in response.json["error"].lower()
    assert page(folder, "overview.md") == before and not (folder / "handoff.md").exists()
    assert not (folder / "meetings").exists()


def test_apply_refuses_priority_and_changes_nothing(brain, claude_client):
    folder = brain / "projects" / "DEMO-1"
    before = page(folder, "overview.md")
    response = apply(claude_client, brain, {**PROPOSAL, "fields": [{"field": "priority", "value": "critical"}]})
    assert response.status_code == 400 and "priority" in response.json["error"]
    assert page(folder, "overview.md") == before


def test_apply_with_nothing_to_apply_is_400(brain, claude_client):
    response = apply(claude_client, brain, {"fields": [], "history_line": "", "session_note": ""})
    assert response.status_code == 400


def test_apply_unknown_project_is_404(claude_client):
    response = claude_client.post("/api/projects/NOPE/apply", json={"proposal": PROPOSAL, "stamp": "x"})
    assert response.status_code == 404


# ---------- Slack button: /api/slack ----------

class FakeLive:
    """Stands in for slack_live.Live: a real Inbox, a canned state. Starts no threads."""

    def __init__(self):
        self.inbox = slack_inbox.Inbox()
        self.state = "connected"

    def status(self):
        return {"state": self.state, "message": "", "mode": "instant", **self.inbox.summary(datetime.now())}


def slack_row(channel, ts, kind="mention"):
    return {"kind": kind, "channel": channel, "ts": ts, "tags": ["@you"], "thread": None, "who": "Mike",
            "where": "#ops", "convo": "Mike", "text": "hi", "link": f"slack://channel?team=T0&id={channel}&message={ts}"}


@pytest.fixture
def live():
    return FakeLive()


@pytest.fixture
def slack_client(brain, live):
    app = create_app(brain, slack=live)
    app.config.update(TESTING=True)
    return app.test_client()


def test_slack_status_comes_from_the_live_part(slack_client, live):
    live.inbox.add(slack_row("C0OPS", "1792541580.212069"))
    got = slack_client.get("/api/slack").json
    assert got["state"] == "connected" and got["count"] == 1 and got["mentions"][0]["who"] == "Mike"


def test_slack_off_when_the_app_has_no_slack_part(client):
    got = client.get("/api/slack").json
    assert got["state"] == "off" and "SLACK_USER_TOKEN" in got["message"]
    assert got["count"] == 0 and got["mentions"] == [] and got["dms"] == []


def test_opening_a_row_clears_it_at_once(slack_client, live):
    live.inbox.add(slack_row("C0OPS", "1792541580.212069"))
    live.inbox.add(slack_row("C0OPS", "1792541590.000100"))
    got = slack_client.post("/api/slack/opened", json={"channel": "C0OPS", "ts": "1792541580.212069"}).json
    assert got["count"] == 1 and got["mentions"][0]["ts"] == "1792541590.000100"


def test_opening_needs_a_channel_and_ts(slack_client):
    assert slack_client.post("/api/slack/opened", json={"channel": "C0OPS"}).status_code == 400
    assert slack_client.post("/api/slack/opened", json={"channel": 5, "ts": "1.2"}).status_code == 400


def test_opening_from_another_website_is_refused(slack_client, live):
    live.inbox.add(slack_row("C0OPS", "1792541580.212069"))
    evil = slack_client.post("/api/slack/opened", json={"channel": "C0OPS", "ts": "1792541580.212069"},
                             headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403 and live.inbox.summary(datetime.now())["count"] == 1


def test_real_run_starts_slack_with_the_settings_ini_lines(brain, monkeypatch):
    started = []
    monkeypatch.setattr(app_module, "load_settings",
                        lambda: {"brain_folder": str(brain), "slack_poll_seconds": "45"})
    monkeypatch.setattr(app_module.slack_live, "start",
                        lambda settings, inbox: started.append(settings) or FakeLive())
    create_app()
    assert len(started) == 1 and started[0]["poll_seconds"] == 45 and started[0]["mode"] == "instant"


def test_real_run_with_a_bad_setting_stops_before_slack_starts(brain, monkeypatch):
    started = []
    monkeypatch.setattr(app_module, "load_settings",
                        lambda: {"brain_folder": str(brain), "text_limit": "lots"})
    monkeypatch.setattr(app_module.slack_live, "start",
                        lambda settings, inbox: started.append(settings) or FakeLive())
    with pytest.raises(SystemExit):
        create_app()
    assert started == []        # no Slack threads left running behind the error message


# ---------- a folder in settings.ini that doesn't exist (e.g. a Windows path on a Mac) ----------

def test_api_projects_with_a_missing_brain_folder_says_what_to_fix(tmp_path):
    """The list is read from the second brain, so the folder to fix is brain_folder=."""
    client = create_app(tmp_path / "no-brain").test_client()
    response = client.get("/api/projects")
    assert response.status_code == 500
    assert "brain_folder=" in response.json["error"] and "restart the app" in response.json["error"]


def test_home_page_without_the_work_setting_says_to_restart_after_adding_it(client):
    assert b"then restart the app" in client.get("/").data


def test_home_page_greys_the_work_box_when_the_work_repos_folder_is_missing(tmp_path, brain):
    client = create_app(brain, work_repos_folder=str(tmp_path / "nope")).test_client()
    page_text = client.get("/").text
    assert 'id="np-work" disabled' in page_text
    assert "Fix work_repos_folder=" in page_text and str(tmp_path / "nope") in page_text


def test_new_work_project_with_a_missing_work_repos_folder_is_refused_and_changes_nothing(tmp_path, brain):
    client = create_app(brain, work_repos_folder=str(tmp_path / "nope")).test_client()
    index = page(brain, "index.md")
    response = client.post("/api/projects", json={"id": "ABC-1", "work": True})
    assert response.status_code == 400 and "work_repos_folder=" in response.json["error"]
    assert list((brain / "projects").iterdir()) == [] and page(brain, "index.md") == index


@pytest.mark.parametrize("settings", [{"brain_folder": "  "}, {}])
def test_real_run_with_brain_folder_empty_or_missing_stops_with_a_clear_message(monkeypatch, settings):
    monkeypatch.setattr(app_module, "load_settings", lambda: settings)
    with pytest.raises(SystemExit, match="brain_folder="):
        create_app()


def test_api_projects_with_one_unreadable_file_names_that_file_not_the_setting(brain, monkeypatch):
    """One page that can't be read is that project's own problem row, not an error for the whole list."""
    make_brain_project(brain, "DEMO-1", title="Demo")
    make_brain_project(brain, "DEMO-2", title="Fine")
    def locked(folder):
        if folder.name == "DEMO-1":
            raise PermissionError(13, "Permission denied", str(folder / "overview.md"))
        return real(folder)
    real = app_module.brain_projects.read_overview
    monkeypatch.setattr(app_module.brain_projects, "read_overview", locked)
    response = create_app(brain).test_client().get("/api/projects")
    rows = {row["id"]: row for row in response.json["projects"]}
    assert response.status_code == 200 and "error" not in response.json
    assert str(brain / "projects" / "DEMO-1" / "overview.md") in rows["DEMO-1"]["problem"]
    assert "brain_folder=" not in rows["DEMO-1"]["problem"]
    assert "problem" not in rows["DEMO-2"]
