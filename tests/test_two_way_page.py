"""Two-way, the page's side: Note / Blocker / Unblock sent from a project card.

The user's blocker lives in the overview field my_blocker. "Blocked" and the shown status are worked out
each time, never stored. Since M3b a message is one line under ## Last update of the project's handoff.md in the
second brain, and Claude reads it in its next session: nothing is left in the work folder.
Everything is made up: fake folders (tmp_path), fake names, a fake Claude.
"""
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

import brain_projects
import claude_chat
import notes
import second_brain
from app import create_app

NOW = datetime(2026, 11, 18, 9, 30)
TODAY = time.strftime("%Y-%m-%d")
HANDOFF = ("# DEMO-1: handoff\n\n## Now working on\nM2 — parse the file\n\n## Next up\nM3 — email the report\n\n"
           "## Last update\n- 2026-10-01 — first\n")
REQUIREMENTS = "# DEMO-1 — requirements\n\n## Milestones\n- [ ] M1 — go · Done when: 1 test\n"     # so it is no idea
PENDING = "PENDING (Dana, 2026-11-17): waiting for the lab key. M2 — parse the file"


# ---------- notes.dashboard: who blocks a project (worked out, never stored) ----------

def row(**fields):
    return {"id": "A", "status": "active", "priority": "normal", "updated": NOW.timestamp(), **fields}


def shown(**fields):
    return notes.dashboard([row(**fields)], NOW)[0]


def test_no_blocker_means_not_blocked_and_the_status_as_saved():
    p = shown()
    assert (p["blockers"], p["blocked"], p["shown_status"], p["linked"]) == ([], False, "active", False)


def test_my_blocker_blocks_the_project_with_the_label_you():
    p = shown(my_blocker="waiting for Dana")
    assert p["blockers"] == [{"by": "you", "text": "waiting for Dana"}]
    assert p["blocked"] is True and p["shown_status"] == "pending"
    assert p["status"] == "active"                       # the saved status is not touched


def test_a_pending_log_blocks_a_linked_project_with_the_label_log(tmp_path):
    p = shown(source="work_repos", folder=str(tmp_path), status="pending", blocked_by="waiting for the lab key")
    assert p["blockers"] == [{"by": "log", "text": "waiting for the lab key"}]
    assert p["blocked"] is True and p["shown_status"] == "pending" and p["linked"] is True


def test_both_blockers_show_both_labels_and_one_alone_still_blocks(tmp_path):
    linked = {"source": "work_repos", "folder": str(tmp_path)}
    both = shown(**linked, status="pending", blocked_by="lab key", my_blocker="waiting for Dana")
    assert [b["by"] for b in both["blockers"]] == ["you", "log"]
    only_you = shown(**linked, status="active", blocked_by="", my_blocker="waiting for Dana")
    assert only_you["shown_status"] == "pending" and [b["by"] for b in only_you["blockers"]] == ["you"]
    only_log = shown(**linked, status="pending", blocked_by="lab key", my_blocker="")
    assert only_log["shown_status"] == "pending" and [b["by"] for b in only_log["blockers"]] == ["log"]
    neither = shown(**linked, status="active", blocked_by="", my_blocker="")
    assert neither["shown_status"] == "active" and neither["blocked"] is False


def test_a_card_with_no_claude_folder_has_no_log_blocker():
    """Its status and blocked_by are typed by hand on the card: shown as saved, with no label."""
    p = shown(status="pending", blocked_by="typed by hand")
    assert p["blockers"] == [] and p["shown_status"] == "pending" and p["linked"] is False
    info_only = shown(folder="work_repos\\TEST-101")       # folder: alone is just information
    assert info_only["linked"] is False


def test_a_card_stays_linked_while_its_work_folder_is_away(tmp_path):
    p = shown(source="work_repos", folder=str(tmp_path / "gone"), status="pending", blocked_by="lab key")
    assert p["linked"] is True and [b["by"] for b in p["blockers"]] == ["log"]


# ---------- the app: POST /api/projects/<id>/message ----------

URL = "/api/projects/DEMO-1"
LINKED = "/api/projects/TEST-101"


def page_of(brain, project_id="DEMO-1", name="handoff.md"):
    return (brain / "projects" / project_id / name).read_text(encoding="utf-8")


def overview_of(brain, project_id="DEMO-1"):
    return brain_projects.read_overview(brain / "projects" / project_id)


def history_of(brain, project_id="DEMO-1"):
    return brain_projects.read_history(page_of(brain, project_id))


def both_pages(brain, project_id="DEMO-1"):
    """The bytes of overview.md and handoff.md (None = no such page): what "changes nothing" is held against."""
    folder = brain / "projects" / project_id
    return [(folder / name).read_bytes() if (folder / name).is_file() else None for name in ("overview.md", "handoff.md")]


def row_of(client, project_id):
    return next(p for p in client.get("/api/projects").json["projects"] if p["id"] == project_id)


def temp_files(folder):
    return [p.name for p in folder.iterdir() if p.name.endswith(".tmp")]


@pytest.fixture
def brain(tmp_path):
    """A made-up brain with DEMO-1: a project with no repo, a handoff and a requirements page."""
    brain = tmp_path / "brain"
    (brain / "projects").mkdir(parents=True)
    (brain / "index.md").write_text(second_brain.starter_index(), encoding="utf-8")
    folder = brain_projects.new_project(brain, "DEMO-1", "Demo", "A goal.")
    (folder / "handoff.md").write_text(HANDOFF, encoding="utf-8")
    (folder / "requirements.md").write_text(REQUIREMENTS, encoding="utf-8")
    return brain


@pytest.fixture
def work(tmp_path, brain):
    """work_repos with TEST-101: a project whose repo folder is there (a linked project)."""
    folder = tmp_path / "work_repos" / "TEST-101"
    folder.mkdir(parents=True)
    (folder / "job.py").write_text("print('hi')\n", encoding="utf-8")
    brain_projects.new_project(brain, "TEST-101", "Linked", "A goal.")
    return folder


@pytest.fixture
def client(tmp_path, brain):
    app = create_app(brain, work_repos_folder=str(tmp_path / "work_repos"))
    app.config.update(TESTING=True)
    return app.test_client()


def send(client, kind, text="", url=URL):
    return client.post(f"{url}/message", json={"kind": kind, "text": text})


def test_a_note_becomes_one_dated_line_and_keeps_the_rest_of_the_pages(brain, client):
    overview = both_pages(brain)[0]
    response = send(client, "note", "Dana wants  the csv\nby Friday")
    assert response.status_code == 200
    assert history_of(brain)[0] == {"date": TODAY, "text": "Dashboard note: Dana wants the csv by Friday"}
    assert history_of(brain)[1] == {"date": "2026-10-01", "text": "first"}
    assert "M2 — parse the file" in page_of(brain) and both_pages(brain)[0] == overview
    assert temp_files(brain / "projects" / "DEMO-1") == []


def test_a_note_needs_no_stamp_and_never_says_the_page_changed(brain, client):
    """Someone (Claude Code, an editor) saved handoff.md after the card was opened: the note still goes in, on top of theirs."""
    client.get(URL)                                               # the card is open
    handoff = brain / "projects" / "DEMO-1" / "handoff.md"
    handoff.write_text(HANDOFF.replace("M2 — parse the file", "M2 — parse the file\nadded by someone else"),
                       encoding="utf-8")
    response = send(client, "note", "mine")
    assert response.status_code == 200
    assert "added by someone else" in page_of(brain) and history_of(brain)[0]["text"] == "Dashboard note: mine"


def test_the_answer_says_what_the_pages_looked_like_before_and_after(brain, client):
    """The page keeps its own "did the page change?" check honest with these two stamps."""
    before = brain_projects.card_stamp(brain / "projects" / "DEMO-1")
    answer = send(client, "note", "hello").json
    assert answer["before"] == before and answer["stamp"] == brain_projects.card_stamp(brain / "projects" / "DEMO-1")
    assert answer["stamp"] != before


def test_a_blocker_sets_my_blocker_and_never_the_handoff_status(brain, client):
    response = send(client, "blocker", "waiting for Dana")
    assert response.status_code == 200
    assert overview_of(brain)["my_blocker"] == "waiting for Dana"
    assert history_of(brain)[0] == {"date": TODAY, "text": "Dashboard blocker: waiting for Dana"}
    assert "M2 — parse the file" in page_of(brain)              # Now working on is Claude's: untouched
    row = row_of(client, "DEMO-1")
    assert row["blocked"] is True and row["shown_status"] == "pending" and row["status"] == "active"
    assert row["blockers"] == [{"by": "you", "text": "waiting for Dana"}]
    assert client.get(URL).json["project"]["blockers"] == row["blockers"]        # the card shows it too


def test_unblock_clears_my_blocker_and_the_project_is_active_again(brain, client):
    send(client, "blocker", "waiting for Dana")
    response = send(client, "unblock")                             # no words needed
    assert response.status_code == 200
    assert overview_of(brain)["my_blocker"] == ""
    assert history_of(brain)[0]["text"] == "Dashboard unblock"
    row = row_of(client, "DEMO-1")
    assert row["blocked"] is False and row["shown_status"] == "active"


def test_unblock_with_words_keeps_them_in_the_history(brain, client):
    send(client, "blocker", "waiting for Dana")
    send(client, "unblock", "Dana sent the key")
    assert history_of(brain)[0]["text"] == "Dashboard unblock: Dana sent the key"


def test_a_second_blocker_replaces_the_reason(brain, client):
    send(client, "blocker", "waiting for Dana")
    send(client, "blocker", "now waiting for the lab")
    assert overview_of(brain)["my_blocker"] == "now waiting for the lab"


def test_unblock_without_a_blocker_is_refused_and_changes_nothing(brain, client):
    before = both_pages(brain)
    response = send(client, "unblock")
    assert response.status_code == 400 and "already off" in response.json["error"]
    assert both_pages(brain) == before


@pytest.mark.parametrize("kind", ["note", "blocker"])
def test_a_note_or_blocker_with_no_words_is_refused_and_changes_nothing(brain, client, kind):
    before = both_pages(brain)
    response = send(client, kind, "  \n ")
    assert response.status_code == 400 and "Type a few words" in response.json["error"]
    assert both_pages(brain) == before


@pytest.mark.parametrize("body", [{"kind": "shout", "text": "x"}, {"kind": "note"}, {"text": "x"},
                                  {"kind": "note", "text": 5}, ["note"], "note"])
def test_an_odd_message_body_gives_a_plain_json_error_and_changes_nothing(brain, client, body):
    before = both_pages(brain)
    response = client.post(f"{URL}/message", json=body)
    assert response.status_code == 400 and response.is_json and response.json["error"]
    assert both_pages(brain) == before


def test_a_message_body_that_is_not_json_gives_a_plain_json_error(client):
    response = client.post(f"{URL}/message", data="not json", content_type="text/plain")
    assert response.status_code == 400 and response.is_json and response.json["error"]


def test_a_message_for_an_unknown_project_is_404(client):
    assert send(client, "note", "x", url="/api/projects/NOPE").status_code == 404


def test_a_message_from_another_website_is_refused(brain, client):
    before = both_pages(brain)
    response = client.post(f"{URL}/message", json={"kind": "note", "text": "x"}, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403 and both_pages(brain) == before


def test_a_note_on_a_handoff_without_its_last_update_heading_still_goes_in(brain, client):
    handoff = brain / "projects" / "DEMO-1" / "handoff.md"
    handoff.write_text("# DEMO-1: handoff\n\n## Now working on\nthe parser\n\n## Next up\nthe email\n",
                       encoding="utf-8")
    assert send(client, "note", "first").status_code == 200
    assert history_of(brain)[0]["text"] == "Dashboard note: first" and "the parser" in page_of(brain)


def test_a_broken_character_is_refused_and_keeps_the_pages(brain, client):
    before = both_pages(brain)
    response = send(client, "note", "half an emoji \ud83d")
    assert response.status_code == 400 and "broken character" in response.json["error"]
    assert both_pages(brain) == before
    assert temp_files(brain / "projects" / "DEMO-1") == []


@pytest.mark.parametrize("locked_page", ["handoff.md", "both pages"])
def test_a_locked_page_gives_the_plain_message_and_changes_nothing(brain, client, monkeypatch, locked_page):
    """A blocker writes overview.md (my_blocker), then handoff.md (its line). When the second write fails, the first
    is put back: no blocker without its line."""
    before = both_pages(brain)
    real = notes.os.replace

    def locked(src, dst):
        if locked_page == "both pages" or Path(dst).name == "handoff.md":
            raise PermissionError(13, "in use")
        real(src, dst)
    monkeypatch.setattr(notes.os, "replace", locked)
    response = send(client, "blocker", "waiting for Dana")
    assert response.status_code == 400 and "open in another program" in response.json["error"]
    assert both_pages(brain) == before


def test_a_handoff_that_is_not_utf8_gives_the_plain_message(brain, client):
    (brain / "projects" / "DEMO-1" / "handoff.md").write_bytes("# Café\n".encode("cp1252"))
    response = send(client, "note", "hello")
    assert response.status_code == 400 and "UTF-8" in response.json["error"]


def test_a_secret_in_a_message_is_refused_and_changes_nothing(brain, client):
    before = both_pages(brain)
    response = send(client, "note", "the password: Summer2026!")
    assert response.status_code == 400 and "secret" in response.json["error"].lower()
    assert both_pages(brain) == before


# ---------- who blocks a project: you (my_blocker) and the log (PENDING in Now working on) ----------

def test_both_blockers_show_and_the_project_is_active_only_when_both_are_gone(brain, client):
    folder = brain / "projects" / "DEMO-1"
    brain_projects.set_section(folder, "## Now working on", PENDING)
    send(client, "blocker", "waiting for Dana")
    row = row_of(client, "DEMO-1")
    assert row["blockers"] == [{"by": "you", "text": "waiting for Dana"},
                               {"by": "log", "text": "waiting for the lab key."}]
    send(client, "unblock")
    row = row_of(client, "DEMO-1")
    assert [b["by"] for b in row["blockers"]] == ["log"] and row["shown_status"] == "pending"
    brain_projects.set_section(folder, "## Now working on", "M2 — parse the file, once more")
    row = row_of(client, "DEMO-1")
    assert row["blockers"] == [] and row["shown_status"] == "active"


def test_a_message_on_a_project_with_a_repo_goes_to_the_brain_only(brain, work, client):
    """No message file for Claude is left in the repo any more: it reads the handoff in its next session."""
    assert send(client, "blocker", "waiting for Dana", url=LINKED).status_code == 200
    assert overview_of(brain, "TEST-101")["my_blocker"] == "waiting for Dana"
    assert sorted(path.name for path in work.iterdir()) == ["job.py"]
    assert row_of(client, "TEST-101")["blockers"] == [{"by": "you", "text": "waiting for Dana"}]


# ---------- Save on the card: only the fields the page sends ----------

def save_fields(client, url, fields):
    stamp = client.get(url).json["stamp"]
    return client.post(f"{url}/fields", json={"fields": fields, "stamp": stamp})


def test_save_writes_only_the_fields_it_was_sent(brain, client):
    send(client, "blocker", "waiting for Dana")
    assert save_fields(client, URL, {"jira": "TEST-7"}).status_code == 200
    overview = overview_of(brain)
    assert (overview["jira"], overview["title"]) == ("TEST-7", "Demo")
    assert overview["my_blocker"] == "waiting for Dana"              # Save never touches the user's blocker


def test_save_still_checks_what_it_was_sent(brain, client):
    before = both_pages(brain)
    for bad in [{"title": "  "}, {"priority": "urgent"}]:
        assert save_fields(client, URL, bad).status_code == 400, bad
    assert both_pages(brain) == before
    assert save_fields(client, URL, {"my_blocker": "sneaked in", "repo": "C:\\x", "status": "done"}).status_code == 200
    overview = overview_of(brain)
    assert overview["my_blocker"] == "" and overview["repo"] == ""


def test_save_on_a_project_with_a_repo_can_never_overwrite_the_handoff(brain, work, client):
    response = save_fields(client, LINKED, {"title": "New name", "working_on": "x", "next": "y", "status": "idea",
                                            "blocked_by": "z"})
    assert response.status_code == 200
    assert overview_of(brain, "TEST-101")["title"] == "New name"
    assert not (brain / "projects" / "TEST-101" / "handoff.md").exists()      # Working on and Next are Claude's


def test_the_card_says_whether_it_is_linked(brain, work, client):
    assert client.get(LINKED).json["project"]["linked"] is True
    assert client.get(URL).json["project"]["linked"] is False


# ---------- Ask Claude on a project with a repo: never offers Working on and Next ----------

class FakeClaude:
    """Stands in for anthropic.Anthropic(). Remembers the request and gives a canned answer."""

    def __init__(self, proposal=None):
        self.request = None
        self.messages = self
        content = [SimpleNamespace(type="text", text="My update:")]
        if proposal is not None:
            content.append(SimpleNamespace(type="tool_use", id="t1", name="propose_changes", input=proposal))
        self.reply = SimpleNamespace(content=content, stop_reason="tool_use" if proposal else "end_turn")

    def create(self, **request):
        self.request = request
        return self.reply


CONTEXT = [{"type": "text", "text": "the project"}]
EVERY_FIELD = ["title", "tags", "working_on", "next"]


def offered(fake):
    return fake.request["tools"][0]["input_schema"]["properties"]["fields"]["items"]["properties"]["field"]["enum"]


def proposal_with(field, value="x"):
    return {"fields": [{"field": field, "value": value}], "history_line": "", "session_note": ""}


def test_on_a_project_with_a_repo_claude_is_not_offered_working_on_and_next():
    fake = FakeClaude()
    claude_chat.ask(fake, "m", CONTEXT, [], "q", can_propose=True, linked=True)
    assert offered(fake) == ["title", "tags"]
    assert "has a repo" in fake.request["system"]             # Claude is told why it can't change them


def test_on_a_project_with_no_repo_claude_is_offered_every_field():
    fake = FakeClaude()
    claude_chat.ask(fake, "m", CONTEXT, [], "q", can_propose=True)
    assert offered(fake) == EVERY_FIELD
    assert "has a repo" not in fake.request["system"]
    claude_chat.ask(FakeClaude(), "m", CONTEXT, [], "q", can_propose=True, linked=True)
    assert offered(fake) == EVERY_FIELD and claude_chat.PROPOSE_FIELDS == EVERY_FIELD     # the linked list is its own copy


@pytest.mark.parametrize("field", claude_chat.HANDOFF_FIELDS)
def test_a_handoff_field_proposed_on_a_project_with_a_repo_is_dropped_and_claude_says_why(field):
    answer, proposal = claude_chat.ask(FakeClaude(proposal_with(field)), "m", CONTEXT, [], "q",
                                       can_propose=True, linked=True)
    assert proposal is None and field in answer
    with pytest.raises(ValueError, match=field):
        claude_chat.clean_proposal(proposal_with(field), linked=True)
    assert claude_chat.clean_proposal(proposal_with(field)) is not None         # fine on a project with no repo


def test_the_app_tells_claude_when_the_project_has_a_repo(tmp_path, brain, work):
    fake = FakeClaude()
    client = create_app(brain, work_repos_folder=str(tmp_path / "work_repos"), claude=lambda: fake).test_client()
    client.post(f"{LINKED}/ask", json={"question": "Update it"})
    assert offered(fake) == ["title", "tags"]
    client.post(f"{URL}/ask", json={"question": "Update it"})
    assert offered(fake) == EVERY_FIELD


def test_approve_on_a_project_with_a_repo_refuses_working_on_and_changes_nothing(tmp_path, brain, work):
    client = create_app(brain, work_repos_folder=str(tmp_path / "work_repos"), claude=FakeClaude).test_client()
    folder = brain / "projects" / "TEST-101"
    before = (folder / "overview.md").read_bytes()
    body = {"proposal": proposal_with("working_on"), "stamp": brain_projects.card_stamp(folder)}
    response = client.post(f"{LINKED}/apply", json=body)
    assert response.status_code == 400 and "working_on" in response.json["error"]
    assert (folder / "overview.md").read_bytes() == before and not (folder / "handoff.md").exists()
    ok = client.post(f"{LINKED}/apply", json={**body, "proposal": proposal_with("title", "New name")})
    assert ok.status_code == 200 and overview_of(brain, "TEST-101")["title"] == "New name"


def test_the_global_ask_page_shows_the_status_the_dashboard_shows(tmp_path, brain, client):
    send(client, "blocker", "waiting for Dana")
    blocks, _ = claude_chat.all_projects_context(brain, str(tmp_path / "work_repos"), NOW)
    heading = next(b["text"] for b in blocks if "DEMO-1/overview.md" in b["text"]).splitlines()[0]
    assert "status: pending" in heading and "blocked by you: waiting for Dana" in heading
    assert "my_blocker" in claude_chat.ALL_SYSTEM and "my_blocker" in claude_chat.SYSTEM
