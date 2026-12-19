"""M3a: the dashboard reads the second brain and git, not the cards.

Every value the list and the card show is held against the brain page it comes from, or against git run here.
A made-up brain and a real git repo in tmp; no network.
"""
import os
import subprocess

import pytest

import app as app_module
from app import create_app

TODAY = "2026-12-18"


def git(repo, *args):
    """What the real git prints in repo (the test's own run, to hold the dashboard against)."""
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def make_repo(repo, unsaved=0):
    """A real git repo with one commit, and this many files not committed."""
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "job.py").write_text("print('hi')\n", encoding="utf-8")
    git(repo, "add", "job.py")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "first")
    for n in range(unsaved):
        (repo / f"new{n}.py").write_text("x = 1\n", encoding="utf-8")
    return repo


def page(folder, name, text):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")
    return folder / name


def overview(brain, name, title="", priority="normal", tags="", jira="", my_blocker="", repo="", goal="A goal."):
    lines = (f"---\ntitle: {title}\npriority: {priority}\ntags: {tags}\njira: {jira}\nmy_blocker: {my_blocker}\n"
             f"repo: {repo}\n---\n\n## Goal\n{goal}\n")
    return page(brain / "projects" / name, "overview.md", lines).parent


HANDOFF = """# late-orders: handoff

## Now working on
M2: the email part

## Next up
- [ ] ask the DBA for the view

## Last update
- 2026-12-18 — M1 ticked, 6 tests pass
- 2026-12-17 — plan approved
"""

REQUIREMENTS = """# late-orders — requirements

**Status:** CONFIRMED BY CREATOR (2026-12-10)

## Milestones
Plan approved by Dana (2026-12-11)
- [x] M1 — read the orders file · Done when: 6 tests pass
- [ ] M2 — email the report · Done when: 3 tests pass
- [ ] M3 — run it every hour · Done when: user check
"""


@pytest.fixture
def places(tmp_path):
    """(brain, work_repos, the old cards folder): the cards folder is still a parameter until M3b."""
    brain, work_repos, cards = tmp_path / "brain", tmp_path / "work_repos", tmp_path / "projects"
    for folder in (brain / "projects", work_repos, cards):
        folder.mkdir(parents=True)
    return brain, work_repos, cards


@pytest.fixture
def client(places):
    brain, work_repos, cards = places
    app = create_app(cards, work_repos_folder=str(work_repos), brain_folder=brain)
    app.config.update(TESTING=True)
    return app.test_client()


def late_orders(brain, work_repos, unsaved=1, behind=True):
    """The project late-orders: its three pages, and its real repo in work_repos."""
    folder = overview(brain, "late-orders", title="Late orders report", priority="high", tags="reports, sql",
                      jira="DEMO-12", my_blocker="the DBA has not opened the view", goal="Email the late orders.")
    page(folder, "handoff.md", HANDOFF)
    page(folder, "requirements.md", REQUIREMENTS)
    repo = make_repo(work_repos / "late-orders", unsaved=unsaved)
    committed = int(git(repo, "log", "-1", "--format=%ct"))
    stamp = committed - 3600 if behind else committed + 3600
    os.utime(folder / "handoff.md", (stamp, stamp))
    return folder, repo


def rows(client):
    return {row["id"]: row for row in client.get("/api/projects").json["projects"]}


# ---------- 1. the proof: each value equals the brain page or git ----------

def test_each_value_on_the_dashboard_equals_the_brain_page_or_git(places, client):
    brain, work_repos, _ = places
    _, repo = late_orders(brain, work_repos, unsaved=2, behind=True)
    commit = git(repo, "log", "-1", "--format=%h").strip()
    branch = git(repo, "branch", "--show-current").strip()
    unsaved = len(git(repo, "status", "--porcelain").splitlines())
    card = client.get("/api/projects/late-orders").json

    for shown in (rows(client)["late-orders"], card["project"]):
        # overview.md
        assert shown["title"] == "Late orders report"
        assert shown["priority"] == "high"
        assert shown["tags"] == "reports, sql"
        assert shown["goal"] == "Email the late orders."
        assert shown["blockers"] == [{"by": "you", "text": "the DBA has not opened the view"}]
        # requirements.md and handoff.md
        assert shown["status"] == "active"
        assert shown["working_on"] == "M2 of 3 · email the report"
        assert shown["next"] == "M3 · run it every hour"
        # git, run by this test
        assert (shown["git"]["commit"], shown["git"]["branch"], shown["git"]["unsaved"]) == (commit, branch, unsaved)
        assert unsaved == 2
        # handoff.md is older than the newest commit
        assert shown["notes_behind"] is True
    assert card["history"] == [{"date": "2026-12-18", "text": "M1 ticked, 6 tests pass"},
                               {"date": "2026-12-17", "text": "plan approved"}]
    assert card["git"] == card["project"]["git"] and card["notes_behind"] is True


# ---------- the list ----------

def test_the_list_comes_from_the_brain_even_when_an_old_card_says_otherwise(places, client):
    brain, work_repos, cards = places
    late_orders(brain, work_repos)
    for name, title in (("late-orders", "Old card title"), ("only-a-card", "Card with no brain folder")):
        page(cards / name, "note.md", f"---\ntitle: {title}\nstatus: active\npriority: critical\n---\nold\n")

    shown = rows(client)

    assert list(shown) == ["late-orders"]
    assert shown["late-orders"]["title"] == "Late orders report"
    assert shown["late-orders"]["priority"] == "high"


def test_a_row_has_the_git_line(places, client):
    brain, work_repos, _ = places
    _, repo = late_orders(brain, work_repos, unsaved=2)
    commit = git(repo, "log", "-1", "--format=%h").strip()

    assert rows(client)["late-orders"]["git_text"] == f"{commit} · main · 2 unsaved"


def test_a_row_with_notes_behind_has_the_flag(places, client):
    brain, work_repos, _ = places
    late_orders(brain, work_repos, behind=True)
    folder = overview(brain, "up-to-date")
    page(folder, "requirements.md", REQUIREMENTS)
    page(folder, "handoff.md", HANDOFF)
    repo = make_repo(work_repos / "up-to-date")
    later = int(git(repo, "log", "-1", "--format=%ct")) + 3600
    os.utime(folder / "handoff.md", (later, later))

    shown = rows(client)

    assert shown["late-orders"]["notes_behind"] is True
    assert shown["up-to-date"]["notes_behind"] is False


def test_a_project_whose_repo_is_away_still_shows_with_no_git_line(places, client, tmp_path):
    brain, _, _ = places
    folder = overview(brain, "far-away", title="Far away", repo=str(tmp_path / "drive-that-is-off" / "far-away"))
    page(folder, "requirements.md", REQUIREMENTS)

    row = rows(client)["far-away"]

    assert row["title"] == "Far away"
    assert row["git"] is None and row["git_text"] == "" and row["linked"] is False
    assert row["status"] == "active"


def test_an_idea_shows_as_an_idea(places, client):
    brain, _, _ = places
    overview(brain, "someday", title="Someday maybe")

    assert rows(client)["someday"]["status"] == "idea"


def test_a_page_that_cannot_be_read_is_its_own_problem_row(places, client):
    brain, work_repos, _ = places
    late_orders(brain, work_repos)
    broken = overview(brain, "broken")
    (broken / "handoff.md").write_bytes("## Now working on\ncaf\xe9\n".encode("latin-1"))

    shown = rows(client)

    assert "UTF-8" in shown["broken"]["problem"] and "broken" in shown["broken"]["problem"]
    assert "problem" not in shown["late-orders"]


# ---------- the card ----------

def test_the_card_history_is_the_last_update_lines(places, client):
    brain, work_repos, _ = places
    late_orders(brain, work_repos)

    card = client.get("/api/projects/late-orders").json

    assert card["history"] == [{"date": "2026-12-18", "text": "M1 ticked, 6 tests pass"},
                               {"date": "2026-12-17", "text": "plan approved"}]


def test_the_card_lists_the_files_in_meetings_drafts_and_raw(places, client):
    brain, work_repos, _ = places
    folder, _ = late_orders(brain, work_repos)
    page(folder / "meetings", "2026-12-18.md", "we met")
    page(folder / "drafts", "email.md", "Hi Dana")
    page(folder / "raw", "orders.csv", "id,late\n1,yes\n")
    page(folder / "sessions", "old.md", "the old folder is not shown")

    card = client.get("/api/projects/late-orders").json
    names = {dir: [f["name"] for f in found] for dir, found in card["files"].items()}

    assert names == {"meetings": ["2026-12-18.md"], "drafts": ["email.md"], "raw": ["orders.csv"]}
    opened = client.get("/api/projects/late-orders/files/drafts/email.md")
    assert opened.status_code == 200 and opened.json["text"] == "Hi Dana"
    assert client.get("/api/projects/late-orders/files/sessions/old.md").status_code == 404


def test_the_card_names_the_project_pages_and_opens_one_read_only(places, client):
    brain, work_repos, _ = places
    folder, _ = late_orders(brain, work_repos)
    page(folder, "plan.md", "# the plan")
    page(folder / "meetings", "2026-12-18.md", "not a page: a file")

    card = client.get("/api/projects/late-orders").json
    opened = client.get("/api/projects/late-orders/pages/plan.md")

    assert card["pages"] == ["handoff.md", "overview.md", "plan.md", "requirements.md"]
    assert opened.status_code == 200
    assert opened.json == {"name": "plan.md", "text": "# the plan", "read_only": True}
    assert client.post("/api/projects/late-orders/pages/plan.md", json={"text": "x"}).status_code == 405
    assert client.get("/api/projects/late-orders/pages/nothere.md").status_code == 404
    assert client.get("/api/projects/late-orders/pages/..%2Foverview.md").status_code == 404
    assert (folder / "plan.md").read_text(encoding="utf-8") == "# the plan"


def test_completed_lists_the_folders_in_completed_projects(places, client):
    brain, _, _ = places
    done = page(brain / "completed_projects" / "old-job", "overview.md",
                "---\ntitle: The old job\njira: DEMO-7\n---\n\n## Goal\nDone.\n").parent
    page(done, "handoff.md", "## Now working on\n## Next up\n## Last update\n- 2026-12-01 — moved to prod\n")
    (brain / "completed_projects" / "no-overview").mkdir()

    completed = client.get("/api/projects").json["completed"]

    assert [(c["id"], c["title"], c["jira"], c["finished"], c["ended"]) for c in completed] == [
        ("old-job", "The old job", "DEMO-7", "2026-12-01", "moved to prod")]


# ---------- the setting ----------

def test_no_brain_folder_stops_the_app_with_a_plain_message(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "load_settings", lambda: {"projects_folder": str(tmp_path)})

    with pytest.raises(SystemExit) as stopped:
        create_app()

    assert "brain_folder=" in str(stopped.value) and "settings.ini" in str(stopped.value)
