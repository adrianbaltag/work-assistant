"""G2: the Completed tab. Each dashboard row says if it can be completed; Complete moves the project's brain folder
to completed_projects/ (and its repo from work_repos to PROD_SCRIPTS); the Completed list and Restore.
Since M3b everything lives in the second brain. A made-up brain, made-up work_repos and home. Made-up IDs only."""
import errno
import logging
import os
import pathlib
import shutil
import sys
from pathlib import Path

import pytest

import app as app_module
import brain_projects
import notes
import prod_folder
import second_brain
from app import create_app

CLOSED = "**Status:** CONFIRMED BY CREATOR (2026-11-01)\n\n## Closed\n\nDone, creator said yes.\n"
OPEN = "**Status:** CONFIRMED BY CREATOR (2026-11-01)\n\n## Milestones\n\n- [ ] M1: build it\n"


@pytest.fixture
def folders(tmp_path):
    """(brain, work_repos): the brain has its index; home (a fake user folder) is their parent."""
    home = tmp_path / "home"
    brain, work = home / "_2nd_brain", home / "work_repos"
    (brain / "projects").mkdir(parents=True)
    work.mkdir()
    (brain / "index.md").write_text(second_brain.starter_index(), encoding="utf-8")
    return brain, work


@pytest.fixture
def client(folders):
    brain, work = folders
    app = create_app(brain, work_repos_folder=str(work), home=brain.parent)
    app.config.update(TESTING=True)
    return app.test_client()


def card(projects, name, title="", linked_to=None, history=""):
    """An old card (projects/<name>/note.md): only test_bring_in.py still uses it, for the old _archive."""
    folder = projects / name
    folder.mkdir()
    link = f"source: work_repos\nfolder: {linked_to}\n" if linked_to else ""
    (folder / "note.md").write_text(f"---\ntitle: {title or name}\nstatus: active\npriority: normal\n"
                                    f"jira: {name}\n{link}---\n\n## History\n{history}", encoding="utf-8")
    return folder


def project(folders, name, requirements=None, repo=False, repo_line="", title=""):
    """projects/NAME in the brain. requirements = the text of its requirements.md; repo = work_repos/NAME is there
    (a folder with one file); repo_line = the overview's repo: line."""
    brain, work = folders
    folder = brain_projects.new_project(brain, name, title, "A goal.")
    if requirements is not None:
        (folder / "requirements.md").write_text(requirements, encoding="utf-8")
    if repo:
        (work / name).mkdir()
        (work / name / "job.py").write_text("print('hi')\n", encoding="utf-8")
    if repo_line:
        brain_projects.set_overview(folder, {"repo": str(repo_line)})
    return folder


def rows(client):
    return {r["id"]: r for r in client.get("/api/projects").json["projects"]}


def prod(folders):
    return folders[0].parent / "Documents" / "PROD_SCRIPTS"


def complete(client, folders, name):
    """✓ Complete with the one-time box answered: PROD_SCRIPTS in the (fake) Documents folder."""
    return client.post(f"/api/projects/{name}/complete", json={"prod_folder": str(prod(folders))})


def done_folder(folders, name):
    return folders[0] / "completed_projects" / name


def overview_of(folder):
    return brain_projects.read_overview(folder)


# ---------- which rows can be completed ----------

def test_each_row_says_if_it_can_be_completed_and_why(folders, client):
    project(folders, "PLAIN")
    project(folders, "ABC-1", CLOSED, repo=True)
    project(folders, "ABC-2", OPEN, repo=True)
    project(folders, "ABC-3", repo=True)                         # a repo, and no requirements.md yet

    got = {name: r["ready"] for name, r in rows(client).items()}

    assert got == {"PLAIN": "no_ticket", "ABC-1": "closed", "ABC-2": "", "ABC-3": "no_requirements"}


OLD_TICKET = "# ABC-5\n\n- Status: only open alarms\n\n## Milestones\n\n- [ ] M1: build it\n"     # before ticket-flow
WAITING_CLOSED = "**Status:** WAITING FOR CREATOR (2026-11-01)\n\n## Closed\n\nDropped.\n"


def test_closed_heading_counts_in_any_ticket_and_an_old_ticket_is_yours_to_decide(folders, client):
    project(folders, "ABC-5", OLD_TICKET, repo=True)
    project(folders, "ABC-6", OLD_TICKET + "\n## Closed\n\nDone.\n", repo=True)
    project(folders, "ABC-7", WAITING_CLOSED, repo=True)
    project(folders, "ABC-8", OPEN + "\n<!-- ## Closed -->\n", repo=True)       # a comment is not a close

    got = {name: r["ready"] for name, r in rows(client).items()}

    assert got == {"ABC-5": "old_ticket", "ABC-6": "closed", "ABC-7": "closed", "ABC-8": ""}
    assert complete(client, folders, "ABC-5").status_code == 200


def test_a_requirements_file_that_cannot_be_read_gives_one_problem_row_and_the_rest_still_show(folders, client,
                                                                                               monkeypatch, caplog):
    project(folders, "PLAIN")
    project(folders, "ABC-2", OPEN, repo=True)
    real = brain_projects.requirements_text
    def locked(folder):
        if folder.name == "ABC-2":
            raise PermissionError(13, "Permission denied", str(folder / "requirements.md"))
        return real(folder)
    monkeypatch.setattr(brain_projects, "requirements_text", locked)

    with caplog.at_level(logging.WARNING):
        response = client.get("/api/projects")

    assert response.status_code == 200
    got = {r["id"]: r for r in response.json["projects"]}
    assert "problem" not in got["PLAIN"] and got["PLAIN"]["ready"] == "no_ticket"
    assert "ABC-2" in got["ABC-2"]["problem"] and "requirements.md" in got["ABC-2"]["problem"]
    assert any("ABC-2" in r.getMessage() for r in caplog.records)                    # logged
    refused = client.post("/api/projects/ABC-2/complete")
    assert refused.status_code == 400 and "requirements.md" in refused.json["error"]
    assert (folders[1] / "ABC-2").is_dir() and "ABC-2" in rows(client)               # nothing moved


# ---------- Complete ----------

def test_complete_a_plain_project_moves_it_to_completed(folders, client):
    brain, _ = folders
    project(folders, "PLAIN", title="Side job")

    assert client.post("/api/projects/PLAIN/complete").status_code == 200

    data = client.get("/api/projects").json
    assert data["projects"] == []
    [done] = data["completed"]
    assert (done["id"], done["title"], done["ended"]) == ("PLAIN", "Side job", "Completed")
    assert done["finished"]                                                  # a date, YYYY-MM-DD
    assert "body" not in done
    assert (brain / "completed_projects" / "PLAIN" / "overview.md").is_file()      # the folder keeps its name
    assert not (brain / "projects" / "PLAIN").exists()


def test_complete_a_closed_ticket_says_ticket_closed(folders, client):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)

    assert complete(client, folders, "ABC-1").status_code == 200

    [done] = client.get("/api/projects").json["completed"]
    assert done["ended"] == "Completed: ticket closed"
    assert not (work / "ABC-1").exists() and (prod(folders) / "ABC-1").is_dir()     # G3: the folder moves too


def test_a_completed_project_does_not_come_back_in_the_open_list(folders, client):
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")

    assert rows(client) == {}
    assert [p["id"] for p in client.get("/api/projects").json["completed"]] == ["ABC-1"]


@pytest.mark.parametrize("name, requirements, repo_line, words", [
    ("ABC-2", OPEN, "", app_module.NOT_CLOSED),
    ("ABC-4", None, "away", app_module.FOLDER_AWAY)])
def test_an_open_or_unreachable_ticket_cannot_be_completed(folders, client, name, requirements, repo_line, words):
    brain, work = folders
    project(folders, name, requirements, repo=not repo_line, repo_line=work / name if repo_line else "")

    response = client.post(f"/api/projects/{name}/complete")

    assert response.status_code == 400
    assert response.json["error"] == words.format(name)
    assert name in rows(client) and not (brain / "completed_projects" / name).exists()


def test_complete_of_a_project_with_a_repo_and_no_requirements_file_works(folders, client):
    project(folders, "ABC-3", repo=True)
    assert complete(client, folders, "ABC-3").status_code == 200
    assert client.get("/api/projects").json["completed"][0]["ended"] == "Completed"


def test_complete_unknown_project_is_404_and_old_archive_routes_are_gone(folders, client):
    project(folders, "PLAIN")
    assert client.post("/api/projects/nope/complete").status_code == 404
    assert client.post("/api/projects/PLAIN/archive").status_code in (404, 405)
    assert client.get("/api/archive").status_code == 404
    assert client.post("/api/archive/files/restore", json={}).status_code in (404, 405)


def test_complete_locked_gives_a_clear_error_and_changes_nothing(folders, client, monkeypatch):
    folder = project(folders, "PLAIN")
    before = (folder / "overview.md").read_bytes()
    def locked(*args, **kwargs):
        raise PermissionError("in use")
    monkeypatch.setattr(notes.os, "rename", locked)
    response = client.post("/api/projects/PLAIN/complete")
    assert response.status_code == 400 and "open in another program" in response.json["error"]
    assert "PLAIN" in rows(client) and (folder / "overview.md").read_bytes() == before
    assert not (folder / "handoff.md").exists()


def test_complete_from_another_website_is_refused(folders, client):
    folder = project(folders, "PLAIN")
    assert client.post("/api/projects/PLAIN/complete", headers={"Origin": "https://evil.example"}).status_code == 403
    assert (folder / "overview.md").is_file()


def test_complete_on_a_full_disk_says_so_and_logs_it(folders, client, monkeypatch, caplog):
    project(folders, "PLAIN")
    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(notes.os, "rename", full)
    with caplog.at_level(logging.ERROR):
        response = client.post("/api/projects/PLAIN/complete")
    assert response.status_code == 400
    assert "No space left on device" in response.json["error"]
    assert "open in another program" not in response.json["error"]      # that would be a wrong guess
    assert any("PLAIN" in r.getMessage() for r in caplog.records)


# ---------- the Completed list ----------

def finished_project(folders, name, last_update=None):
    """A project that is already in completed_projects/, with this line under ## Last update (or none)."""
    folder = project(folders, name)
    if last_update:
        brain_projects.add_update(folder, last_update[1], last_update[0])
    return second_brain.move_project_folder(folders[0], name, done=True)


def test_finished_is_the_day_it_was_completed_not_the_newest_file(folders, client):
    from datetime import date
    done = finished_project(folders, "ABC-7", (date(2026, 10, 1), "Completed"))
    (done / "raw").mkdir()
    (done / "raw" / "late.txt").write_text("x", encoding="utf-8")                  # a newer file does not count
    other = finished_project(folders, "ABC-8")                                      # no line: the overview's own date
    os.utime(other / "overview.md", (1_700_000_000, 1_700_000_000))                 # 2023-11-14 (UTC)

    got = {p["id"]: p["finished"] for p in client.get("/api/projects").json["completed"]}

    assert got["ABC-7"] == "2026-10-01"
    assert got["ABC-8"] in ("2023-11-14", "2023-11-15")                             # the laptop's time zone


def test_one_unreadable_finished_project_never_blanks_the_dashboard(folders, client, monkeypatch):
    project(folders, "OPEN-1")
    finished_project(folders, "ABC-7")
    finished_project(folders, "ABC-8")
    real = pathlib.Path.read_text
    def locked(self, *args, **kwargs):
        if self.parent.name == "ABC-7":
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)
    monkeypatch.setattr(pathlib.Path, "read_text", locked)

    response = client.get("/api/projects")

    assert response.status_code == 200
    assert [r["id"] for r in response.json["projects"]] == ["OPEN-1"]
    assert [p["id"] for p in response.json["completed"]] == ["ABC-8"]


def test_how_it_ended_is_the_words_of_the_newest_last_update_line(folders, client):
    from datetime import date
    finished_project(folders, "ABC-7", (date(2026, 10, 1), "Moved to prod"))
    finished_project(folders, "ABC-8", (date(2026, 10, 2), "Completed: ticket closed"))

    got = {p["id"]: p["ended"] for p in client.get("/api/projects").json["completed"]}

    assert got == {"ABC-7": "Moved to prod", "ABC-8": "Completed: ticket closed"}


def test_completed_list_is_newest_first(folders, client):
    project(folders, "FIRST")
    project(folders, "SECOND")
    client.post("/api/projects/FIRST/complete")
    client.post("/api/projects/SECOND/complete")
    handoff = done_folder(folders, "FIRST") / "handoff.md"                          # FIRST was completed long ago
    handoff.write_text(handoff.read_text(encoding="utf-8").replace(
        brain_projects.read_history(handoff.read_text(encoding="utf-8"))[0]["date"], "2026-01-01"), encoding="utf-8")

    assert [p["id"] for p in client.get("/api/projects").json["completed"]] == ["SECOND", "FIRST"]


# ---------- Restore ----------

def test_restore_brings_a_completed_project_back_as_active(folders, client):
    project(folders, "PLAIN")
    client.post("/api/projects/PLAIN/complete")

    restored = client.post("/api/completed/PLAIN/restore")

    assert restored.json == {"id": "PLAIN"}
    data = client.get("/api/projects").json
    assert [r["id"] for r in data["projects"]] == ["PLAIN"] and data["completed"] == []
    history = [h["text"] for h in client.get("/api/projects/PLAIN").json["history"]]
    assert history[:2] == ["Restored from Completed", "Completed"]


def test_restore_unknown_is_404_and_locked_is_a_clear_error(folders, client, monkeypatch):
    project(folders, "PLAIN")
    assert client.post("/api/completed/PLAIN/restore").status_code == 404     # open, not completed
    assert client.post("/api/completed/nope/restore").status_code == 404
    client.post("/api/projects/PLAIN/complete")
    def locked(*args, **kwargs):
        raise PermissionError("in use")
    monkeypatch.setattr(notes.os, "rename", locked)
    response = client.post("/api/completed/PLAIN/restore")
    assert response.status_code == 400 and "open in another program" in response.json["error"]
    assert (done_folder(folders, "PLAIN") / "overview.md").is_file()


def test_restore_never_overwrites_an_open_project_of_the_same_name(folders, client):
    brain, _ = folders
    project(folders, "PLAIN")
    client.post("/api/projects/PLAIN/complete")
    project(folders, "PLAIN", title="a new one")                                    # someone made a new PLAIN

    response = client.post("/api/completed/PLAIN/restore")

    assert response.status_code == 400
    assert response.json["error"] == app_module.RESTORE_CLASH.format("PLAIN", brain / "projects")
    assert (done_folder(folders, "PLAIN") / "overview.md").is_file()
    assert overview_of(brain / "projects" / "PLAIN")["title"] == "a new one"


# ---------- G3: the ticket folder moves to PROD_SCRIPTS and back ----------

def test_where_the_folder_goes_is_found_by_its_tag_or_suggested(folders, client):
    assert client.get("/api/prod-folder").json == {"folder": None, "suggest": str(prod(folders))}
    target = folders[0].parent / "Desktop" / "Done stuff"
    prod_folder.make(target)
    assert client.get("/api/prod-folder").json == {"folder": str(target), "suggest": str(prod(folders))}


def test_complete_moves_the_ticket_folder_and_the_project_remembers_where(folders, client):
    project(folders, "ABC-1", CLOSED, repo=True)

    response = complete(client, folders, "ABC-1")

    assert response.status_code == 200
    moved = prod(folders) / "ABC-1"
    assert (moved / "job.py").is_file() and (prod(folders) / prod_folder.TAG).is_file()
    assert overview_of(done_folder(folders, "ABC-1"))["repo"] == str(moved.resolve())   # where Restore finds it


def test_complete_with_no_box_answer_uses_the_tagged_folder(folders, client):
    project(folders, "ABC-1", CLOSED, repo=True)
    prod_folder.make(prod(folders))

    assert client.post("/api/projects/ABC-1/complete").status_code == 200
    assert (prod(folders) / "ABC-1").is_dir()


def test_complete_with_no_box_answer_and_no_tag_asks_and_moves_nothing(folders, client):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)

    response = client.post("/api/projects/ABC-1/complete")

    assert response.status_code == 400 and response.json["need_folder"] is True
    assert response.json["suggest"] == str(prod(folders))
    assert (work / "ABC-1").is_dir() and "ABC-1" in rows(client)


def test_a_bad_box_answer_is_refused_and_moves_nothing(folders, client, tmp_path):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    for typed in (str(tmp_path / "outside"), str(work / "PROD"), "PROD_SCRIPTS"):
        response = client.post("/api/projects/ABC-1/complete", json={"prod_folder": typed})
        assert response.status_code == 400 and response.json["error"]
    assert (work / "ABC-1").is_dir() and "ABC-1" in rows(client)
    assert not (tmp_path / "outside").exists()


def test_a_taken_name_in_prod_scripts_gets_the_date_and_the_project_remembers_it(folders, client):
    (prod(folders) / "ABC-1").mkdir(parents=True)                           # an older ABC-1 already there
    project(folders, "ABC-1", CLOSED, repo=True)

    assert complete(client, folders, "ABC-1").status_code == 200

    [moved] = [f for f in prod(folders).iterdir() if f.name.startswith("ABC-1 (")]
    assert overview_of(done_folder(folders, "ABC-1"))["repo"] == str(moved.resolve())
    assert (prod(folders) / "ABC-1").is_dir()                               # the older one is untouched


def test_a_locked_ticket_folder_moves_nothing_and_says_close_the_program(folders, client, monkeypatch):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    def locked(*args):
        raise PermissionError(13, "Access is denied", str(work / "ABC-1"))
    monkeypatch.setattr(prod_folder, "move_out", locked)

    response = complete(client, folders, "ABC-1")

    assert response.status_code == 400
    assert response.json["error"] == app_module.FOLDER_LOCKED.format("ABC-1")
    assert (work / "ABC-1").is_dir() and "ABC-1" in rows(client)


def test_prod_scripts_on_another_drive_says_so(folders, client, monkeypatch):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    def far(*args):
        raise OSError(errno.EXDEV, "Invalid cross-device link")
    monkeypatch.setattr(prod_folder, "move_out", far)

    response = complete(client, folders, "ABC-1")

    assert response.status_code == 400
    assert response.json["error"] == app_module.OTHER_DRIVE.format("ABC-1", work)


def test_a_brain_folder_that_cannot_move_puts_the_ticket_folder_back(folders, client, monkeypatch):
    _, work = folders
    folder = project(folders, "ABC-1", CLOSED, repo=True)
    before = (folder / "overview.md").read_bytes()
    def locked(*args, **kwargs):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(second_brain, "move_project_folder", locked)

    response = complete(client, folders, "ABC-1")

    assert response.status_code == 400
    assert (work / "ABC-1" / "job.py").is_file() and not (prod(folders) / "ABC-1").exists()
    assert "ABC-1" in rows(client) and (folder / "overview.md").read_bytes() == before     # no repo: line left behind


def test_a_plain_project_moves_only_its_brain_folder_and_needs_no_box(folders, client):
    project(folders, "PLAIN")
    assert client.post("/api/projects/PLAIN/complete").status_code == 200
    assert not prod(folders).exists()
    assert overview_of(done_folder(folders, "PLAIN"))["repo"] == ""


# ----- Restore -----

def test_restore_moves_the_folder_back_and_says_the_ticket_is_still_closed(folders, client):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")

    restored = client.post("/api/completed/ABC-1/restore")

    assert restored.json == {"id": "ABC-1", "still_closed": True}
    assert (work / "ABC-1" / "job.py").is_file() and not (prod(folders) / "ABC-1").exists()
    assert overview_of(folders[0] / "projects" / "ABC-1")["repo"] == ""             # empty = work_repos/ABC-1 again
    assert rows(client)["ABC-1"]["ready"] == "closed"


def test_restore_of_a_suffixed_folder_puts_it_back_under_its_own_name(folders, client):
    _, work = folders
    (prod(folders) / "ABC-1").mkdir(parents=True)
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")

    client.post("/api/completed/ABC-1/restore")

    assert (work / "ABC-1" / "job.py").is_file()
    assert [f.name for f in prod(folders).iterdir() if not f.name.startswith(".")] == ["ABC-1"]


def test_restore_never_overwrites_a_folder_already_in_work_repos(folders, client):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    (work / "ABC-1").mkdir()                                                # someone made a new ABC-1

    response = client.post("/api/completed/ABC-1/restore")

    assert response.status_code == 400
    assert response.json["error"] == app_module.RESTORE_CLASH.format("ABC-1", work)
    assert (prod(folders) / "ABC-1" / "job.py").is_file() and done_folder(folders, "ABC-1").is_dir()


def test_restore_with_the_folder_gone_brings_the_project_back_and_says_so(folders, client):
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    shutil.rmtree(prod(folders) / "ABC-1")

    restored = client.post("/api/completed/ABC-1/restore")

    assert restored.status_code == 200
    assert restored.json["warning"] == app_module.FOLDER_MISSING.format(str((prod(folders) / "ABC-1").resolve()))
    assert "ABC-1" in rows(client) and overview_of(folders[0] / "projects" / "ABC-1")["repo"] == ""


@pytest.mark.skipif(sys.platform == "win32", reason="Windows gives every ~name a folder under C:\\Users: no unknown user")
def test_restore_with_a_repo_line_of_an_unknown_user_brings_the_project_back_and_says_so(folders, client):
    """M6b review: `repo: ~nobody-here/x` names no folder on this laptop (no such user). Restore answered with a
    500; it is the same case as a repo folder that is gone."""
    project(folders, "ABC-1", CLOSED)
    complete(client, folders, "ABC-1")
    brain_projects.set_overview(done_folder(folders, "ABC-1"), {"repo": "~nobody-here/x"})

    restored = client.post("/api/completed/ABC-1/restore")

    assert restored.status_code == 200
    assert restored.json["warning"] == app_module.FOLDER_MISSING.format("~nobody-here/x")
    assert "ABC-1" in rows(client) and overview_of(folders[0] / "projects" / "ABC-1")["repo"] == ""


def test_restore_with_a_locked_folder_moves_nothing(folders, client, monkeypatch):
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    def locked(*args):
        raise PermissionError(13, "Access is denied")
    monkeypatch.setattr(notes.os, "rename", locked)

    response = client.post("/api/completed/ABC-1/restore")

    assert response.status_code == 400
    assert response.json["error"] == app_module.FOLDER_LOCKED.format("ABC-1")
    assert (prod(folders) / "ABC-1").is_dir() and done_folder(folders, "ABC-1").is_dir()


def test_restore_puts_the_folder_back_in_prod_scripts_when_the_brain_folder_cannot_move(folders, client, monkeypatch):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    def locked(*args, **kwargs):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(second_brain, "move_project_folder", locked)

    response = client.post("/api/completed/ABC-1/restore")

    assert response.status_code == 400
    assert (prod(folders) / "ABC-1").is_dir() and not (work / "ABC-1").exists()
    assert done_folder(folders, "ABC-1").is_dir()


def test_restore_with_no_work_repos_setting_moves_nothing_and_says_what_to_fix(folders, client):
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    no_work = create_app(folders[0], work_repos_folder="", home=folders[0].parent).test_client()

    restored = no_work.post("/api/completed/ABC-1/restore")

    assert restored.status_code == 400
    assert restored.json["error"] == app_module.NO_WORK_REPOS.format((prod(folders) / "ABC-1").resolve())
    assert (prod(folders) / "ABC-1").is_dir() and done_folder(folders, "ABC-1").is_dir()


def test_complete_refuses_a_project_whose_folder_is_not_in_work_repos(folders, client):
    _, work = folders
    elsewhere = folders[0].parent / "Documents" / "ABC-1"
    elsewhere.mkdir(parents=True)
    (elsewhere / "job.py").write_text("x", encoding="utf-8")
    project(folders, "ABC-1", CLOSED, repo_line=elsewhere)

    response = complete(client, folders, "ABC-1")

    assert response.status_code == 400
    assert response.json["error"] == app_module.NOT_IN_WORK_REPOS.format("ABC-1", elsewhere, work)
    assert elsewhere.is_dir() and "ABC-1" in rows(client)


def test_restore_says_still_closed_for_a_closed_ticket_but_a_plain_project_does_not(folders, client):
    project(folders, "PLAIN")
    client.post("/api/projects/PLAIN/complete")
    project(folders, "ABC-9", CLOSED)                                   # a closed ticket and no repo
    client.post("/api/projects/ABC-9/complete")

    assert client.post("/api/completed/PLAIN/restore").json == {"id": "PLAIN"}
    assert client.post("/api/completed/ABC-9/restore").json == {"id": "ABC-9", "still_closed": True}


# ---------- review round 1 ----------

def test_a_box_answer_that_is_not_text_is_refused(folders, client):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    response = client.post("/api/projects/ABC-1/complete", json={"prod_folder": ["x"]})
    assert response.status_code == 400 and response.json["error"] == app_module.TODO_ODD
    assert (work / "ABC-1").is_dir()


def test_refusals_are_logged(folders, client, caplog):
    project(folders, "ABC-1", CLOSED, repo=True)
    with caplog.at_level(logging.WARNING):
        client.post("/api/projects/ABC-1/complete")
        client.post("/api/projects/ABC-1/complete", json={"prod_folder": 5})
    said = [r.getMessage() for r in caplog.records]
    assert any("ABC-1" in m and "no folder for completed projects" in m for m in said)
    assert any("ABC-1" in m and "not text" in m for m in said)


def test_a_folder_that_cannot_be_made_says_so_not_close_the_program(folders, client, monkeypatch):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    def refused(folder):
        raise PermissionError(13, "Access is denied", str(folder))
    monkeypatch.setattr(prod_folder, "make", refused)

    response = complete(client, folders, "ABC-1")

    assert response.status_code == 400
    assert response.json["error"] == app_module.CANT_MAKE.format(prod(folders).resolve(), "Access is denied")
    assert (work / "ABC-1").is_dir()


def test_when_the_folder_cannot_be_put_back_it_says_where_it_is_and_logs_it(folders, client, monkeypatch, caplog):
    project(folders, "ABC-1", CLOSED, repo=True)
    def brain_locked(*args, **kwargs):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(second_brain, "move_project_folder", brain_locked)
    real_move = prod_folder.move_out
    def move_then_lock(*args):
        moved = real_move(*args)
        monkeypatch.setattr(app_module.os, "rename", brain_locked)       # the move back fails too
        return moved
    monkeypatch.setattr(prod_folder, "move_out", move_then_lock)

    with caplog.at_level(logging.ERROR):
        response = complete(client, folders, "ABC-1")

    moved = (prod(folders) / "ABC-1").resolve()
    assert response.status_code == 400 and response.json["error"] == app_module.STUCK.format("ABC-1", moved)
    assert any("put" in r.getMessage() and "back" in r.getMessage() for r in caplog.records)


def test_the_not_in_work_repos_refusal_says_what_to_do():
    words = app_module.NOT_IN_WORK_REPOS.format("ABC-1", "x", "y")
    assert "Move the folder into work_repos" in words and "click Complete again" in words


def test_no_refusal_names_the_button_with_a_tick_it_no_longer_has():
    """The button reads "Complete" next to a drawn tick (redesign M8): no message writes "✓ Complete"."""
    messages = {name: words for name, words in vars(app_module).items() if name.isupper() and isinstance(words, str)}
    assert "OTHER_DRIVE" in messages and "NOT_IN_WORK_REPOS" in messages
    assert [name for name, words in messages.items() if "✓" in words] == []


def test_restore_with_the_folder_gone_brings_the_project_back_even_with_a_clash_or_no_work_repos(folders, client):
    _, work = folders
    for name in ("ABC-1", "ABC-2"):
        project(folders, name, CLOSED, repo=True)
        complete(client, folders, name)
        shutil.rmtree(prod(folders) / name)
    (work / "ABC-1").mkdir()                                                # a new ABC-1 in work_repos
    no_work = create_app(folders[0], work_repos_folder="", home=folders[0].parent).test_client()

    assert client.post("/api/completed/ABC-1/restore").json["warning"]
    assert no_work.post("/api/completed/ABC-2/restore").json["warning"]
    assert {"ABC-1", "ABC-2"} <= set(rows(client))


def test_other_drive_message_says_to_pick_a_folder_on_work_reposs_drive():
    words = app_module.OTHER_DRIVE.format("ABC-1", r"D:\work_repos")
    assert "same drive as D:\\work_repos" in words


# ---------- review round 2 ----------

def test_restore_never_moves_a_folder_that_is_not_in_a_tagged_folder(folders, client, tmp_path):
    """A hand-edited repo: line that names a folder with no tag file next to it: only the brain folder comes back."""
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    important = folders[0].parent / "Documents" / "Important"             # inside home, but no tag next to it
    important.mkdir()
    (important / "keep.txt").write_text("x", encoding="utf-8")
    brain_projects.set_overview(done_folder(folders, "ABC-1"), {"repo": str(important)})

    client.post("/api/completed/ABC-1/restore")

    assert (important / "keep.txt").is_file() and not (work / "ABC-1").exists()
    assert (prod(folders) / "ABC-1" / "job.py").is_file()                # and PROD_SCRIPTS was not touched either


def test_restore_never_moves_a_folder_from_a_tagged_folder_outside_the_allowed_places(folders, client, tmp_path):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    outside = tmp_path / "outside"
    prod_folder.make(outside)                                            # tagged, but not in the user's folder
    (outside / "ABC-1").mkdir()
    brain_projects.set_overview(done_folder(folders, "ABC-1"), {"repo": str(outside / "ABC-1")})

    response = client.post("/api/completed/ABC-1/restore")

    assert response.status_code == 400
    assert response.json["error"] == app_module.ODD_PROD_FOLDER.format((outside / "ABC-1").resolve())
    assert (outside / "ABC-1").is_dir() and not (work / "ABC-1").exists() and done_folder(folders, "ABC-1").is_dir()


def test_restore_finds_the_folder_after_prod_scripts_was_moved(folders, client):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    moved_to = folders[0].parent / "Desktop" / "PROD_SCRIPTS"
    moved_to.parent.mkdir()
    prod(folders).rename(moved_to)                                         # you moved PROD_SCRIPTS (tag goes along)

    restored = client.post("/api/completed/ABC-1/restore")

    assert restored.status_code == 200 and "warning" not in restored.json
    assert (work / "ABC-1" / "job.py").is_file() and not (moved_to / "ABC-1").exists()


# ---------- review round 3 ----------

def test_restore_never_moves_a_folder_named_with_dot_dot(folders, client):
    _, work = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    sneaky = f"{prod(folders)}/.."                                         # = Documents itself
    brain_projects.set_overview(done_folder(folders, "ABC-1"), {"repo": sneaky})

    client.post("/api/completed/ABC-1/restore")

    # Our own check must not move it (a Mac refuses to rename ".." anyway, Windows would move Documents)
    assert (folders[0].parent / "Documents" / "PROD_SCRIPTS" / "ABC-1").is_dir()     # Documents did not move
    assert not (work / "ABC-1").exists()


def test_restore_after_work_repos_moved_points_the_project_at_the_new_place(folders, client):
    brain, _ = folders
    project(folders, "ABC-1", CLOSED, repo=True)
    complete(client, folders, "ABC-1")
    new_work = brain.parent / "Desktop" / "work_repos"
    new_work.mkdir(parents=True)
    moved_app = create_app(brain, work_repos_folder=str(new_work), home=brain.parent).test_client()

    assert moved_app.post("/api/completed/ABC-1/restore").status_code == 200

    assert (new_work / "ABC-1" / "job.py").is_file()
    restored = brain / "projects" / "ABC-1"
    assert overview_of(restored)["repo"] == "" and brain_projects.repo_of(restored, new_work) == new_work / "ABC-1"
