"""M3b: every dashboard button writes the second brain. The cards and the copy step are gone from the app.

A made-up brain, a made-up work_repos and a real git in tmp; Claude is a fake; no network.
"""
import io
import subprocess
from datetime import date
from pathlib import Path

import pytest

import app as app_module
import brain_projects
import second_brain
from app import create_app

ROOT = Path(__file__).resolve().parent.parent
TODAY = f"{date.today():%Y-%m-%d}"
CLOSED_TICKET = """# late-orders — requirements

**Status:** CONFIRMED BY CREATOR (2026-12-10)

## Milestones
- [x] M1 — read the orders file · Done when: 6 tests pass

## Closed
Done on 2026-12-18.
"""
OPEN_TICKET = CLOSED_TICKET.split("## Closed")[0]
SECRET = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"     # a GitHub token shape, made up


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def make_repo(repo):
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "job.py").write_text("print('hi')\n", encoding="utf-8")
    git(repo, "add", "job.py")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "first")
    return repo


def read(path):
    return Path(path).read_text(encoding="utf-8")


@pytest.fixture
def places(tmp_path):
    """(brain, work_repos, home): the brain has its index with the projects and completed_projects headings."""
    brain, work_repos, home = tmp_path / "brain", tmp_path / "work_repos", tmp_path / "home"
    for folder in (brain / "projects", work_repos, home):
        folder.mkdir(parents=True)
    (brain / "index.md").write_text(second_brain.starter_index(), encoding="utf-8")
    return brain, work_repos, home


class FakeClaude:
    """Answers once with a propose_changes call."""
    def __init__(self, proposal):
        self.proposal = proposal
        self.messages = self

    def create(self, **kwargs):
        block = type("Block", (), {"type": "tool_use", "name": "propose_changes", "input": self.proposal})
        text = type("Block", (), {"type": "text", "text": "Here is my suggestion."})
        return type("Response", (), {"stop_reason": "tool_use", "content": [text, block]})


@pytest.fixture
def make_client(places):
    brain, work_repos, home = places

    def make(claude=None):
        app = create_app(brain, work_repos_folder=str(work_repos), home=home,
                         claude=(lambda: claude) if claude else (lambda: None))
        app.config.update(TESTING=True)
        return app.test_client()
    return make


@pytest.fixture
def client(make_client):
    return make_client()


def project(places, name="late-orders", repo=False, ticket=None, **fields):
    """projects/NAME with its overview (and its repo in work_repos, and requirements.md, when asked)."""
    brain, work_repos, _ = places
    folder = brain_projects.new_project(brain, name, fields.pop("title", ""), fields.pop("goal", "A goal."))
    if fields:
        brain_projects.set_overview(folder, fields)
    if ticket is not None:
        (folder / "requirements.md").write_text(ticket, encoding="utf-8")
    if repo:
        make_repo(work_repos / name)
    return folder


def stamp(client, name="late-orders"):
    return client.get(f"/api/projects/{name}").json["stamp"]


# ---------- + New project ----------

def test_new_project_makes_the_brain_folder_with_its_overview(places, client):
    brain = places[0]
    answer = client.post("/api/projects", json={"id": "late orders", "title": "Late orders report", "work": False})
    assert answer.status_code == 200 and answer.json["id"] == "late_orders"
    overview = brain_projects.read_overview(brain / "projects" / "late_orders")
    assert overview["title"] == "Late orders report"
    assert "(projects/late_orders/overview.md)" in read(brain / "index.md")
    assert not (places[1] / "late_orders").exists()


def test_a_work_project_also_makes_the_repo_folder_and_the_pasted_ticket_page(places, client):
    brain, work_repos, _ = places
    answer = client.post("/api/projects", json={"id": "demo-12", "title": "Late orders", "work": True,
                                                "created_by": "Dana", "description": "Email the late orders."})
    assert answer.status_code == 200 and answer.json["id"] == "DEMO-12"
    folder = brain / "projects" / "DEMO-12"
    assert brain_projects.read_overview(folder)["jira"] == "DEMO-12"
    ticket = read(folder / "requirements.md")
    assert brain_projects.TICKET_HEADING in ticket and "Created by: Dana" in ticket
    assert "Email the late orders." in ticket
    claude_md = read(work_repos / "DEMO-12" / "CLAUDE.md")
    assert "second brain, projects/DEMO-12/" in claude_md
    assert not (work_repos / "DEMO-12" / "requirements.md").exists()


def test_start_as_project_fills_the_goal_and_removes_the_idea(places, client):
    brain = places[0]
    client.post("/api/ideas", json={"text": "Weekly report\nMail the totals every Monday."})
    row = client.get("/api/ideas").json["ideas"][0]
    answer = client.post("/api/projects", json={"id": "weekly", "title": "Weekly report", "work": False,
                                                "idea": {"row": row["row"], "name": row["name"]}})
    assert answer.status_code == 200
    assert brain_projects.read_overview(brain / "projects" / "weekly")["goal"] == "Mail the totals every Monday."
    assert client.get("/api/ideas").json["ideas"] == []


# ---------- Save changes ----------

def test_save_changes_writes_only_the_changed_fields_to_the_overview(places, client):
    folder = project(places, title="Late orders", tags="sql")
    before = read(folder / "overview.md")
    answer = client.post("/api/projects/late-orders/fields",
                         json={"fields": {"priority": "high", "jira": "DEMO-7"}, "stamp": stamp(client)})
    assert answer.status_code == 200
    after = read(folder / "overview.md")
    assert "priority: high\n" in after and "jira: DEMO-7\n" in after
    assert after.replace("priority: high", "priority: normal").replace("jira: DEMO-7", "jira:") == before
    assert answer.json["stamp"] == stamp(client)


def test_a_page_changed_since_the_card_opened_asks_before_saving(places, client):
    folder = project(places)
    old = stamp(client)
    brain_projects.add_update(folder, "Claude wrote this", date(2026, 12, 18))
    answer = client.post("/api/projects/late-orders/fields", json={"fields": {"title": "Mine"}, "stamp": old})
    assert answer.status_code == 409
    assert brain_projects.read_overview(folder)["title"] == "late-orders"
    forced = client.post("/api/projects/late-orders/fields",
                         json={"fields": {"title": "Mine"}, "stamp": old, "force": True})
    assert forced.status_code == 200
    assert brain_projects.read_overview(folder)["title"] == "Mine"
    assert "Claude wrote this" in read(folder / "handoff.md")


def test_a_project_with_no_repo_saves_working_on_and_next_into_its_handoff(places, client):
    folder = project(places)
    answer = client.post("/api/projects/late-orders/fields",
                         json={"fields": {"working_on": "the email part", "next": "ask the DBA"}, "stamp": stamp(client)})
    assert answer.status_code == 200
    handoff = brain_projects.read_handoff(read(folder / "handoff.md"))
    assert (handoff["now"], handoff["next"]) == ("the email part", "ask the DBA")
    linked = project(places, "with-repo", repo=True)
    client.post("/api/projects/with-repo/fields",
                json={"fields": {"working_on": "not mine"}, "stamp": stamp(client, "with-repo")})
    assert not (linked / "handoff.md").exists()


# ---------- Note, Blocker, Unblock ----------

def test_a_note_is_one_dated_line_in_the_handoff(places, client):
    folder = project(places)
    brain_projects.add_update(folder, "older line", date(2026, 12, 1))
    answer = client.post("/api/projects/late-orders/message", json={"kind": "note", "text": "Dana said:\n  north only"})
    assert answer.status_code == 200
    last = brain_projects.sections_of(read(folder / "handoff.md"))["last"]
    assert last[0] == f"- {TODAY} — Dashboard note: Dana said: north only"
    assert last[1] == "- 2026-12-01 — older line"


def test_a_blocker_sets_your_blocker_and_adds_its_line(places, client):
    folder = project(places)
    answer = client.post("/api/projects/late-orders/message", json={"kind": "blocker", "text": "waiting for the DBA"})
    assert answer.status_code == 200
    assert brain_projects.read_overview(folder)["my_blocker"] == "waiting for the DBA"
    assert f"- {TODAY} — Dashboard blocker: waiting for the DBA" in read(folder / "handoff.md")
    row = client.get("/api/projects").json["projects"][0]
    assert row["blocked"] and row["shown_status"] == "pending"


def test_unblock_clears_your_blocker_and_adds_its_line(places, client):
    folder = project(places, my_blocker="waiting for the DBA")
    answer = client.post("/api/projects/late-orders/message", json={"kind": "unblock", "text": "view is open"})
    assert answer.status_code == 200
    assert brain_projects.read_overview(folder)["my_blocker"] == ""
    assert f"- {TODAY} — Dashboard unblock: view is open" in read(folder / "handoff.md")


def test_unblock_with_no_blocker_is_refused_in_plain_words(places, client):
    folder = project(places)
    answer = client.post("/api/projects/late-orders/message", json={"kind": "unblock", "text": ""})
    assert answer.status_code == 400
    assert "already off" in answer.json["error"] and "F5" in answer.json["error"]
    assert not (folder / "handoff.md").exists()


def test_a_message_makes_the_handoff_when_the_project_has_none(places, client):
    folder = project(places)
    client.post("/api/projects/late-orders/message", json={"kind": "note", "text": "first word"})
    handoff = read(folder / "handoff.md")
    assert handoff.startswith("# late-orders: handoff\n")
    assert "## Now working on" in handoff and "## Next up" in handoff
    assert f"- {TODAY} — Dashboard note: first word" in handoff


def test_no_message_file_is_left_for_claude(places, client):
    project(places, repo=True)
    work_repos = places[1]
    for kind, text in (("note", "a note"), ("blocker", "a reason"), ("unblock", "")):
        assert client.post("/api/projects/late-orders/message", json={"kind": kind, "text": text}).status_code == 200
    assert not (work_repos / "late-orders" / ".claude").exists()
    assert "messages" not in client.get("/api/projects/late-orders").json


# ---------- the files: meetings, drafts, raw ----------

def test_files_are_made_saved_renamed_and_archived_in_meetings_drafts_and_raw(places, client):
    folder = project(places)
    base = "/api/projects/late-orders/files"
    for dir in ("meetings", "drafts", "raw"):
        assert client.post(f"{base}/{dir}", json={"name": "a.md"}).status_code == 200
        opened = client.get(f"{base}/{dir}/a.md").json
        saved = client.post(f"{base}/{dir}/a.md", json={"text": f"in {dir}\n", "stamp": opened["stamp"]})
        assert saved.status_code == 200 and read(folder / dir / "a.md") == f"in {dir}\n"
        assert client.post(f"{base}/{dir}/a.md/rename", json={"name": "b.md"}).json["name"] == "b.md"
        assert client.post(f"{base}/{dir}/b.md/delete", json={}).status_code == 200
        assert not (folder / dir / "b.md").exists()
        assert read(folder / "archive" / dir / "b.md") == f"in {dir}\n"
    assert client.post(f"{base}/sessions", json={"name": "a.md"}).status_code == 404


def test_an_upload_lands_in_raw(places, client):
    folder = project(places)
    answer = client.post("/api/projects/late-orders/upload", content_type="multipart/form-data",
                         data={"files": (io.BytesIO(b"PNG bytes"), "shot.png")})
    assert answer.json["names"] == ["shot.png"]
    assert (folder / "raw" / "shot.png").read_bytes() == b"PNG bytes"


def test_an_unsafe_file_name_is_refused(places, client):
    folder = project(places)
    base = "/api/projects/late-orders/files"
    assert client.post(f"{base}/meetings", json={"name": "../../overview.md"}).json["name"] == "overview.md"
    assert read(folder / "overview.md").startswith("---")          # the page itself is not touched
    assert client.post(f"{base}/meetings", json={"name": "???"}).status_code == 400
    assert client.get(f"{base}/meetings/..%2Foverview.md").status_code == 404


# ---------- Ask Claude's proposal ----------

def test_claudes_proposal_goes_to_the_overview_the_handoff_and_meetings(places, make_client):
    folder = project(places)
    proposal = {"fields": [{"field": "title", "value": "Late orders report"}, {"field": "next", "value": "ask Dana"}],
                "history_line": "found the view name", "session_note": "# Talk\nThe view is v_late."}
    client = make_client(FakeClaude(proposal))
    asked = client.post("/api/projects/late-orders/ask", json={"question": "update it", "history": []}).json
    assert asked["proposal"]["fields"][0] == {"field": "title", "value": "Late orders report"}
    answer = client.post("/api/projects/late-orders/apply", json={"proposal": asked["proposal"], "stamp": asked["stamp"]})
    assert answer.status_code == 200 and answer.json["session"] == f"{TODAY}.md"
    assert brain_projects.read_overview(folder)["title"] == "Late orders report"
    handoff = read(folder / "handoff.md")
    assert f"- {TODAY} — Claude (you approved): found the view name" in handoff
    assert brain_projects.read_handoff(handoff)["next"] == "ask Dana"
    assert read(folder / "meetings" / f"{TODAY}.md") == "# Talk\nThe view is v_late.\n"
    again = client.post("/api/projects/late-orders/apply", json={"proposal": asked["proposal"], "stamp": asked["stamp"]})
    assert again.status_code == 409                       # the pages changed since Claude read them


# ---------- ✓ Complete and Restore ----------

def complete(client, places, name="late-orders"):
    prod = places[2] / "Documents" / "PROD_SCRIPTS"
    return client.post(f"/api/projects/{name}/complete", json={"prod_folder": str(prod)}), prod


def test_complete_moves_the_repo_to_prod_scripts_and_the_brain_folder_to_completed_projects(places, client):
    brain, work_repos, _ = places
    project(places, repo=True, ticket=CLOSED_TICKET)
    answer, prod = complete(client, places)
    assert answer.status_code == 200, answer.json
    assert (prod / "late-orders" / "job.py").is_file() and not (work_repos / "late-orders").exists()
    done = brain / "completed_projects" / "late-orders"
    assert (done / "overview.md").is_file() and not (brain / "projects" / "late-orders").exists()
    assert Path(brain_projects.read_overview(done)["repo"]) == prod / "late-orders"
    assert [row["id"] for row in client.get("/api/projects").json["completed"]] == ["late-orders"]


def test_complete_of_a_project_with_no_repo_moves_only_the_brain_folder(places, client):
    brain = places[0]
    project(places)
    answer = client.post("/api/projects/late-orders/complete", json={})
    assert answer.status_code == 200, answer.json
    assert (brain / "completed_projects" / "late-orders" / "overview.md").is_file()
    assert brain_projects.read_overview(brain / "completed_projects" / "late-orders")["repo"] == ""
    assert not (places[2] / "Documents").exists()


def test_a_move_that_fails_halfway_puts_both_back(places, client, monkeypatch):
    brain, work_repos, _ = places
    folder = project(places, repo=True, ticket=CLOSED_TICKET)
    overview_before = read(folder / "overview.md")

    def broken(*args, **kwargs):
        raise PermissionError(13, "in use", str(folder))
    monkeypatch.setattr(second_brain, "move_project_folder", broken)
    answer, prod = complete(client, places)
    assert answer.status_code == 400 and "Nothing moved" in answer.json["error"]
    assert (work_repos / "late-orders" / "job.py").is_file() and not (prod / "late-orders").exists()
    assert read(folder / "overview.md") == overview_before
    assert not (folder / "handoff.md").exists()
    assert not (brain / "completed_projects" / "late-orders").exists()


def test_restore_brings_the_repo_and_the_brain_folder_back(places, client):
    brain, work_repos, _ = places
    project(places, repo=True, ticket=CLOSED_TICKET)
    _, prod = complete(client, places)
    answer = client.post("/api/completed/late-orders/restore")
    assert answer.status_code == 200, answer.json
    assert answer.json["id"] == "late-orders" and answer.json["still_closed"] is True
    assert (work_repos / "late-orders" / "job.py").is_file() and not (prod / "late-orders").exists()
    folder = brain / "projects" / "late-orders"
    assert brain_projects.read_overview(folder)["repo"] == ""
    assert not (brain / "completed_projects" / "late-orders").exists()
    assert client.get("/api/projects").json["projects"][0]["linked"] is True


def test_the_index_line_follows_the_folder_on_complete_and_restore(places, client):
    brain = places[0]
    project(places, title="Late orders")

    def section_of(link):
        heading = ""
        for line in read(brain / "index.md").splitlines():
            if line.startswith("## "):
                heading = line[3:]
            if f"]({link})" in line:
                return heading
        return None
    assert section_of("projects/late-orders/overview.md") == "projects"
    client.post("/api/projects/late-orders/complete", json={})
    assert section_of("projects/late-orders/overview.md") is None
    assert section_of("completed_projects/late-orders/overview.md") == "completed_projects"
    client.post("/api/completed/late-orders/restore")
    assert section_of("projects/late-orders/overview.md") == "projects"
    assert section_of("completed_projects/late-orders/overview.md") is None


def test_an_open_ticket_is_in_progress_and_a_closed_one_can_complete(places, client):
    brain = places[0]
    folder = project(places, repo=True, ticket=OPEN_TICKET)
    assert client.get("/api/projects").json["projects"][0]["ready"] == ""
    refused, _ = complete(client, places)
    assert refused.status_code == 400 and "still in progress" in refused.json["error"]
    assert (brain / "projects" / "late-orders").is_dir()
    (folder / "requirements.md").write_text(CLOSED_TICKET, encoding="utf-8")
    assert client.get("/api/projects").json["projects"][0]["ready"] == "closed"
    assert complete(client, places)[0].status_code == 200


# ---------- the cards and the copy step are gone ----------

def test_the_copy_step_and_the_cards_are_gone_from_the_code():
    app_text, chat_text = read(ROOT / "app.py"), read(ROOT / "claude_chat.py")
    for text in (app_text, chat_text):
        assert "import project_note" not in text and "import dashboard_inbox" not in text
    assert "note.md" not in app_text and "projects_folder" not in app_text
    assert "NOTE_FILE" not in app_text


def test_the_settings_example_has_no_projects_folder_line():
    lines = read(ROOT / "settings.ini.example").splitlines()
    assert not [line for line in lines if line.lstrip("# ").startswith("projects_folder")]
    assert any(line.startswith("brain_folder=") for line in lines)


# ---------- a secret never reaches the brain from the dashboard ----------

def test_a_secret_shaped_text_from_the_dashboard_is_refused_and_nothing_is_written(places, client):
    brain = places[0]
    index_before = read(brain / "index.md")
    titled = client.post("/api/projects", json={"id": "leaky", "title": f"key {SECRET}", "work": False})
    goal = client.post("/api/projects", json={"id": "leaky-2", "title": "x", "work": True, "created_by": "Dana",
                                              "description": f"use token {SECRET}"})
    for answer in (titled, goal):
        assert answer.status_code == 400 and "secret" in answer.json["error"].lower()
    assert not (brain / "projects" / "leaky").exists() and not (brain / "projects" / "LEAKY-2").exists()
    assert not (places[1] / "LEAKY-2").exists() and read(brain / "index.md") == index_before
    folder = project(places)
    overview_before = read(folder / "overview.md")
    saved = client.post("/api/projects/late-orders/fields",
                        json={"fields": {"title": f"see {SECRET}"}, "stamp": stamp(client)})
    assert saved.status_code == 400 and "secret" in saved.json["error"].lower()
    for kind in ("note", "blocker"):
        sent = client.post("/api/projects/late-orders/message", json={"kind": kind, "text": f"password: Summer2026!"})
        assert sent.status_code == 400 and "secret" in sent.json["error"].lower()
    assert read(folder / "overview.md") == overview_before
    assert not (folder / "handoff.md").exists()


def test_a_personal_project_with_a_ticket_id_gets_its_jira_key(places, client):
    client.post("/api/projects", json={"id": "NET5G-42", "work": False})
    assert brain_projects.read_overview(places[0] / "projects" / "NET5G-42")["jira"] == "NET5G-42"


# ---------- M3b review, must fix 1: a page that can't be read halfway puts the repo back ----------

def test_complete_with_a_handoff_that_cannot_be_read_puts_the_repo_back(places, client):
    brain, work_repos, _ = places
    folder = project(places, repo=True, ticket=CLOSED_TICKET)
    (folder / "handoff.md").write_bytes("# late-orders: handoff\n\n## Last update\n- Café\n".encode("cp1252"))
    overview_before = read(folder / "overview.md")
    answer, prod = complete(client, places)
    assert answer.status_code == 400 and "Nothing moved" in answer.json["error"]
    assert "UTF-8" in answer.json["error"]
    assert (work_repos / "late-orders" / "job.py").is_file() and not (prod / "late-orders").exists()
    assert read(folder / "overview.md") == overview_before
    assert not (brain / "completed_projects" / "late-orders").exists()


def test_restore_with_a_handoff_that_cannot_be_read_puts_the_repo_back(places, client):
    brain, work_repos, _ = places
    project(places, repo=True, ticket=CLOSED_TICKET)
    _, prod = complete(client, places)
    done = brain / "completed_projects" / "late-orders"
    (done / "handoff.md").write_bytes("# late-orders: handoff\n\n## Last update\n- Café\n".encode("cp1252"))
    overview_before = read(done / "overview.md")
    answer = client.post("/api/completed/late-orders/restore")
    assert answer.status_code == 400 and "Nothing moved" in answer.json["error"]
    assert (prod / "late-orders" / "job.py").is_file() and not (work_repos / "late-orders").exists()
    assert read(done / "overview.md") == overview_before
    assert not (brain / "projects" / "late-orders").exists()
