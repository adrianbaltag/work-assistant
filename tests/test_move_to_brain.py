"""tools/move_to_brain.py: the one-time move of a project's notes from its repo (and its dashboard card) into the
second brain. Made-up folders in tmp_path, the real git in tmp folders, no network."""
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import brain_projects as bp     # noqa: E402
import move_to_brain as mtb     # noqa: E402
import second_brain as sb       # noqa: E402

NOW = datetime(2026, 12, 18, 9, 30)
NAME = "late-orders"
CLAUDE_LINE = f"Notes for this project (requirements, plan, handoff): second brain, projects/{NAME}/."

TRACKING = """# Tracking log

## Now working on
M2 — parse the alarm file

## Next up
M3 — email the report

## Last update
- 2026-11-06 — M1 ticked, 4 tests green
- 2026-11-05 — sent the draft
"""

HANDOFF = """# HANDOFF: late-orders

## Now working on
M2 — the weekly report

## Next up
- [ ] Email the report

## Last update
- 2026-12-13 — M1 ticked, 6 tests green.
"""

CARD = """---
title: Late orders report
status: active
priority: high
working_on: M2 of 3 · parse
next:
blocked_by:
jira: DEMO-7
folder: {repo}
tags: report, weekly
my_blocker:
source: work_repos
---

## Goal
Send the late orders every Monday.

## History
- 2026-11-08 · Claude · M1 done
- 2026-11-07 · you · call Dana
- 2026-11-05 · you · sent the draft
"""

REQUIREMENTS = "# late-orders — requirements\n\n**Status:** CONFIRMED BY CREATOR (2026-11-01)\n"
TICKET = "# DEMO-7\n\nThe late orders report must go out every Monday.\n"


# ---------- the made-up world ----------

def git(repo, *args):
    """Run the real git in a made-up repo and give what it printed."""
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, encoding="utf-8", check=True)
    return done.stdout.strip()


def new_repo(folder):
    """A made-up git repo on branch main, with no commit yet."""
    folder.mkdir(parents=True, exist_ok=True)
    git(folder, "init", "-q")
    git(folder, "symbolic-ref", "HEAD", "refs/heads/main")
    for key, value in (("user.email", "sam@example.com"), ("user.name", "Sam"), ("commit.gpgsign", "false")):
        git(folder, "config", key, value)
    return folder


def put(folder, files):
    """Write each {"path": text or bytes} under folder."""
    for name, data in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            file.write_bytes(data)
        else:
            file.write_text(data, encoding="utf-8", newline="\n")


def commit_all(repo, message="first"):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def world(tmp_path):
    """A brain (index.md only), work_repos with the repo late-orders (code, tests, the notes, committed), the cards
    folder with its card, and a settings.ini naming the three."""
    brain, work_repos, cards = tmp_path / "brain", tmp_path / "work_repos", tmp_path / "projects"
    brain.mkdir()
    put(brain, {sb.INDEX: sb.starter_index()})
    repo = new_repo(work_repos / NAME)
    put(repo, {"src/job.py": "x = 1\n", "tests/test_job.py": "def test_x():\n    pass\n", "README.md": "# Late\n",
               "CLAUDE.md": "# late-orders\n\nRead tracking_log.md first.\nRun the tests with pytest.\n",
               "tracking_log.md": TRACKING, "requirements.md": REQUIREMENTS, "PLAN.md": "# Plan\n\n### M1\n"})
    commit_all(repo)
    put(cards, {f"{NAME}/note.md": CARD.format(repo=repo)})
    settings = tmp_path / "settings.ini"
    settings.write_text(f"brain_folder={brain}\nwork_repos_folder={work_repos}\nprojects_folder={cards}\n",
                        encoding="utf-8")
    return SimpleNamespace(tmp=tmp_path, brain=brain, work_repos=work_repos, cards=cards, repo=repo,
                           settings=settings, folder=brain / "projects" / NAME)


def move(world, capsys, *args):
    """Run the tool as on the command line. Gives (exit code, what it printed)."""
    code = mtb.main([str(a) for a in args], settings_path=world.settings, now=NOW)
    out = capsys.readouterr()
    return code, out.out + out.err


def files_of(folder):
    """{posix path: bytes} of every file under folder, .git left out."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(folder).parts}


def snapshot(world):
    return files_of(world.tmp), git(world.repo, "log", "--format=%H"), git(world.repo, "status", "--porcelain")


def page(world, name):
    return (world.folder / name).read_text(encoding="utf-8")


# ---------- the dry run ----------

def test_dry_run_lists_every_file_and_where_it_goes(world, capsys):
    put(world.repo, {"ticket.md": TICKET, "handoffs/plan-x.md": "x\n"})
    code, out = move(world, capsys, world.repo, "--dry-run")
    assert code == 0
    for line in ("tracking_log.md  ->  handoff.md", "requirements.md  ->  requirements.md",
                 "PLAN.md  ->  plan.md", "ticket.md  ->  requirements.md", "handoffs/plan-x.md  ->  raw/handoffs/plan-x.md",
                 "card note.md  ->  overview.md"):
        assert line in out
    assert "title: Late orders report" in out          # what the overview will say
    assert "src/job.py" not in out


def test_dry_run_changes_nothing(world, capsys):
    before = snapshot(world)
    move(world, capsys, world.repo, "--dry-run")
    assert snapshot(world) == before


# ---------- what becomes what ----------

def test_the_card_fields_and_goal_become_the_overview(world, capsys):
    assert move(world, capsys, world.repo)[0] == 0
    overview = bp.read_overview(world.folder)
    assert (overview["title"], overview["priority"], overview["tags"], overview["jira"]) == \
        ("Late orders report", "high", "report, weekly", "DEMO-7")
    assert overview["goal"] == "Send the late orders every Monday."
    assert "repo:\n" in page(world, "overview.md")          # work_repos/NAME: the line stays empty
    assert "status:" not in page(world, "overview.md")


def test_no_card_still_moves_the_notes(world, capsys):
    (world.cards / NAME / "note.md").unlink()
    assert move(world, capsys, world.repo)[0] == 0
    assert bp.read_overview(world.folder)["title"] == NAME
    assert page(world, "requirements.md") == REQUIREMENTS


def test_a_tracking_log_becomes_the_handoff_with_every_line_kept(world, capsys):
    (world.cards / NAME / "note.md").unlink()
    move(world, capsys, world.repo)
    lines = page(world, "handoff.md").splitlines()
    assert lines[0] == f"# {NAME}: handoff"
    kept = TRACKING.splitlines()[1:]
    assert [line for line in lines[1:] if line in kept] == kept


def test_a_handoff_file_wins_over_a_tracking_log(world, capsys):
    (world.cards / NAME / "note.md").unlink()
    put(world.repo, {"handoffs/HANDOFF.md": HANDOFF})
    commit_all(world.repo, "handoff")
    move(world, capsys, world.repo)
    assert page(world, "handoff.md").splitlines()[0] == f"# {NAME}: handoff"
    assert "- [ ] Email the report" in page(world, "handoff.md")
    assert page(world, "raw/tracking_log.md") == TRACKING


def test_requirements_plan_and_review_notes_move_as_they_are(world, capsys):
    put(world.repo, {"review-notes.md": "# Review notes\n"})
    move(world, capsys, world.repo)
    assert page(world, "requirements.md") == REQUIREMENTS
    assert page(world, "plan.md") == "# Plan\n\n### M1\n"
    assert page(world, "review-notes.md") == "# Review notes\n"
    assert not (world.repo / "PLAN.md").exists()


def test_an_old_ticket_md_ends_up_as_the_pasted_ticket(world, capsys):
    put(world.repo, {"ticket.md": TICKET})
    move(world, capsys, world.repo)
    text = page(world, "requirements.md")
    assert text.startswith(REQUIREMENTS)
    assert text.endswith(f"{bp.TICKET_HEADING}\nThe late orders report must go out every Monday.\n")
    assert not (world.folder / "raw" / "ticket.md").exists()


def test_other_note_files_go_to_raw_under_their_old_path(world, capsys):
    others = {"handoffs/plan-x.md": "plan x\n", "COMPLETED_HANDOFFS/handoff-20261101-1000.md": "done\n",
              "old/ticket.md": "old ticket\n", "TODO.md": "- one\n", "docs/research/a.md": "research\n"}
    put(world.repo, others)
    move(world, capsys, world.repo)
    for name, text in others.items():
        assert page(world, f"raw/{name}") == text
        assert not (world.repo / name).exists()


def test_meetings_drafts_and_the_cards_files_keep_their_place(world, capsys):
    put(world.repo, {"meetings/2026-11-01.md": "met\n", "drafts/email.md": "Hi\n"})
    put(world.cards / NAME, {"sessions/call.md": "call notes\n", "raw/pic.png": b"\x89PNG\x00\x01"})
    move(world, capsys, world.repo)
    assert page(world, "meetings/2026-11-01.md") == "met\n"
    assert page(world, "drafts/email.md") == "Hi\n"
    assert page(world, "meetings/call.md") == "call notes\n"
    assert (world.folder / "raw" / "pic.png").read_bytes() == b"\x89PNG\x00\x01"


def test_decision_records_go_to_decisions(world, capsys):
    put(world.repo, {"docs/decisions/0001-use-sqlite.md": "# Use SQLite\n"})
    move(world, capsys, world.repo)
    assert page(world, "decisions/0001-use-sqlite.md") == "# Use SQLite\n"
    assert not (world.repo / "docs" / "decisions").exists()


def test_a_history_line_you_typed_is_kept_in_last_update(world, capsys):
    move(world, capsys, world.repo)
    text = page(world, "handoff.md")
    assert "- 2026-11-07 — call Dana" in text.splitlines()
    assert text.count("sent the draft") == 1            # the handoff has it already
    assert "M1 done" not in text                          # Claude's lines came from the handoff: not added


def test_a_history_line_you_typed_goes_in_by_its_date(world, capsys):
    # 12/20/2026, M8c rehearsal on Windows: a card line older than the log's newest landed above it
    card = CARD.format(repo=world.repo).replace("- 2026-11-05 · you · sent the draft",
                                                "- 2026-11-05 · you · sent the draft\n- 2026-11-04 · you · asked Sam")
    put(world.cards, {f"{NAME}/note.md": card})
    move(world, capsys, world.repo)
    dated = [line for line in page(world, "handoff.md").splitlines() if line.startswith("- 2026-")]
    assert dated == ["- 2026-12-18 — notes moved to the second brain", "- 2026-11-07 — call Dana",
                     "- 2026-11-06 — M1 ticked, 4 tests green", "- 2026-11-05 — sent the draft",
                     "- 2026-11-04 — asked Sam"]


def test_a_history_line_goes_in_by_its_date_in_a_log_written_oldest_first(world, capsys):
    # review note 3: an old log with its oldest line on top keeps that order around the card's line; the "notes
    # moved" line goes on top, as every later line does (bp.add_update)
    put(world.repo, {"tracking_log.md": TRACKING.replace("- 2026-11-06 — M1 ticked, 4 tests green\n"
                                                         "- 2026-11-05 — sent the draft\n",
                                                         "- 2026-11-05 — sent the draft\n"
                                                         "- 2026-11-06 — M1 ticked, 4 tests green\n"
                                                         "- 2026-11-09 — M2 started\n")})
    commit_all(world.repo, "oldest first")
    move(world, capsys, world.repo)
    dated = [line for line in page(world, "handoff.md").splitlines() if line.startswith("- 2026-")]
    assert dated == ["- 2026-12-18 — notes moved to the second brain", "- 2026-11-05 — sent the draft",
                     "- 2026-11-06 — M1 ticked, 4 tests green", "- 2026-11-07 — call Dana",
                     "- 2026-11-09 — M2 started"]


def test_code_charts_and_claude_md_stay_in_the_repo(world, capsys):
    stay = {"docs/diagrams/flow.html": "<html></html>\n", "queries/late.sql": "select 1;\n", "data/orders.csv": "a\n"}
    put(world.repo, stay)
    move(world, capsys, world.repo)
    for name in ("src/job.py", "tests/test_job.py", "README.md", "CLAUDE.md", *stay):
        assert (world.repo / name).is_file(), name
    assert not (world.folder / "raw" / "src").exists()
    assert not (world.folder / "README.md").exists()


def test_claude_md_gets_one_line_that_names_the_brain_folder(world, capsys):
    code, out = move(world, capsys, world.repo)
    assert "Read tracking_log.md first." in out          # a line that names a moved file: printed, for a fix by hand
    move(world, capsys, world.repo)
    text = (world.repo / "CLAUDE.md").read_text(encoding="utf-8")
    assert text.count(CLAUDE_LINE) == 1
    assert text.startswith("# late-orders\n\nRead tracking_log.md first.\n")


def test_an_old_brain_page_of_the_project_goes_into_its_folder(world, capsys):
    put(world.brain, {f"projects/{NAME}.md": "# Late orders\n- where it is: work_repos\n"})
    index = (world.brain / sb.INDEX).read_text(encoding="utf-8").replace(
        "## projects\n", "## projects\n", 1)
    index = sb.with_index_line(index, sb.read_index(world.brain), "projects",
                               f"- [Late orders | {NAME}](projects/{NAME}.md): the old page")
    (world.brain / sb.INDEX).write_text(index, encoding="utf-8")
    move(world, capsys, world.repo)
    assert page(world, f"raw/{NAME}.md") == "# Late orders\n- where it is: work_repos\n"
    assert not (world.brain / "projects" / f"{NAME}.md").exists()
    links = [p["link"] for p in sb.read_index(world.brain)["categories"]["projects"]["pages"]]
    assert links == [f"projects/{NAME}/overview.md"]


# ---------- git ----------

def test_the_old_files_leave_the_repo_in_one_commit_and_git_still_has_them(world, capsys):
    before = git(world.repo, "rev-list", "--count", "HEAD")
    move(world, capsys, world.repo)
    assert int(git(world.repo, "rev-list", "--count", "HEAD")) == int(before) + 1
    assert git(world.repo, "log", "-1", "--format=%s") == "Notes moved to the second brain"
    assert git(world.repo, "show", "HEAD~1:tracking_log.md") + "\n" == TRACKING
    assert not (world.repo / "tracking_log.md").exists()
    assert git(world.repo, "status", "--porcelain") == ""


def test_other_unsaved_work_in_the_repo_is_not_committed(world, capsys):
    put(world.repo, {"src/job.py": "x = 2\n", "src/new.py": "y = 1\n", "src/staged.py": "z = 1\n"})
    git(world.repo, "add", "src/staged.py")
    move(world, capsys, world.repo)
    changed = git(world.repo, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert sorted(changed) == ["CLAUDE.md", "PLAN.md", "requirements.md", "tracking_log.md"]
    status = sorted(line.strip() for line in git(world.repo, "status", "--porcelain").splitlines())
    assert status == ["?? src/new.py", "A  src/staged.py", "M src/job.py"]


def test_a_file_with_unsaved_changes_gives_the_brain_its_newest_text(world, capsys):
    put(world.repo, {"requirements.md": REQUIREMENTS + "\nA new line.\n"})
    code, out = move(world, capsys, world.repo, "--dry-run")
    assert "requirements.md  ->  requirements.md  (unsaved changes: the brain gets the newest text)" in out
    move(world, capsys, world.repo)
    assert page(world, "requirements.md") == REQUIREMENTS + "\nA new line.\n"
    assert git(world.repo, "show", "HEAD~1:requirements.md") + "\n" == REQUIREMENTS


def test_files_git_does_not_track_are_moved_without_git(world, capsys):
    put(world.repo, {"handoffs/notes.md": "not in git\n"})
    move(world, capsys, world.repo)
    assert page(world, "raw/handoffs/notes.md") == "not in git\n"
    assert not (world.repo / "handoffs").exists()
    assert "handoffs/notes.md" not in git(world.repo, "show", "--name-only", "--format=", "HEAD")


def test_a_folder_that_is_no_git_repo_is_moved_without_a_commit(world, capsys):
    plain = world.work_repos / "plain-job"
    put(plain, {"job.py": "x = 1\n", "tracking_log.md": TRACKING, "requirements.md": REQUIREMENTS})
    assert move(world, capsys, plain)[0] == 0
    folder = world.brain / "projects" / "plain-job"
    assert (folder / "requirements.md").read_text(encoding="utf-8") == REQUIREMENTS
    assert sorted(p.name for p in plain.iterdir()) == ["CLAUDE.md", "job.py"]
    assert not (plain / ".git").exists()


def test_the_notes_are_not_behind_right_after_the_move(world, capsys):
    move(world, capsys, world.repo)
    assert bp.notes_behind(world.folder, bp.git_line(world.repo)) is False
    assert "notes moved to the second brain" in bp.read_handoff(page(world, "handoff.md"))["last"][0]


def test_the_move_into_a_brain_with_an_index_saved_on_windows_leaves_plain_line_ends(world, capsys):
    (world.brain / sb.INDEX).write_bytes(sb.starter_index().replace("\n", "\r\n").encode("utf-8"))
    move(world, capsys, world.repo)
    saved = (world.brain / sb.INDEX).read_bytes()
    assert b"\r" not in saved
    assert saved.decode("utf-8").count(f"(projects/{NAME}/overview.md)") == 1


def test_the_check_finds_nothing_after_the_move(world, capsys):
    put(world.repo, {"handoffs/HANDOFF.md": HANDOFF, "docs/research/a.md": "r\n", "Meetings/x.md": "m\n"})
    move(world, capsys, world.repo)
    assert bp.check(world.brain, world.work_repos) == []


# ---------- safety ----------

def test_a_page_that_cannot_be_written_stops_the_move_and_puts_everything_back(world, capsys, monkeypatch):
    before = snapshot(world)
    real = mtb.write_bytes

    def locked_plan(path, data):
        if Path(path).name == "plan.md":
            raise PermissionError(13, "Permission denied")
        real(path, data)

    monkeypatch.setattr(mtb, "write_bytes", locked_plan)
    code, out = move(world, capsys, world.repo)
    assert code == 1
    assert "plan.md" in out and "Nothing was moved" in out
    assert snapshot(world) == before
    assert not world.folder.exists()


def test_a_brain_page_that_is_there_is_never_overwritten(world, capsys):
    put(world.folder, {"requirements.md": "mine\n"})
    move(world, capsys, world.repo)
    assert page(world, "requirements.md") == "mine\n"
    assert page(world, "raw/requirements.md") == REQUIREMENTS


def test_a_second_run_changes_nothing(world, capsys):
    put(world.repo, {"ticket.md": TICKET, "meetings/a.md": "a\n"})
    put(world.cards / NAME, {"sessions/call.md": "call\n"})
    move(world, capsys, world.repo)
    before = snapshot(world)
    assert move(world, capsys, world.repo)[0] == 0
    assert snapshot(world) == before


# ---------- finished projects and the shared files ----------

def test_a_finished_project_goes_to_completed_projects_with_its_story(world, capsys):
    prod = new_repo(world.tmp / "PROD_SCRIPTS" / "DEMO-9")
    put(prod, {"job.py": "x = 1\n", "tracking_log.md": TRACKING, "requirements.md": REQUIREMENTS})
    commit_all(prod)
    card = (CARD.format(repo=world.work_repos / "DEMO-9").replace("title: Late orders report", "title: Demo nine")
            .replace("source: work_repos\n", f"source: work_repos\nprod_folder: {prod}\n"))
    put(world.cards, {"_archive/DEMO-9 (2026-12-01 10-00)/note.md": card})
    put(world.brain, {"completed_projects/DEMO-9.md": "# DEMO-9: the story\n\nIt went well.\n"})
    assert move(world, capsys, "--finished")[0] == 0
    done = world.brain / "completed_projects" / "DEMO-9"
    assert (done / "story.md").read_text(encoding="utf-8") == "# DEMO-9: the story\n\nIt went well.\n"
    assert not (world.brain / "completed_projects" / "DEMO-9.md").exists()
    overview = bp.read_overview(done)
    assert overview["title"] == "Demo nine"
    assert Path(overview["repo"]) == prod
    assert (done / "requirements.md").read_text(encoding="utf-8") == REQUIREMENTS
    assert not (prod / "tracking_log.md").exists()
    links = [p["link"] for p in sb.read_index(world.brain)["categories"]["completed_projects"]["pages"]]
    assert links == ["completed_projects/DEMO-9/overview.md"]


def test_shared_moves_todos_ideas_and_the_glossary_to_the_top_of_the_brain(world, capsys):
    todos = "# To do (edited by the Work Assistant To do page)\n\n- [ ] (high) call the vendor\n"
    put(world.cards, {"todos.md": todos, "ideas.md": "# Ideas\n\n- a dark page\n"})
    put(world.work_repos, {"GLOSSARY.md": "# Team words\n\n- MOP: method of procedure\n"})
    assert move(world, capsys, "--shared")[0] == 0
    assert (world.brain / "todos.md").read_text(encoding="utf-8") == todos
    assert (world.brain / "ideas.md").read_text(encoding="utf-8") == "# Ideas\n\n- a dark page\n"
    assert (world.brain / "GLOSSARY.md").read_text(encoding="utf-8") == "# Team words\n\n- MOP: method of procedure\n"
    assert not (world.work_repos / "GLOSSARY.md").exists()


@pytest.mark.parametrize("old_line", [sb.OLD_GLOSSARY_LINE, sb.GLOSSARY_LINE])
def test_shared_takes_the_old_team_words_line_out_of_the_index(world, capsys, old_line):
    # 12/20/2026, M8c rehearsal on Windows: the old line still pointed at ../GLOSSARY.md after the glossary moved
    starter = sb.starter_index()
    put(world.brain, {sb.INDEX: starter.replace(sb.TITLE, f"{sb.TITLE}\n\n{old_line}")})
    put(world.work_repos, {"GLOSSARY.md": "# Team words\n"})
    code, out = move(world, capsys, "--shared", "--dry-run")
    assert code == 0 and "Team words line" in out
    assert old_line in (world.brain / sb.INDEX).read_text(encoding="utf-8")        # a dry run changes nothing
    assert move(world, capsys, "--shared")[0] == 0
    assert (world.brain / sb.INDEX).read_text(encoding="utf-8") == starter
    assert (world.brain / "GLOSSARY.md").is_file()


def test_the_team_words_line_stays_while_the_old_glossary_stays(world, capsys):
    # review note 1: the brain has its own, other GLOSSARY.md, so the old one is not moved: the line still points at it
    index = sb.starter_index().replace(sb.TITLE, f"{sb.TITLE}\n\n{sb.OLD_GLOSSARY_LINE}")
    put(world.brain, {sb.INDEX: index, "GLOSSARY.md": "# Team words\n\n- the brain's own\n"})
    put(world.work_repos, {"GLOSSARY.md": "# Team words\n\n- the old one\n"})
    code, out = move(world, capsys, "--shared")
    assert code == 0 and "join the two by hand" in out
    assert (world.brain / sb.INDEX).read_text(encoding="utf-8") == index
    assert (world.work_repos / "GLOSSARY.md").is_file()


def test_the_team_words_line_goes_when_the_brain_has_the_same_glossary(world, capsys):
    # review note 1: the same words in both places: the old file leaves, and so does the line
    put(world.brain, {sb.INDEX: sb.starter_index().replace(sb.TITLE, f"{sb.TITLE}\n\n{sb.OLD_GLOSSARY_LINE}"),
                      "GLOSSARY.md": "# Team words\n"})
    put(world.work_repos, {"GLOSSARY.md": "# Team words\n"})
    assert move(world, capsys, "--shared")[0] == 0
    assert (world.brain / sb.INDEX).read_text(encoding="utf-8") == sb.starter_index()
    assert not (world.work_repos / "GLOSSARY.md").exists()


def test_shared_moves_the_lists_into_a_brain_with_no_index(world, capsys):
    # review note 2: the line step needs index.md; without one, the shared files still move
    (world.brain / sb.INDEX).unlink()
    put(world.cards, {"todos.md": "# To do\n\n- [ ] call the vendor\n"})
    put(world.work_repos, {"GLOSSARY.md": "# Team words\n"})
    assert move(world, capsys, "--shared")[0] == 0
    assert (world.brain / "GLOSSARY.md").is_file() and (world.brain / "todos.md").is_file()


def brain_with_open_items(world):
    new_repo(world.brain)
    put(world.brain, {
        sb.OPEN_ITEMS: "# OPEN ITEMS\n\n- Vendor -> O.I._HANDOFFS/vendor.md\n",
        "O.I._HANDOFFS/vendor.md": "# HANDOFF: Vendor\n\n## Next up\n- [ ] call the vendor\n- [x] send the form\n",
        "session_handoffs/handoff-12-18-2026_2203_EST.md":
            "# Session handoff\n\n## Open\n- 12/18/2026 22:03 EST: fix the check\n"
            "- 12/17/2026 10:00 EST: an old thing (removed 12/18/2026 10:00 EST)\n\n## Where\n- 12/18/2026 22:03 EST: x\n"})
    commit_all(world.brain, "brain")


def test_open_items_and_open_handoff_lines_become_todos(world, capsys):
    brain_with_open_items(world)
    assert move(world, capsys, "--shared")[0] == 0
    lines = (world.brain / "todos.md").read_text(encoding="utf-8").splitlines()
    assert "- [ ] call the vendor" in lines
    assert "- [ ] fix the check" in lines
    assert not any("send the form" in line or "an old thing" in line for line in lines)
    assert not (world.brain / sb.OPEN_ITEMS).exists()
    assert not (world.brain / sb.OI_FOLDER).exists()
    assert git(world.brain, "show", f"HEAD~1:{sb.OPEN_ITEMS}")          # git still has it


def test_a_handoff_line_that_only_says_nothing_is_open_becomes_no_todo(world, capsys):
    # 12/20/2026: the Mac's real dry run listed "- [ ] Nothing open." as a To do item
    new_repo(world.brain)
    put(world.brain, {
        "session_handoffs/handoff-12-17-2026_2230_EST.md":
            "# Session handoff\n\n## Open\n- 12/17/2026 22:36 EST: Nothing open.\n- None open\n- No open items.\n"
            "- Nothing is open.\n",
        "session_handoffs/handoff-12-18-2026_2203_EST.md":
            "# Session handoff\n\n## Open\n- 12/18/2026 22:03 EST: Nothing open in Jira for the vendor: open a ticket.\n"})
    commit_all(world.brain, "brain")
    code, out = move(world, capsys, "--shared")[:2]
    assert code == 0
    lines = (world.brain / "todos.md").read_text(encoding="utf-8").splitlines()
    boxes = [line for line in lines if line.startswith("- [ ] ")]
    assert boxes == ["- [ ] Nothing open in Jira for the vendor: open a ticket."]   # a real line that starts the same stays
    assert "Nothing open." not in out and "None open" not in out and "No open items" not in out


def test_the_brain_gets_its_own_commit_when_it_is_a_git_repo(world, capsys):
    new_repo(world.brain)
    commit_all(world.brain, "brain")
    put(world.brain, {"people/me.md": "not mine to commit\n"})
    move(world, capsys, world.repo)
    assert git(world.brain, "rev-list", "--count", "HEAD") == "2"
    committed = git(world.brain, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert f"projects/{NAME}/overview.md" in committed and sb.INDEX in committed
    assert "people/me.md" not in committed
    assert git(world.brain, "status", "--porcelain") == "?? people/"


def test_shared_dry_run_changes_nothing(world, capsys):
    brain_with_open_items(world)
    put(world.cards, {"todos.md": "# To do\n\n- [ ] x\n"})
    put(world.work_repos, {"GLOSSARY.md": "# Team words\n"})
    before = files_of(world.tmp), git(world.brain, "log", "--format=%H")
    code, out = move(world, capsys, "--shared", "--dry-run")
    assert code == 0 and "GLOSSARY.md" in out and "call the vendor" in out
    assert (files_of(world.tmp), git(world.brain, "log", "--format=%H")) == before


# ---------- repairs after the M2 review ----------

def two_finished_cards(world, second_log):
    """Two archived cards, DEMO-10 then DEMO-9 (A to Z), each with its git repo in PROD_SCRIPTS. second_log = the
    tracking log of DEMO-9, the second one moved. Gives the two repos."""
    repos = []
    for name, log in (("DEMO-10", TRACKING), ("DEMO-9", second_log)):
        prod = new_repo(world.tmp / "PROD_SCRIPTS" / name)
        put(prod, {"job.py": "x = 1\n", "tracking_log.md": log})
        commit_all(prod)
        card = CARD.format(repo=world.work_repos / name).replace(
            "source: work_repos\n", f"source: work_repos\nprod_folder: {prod}\n")
        put(world.cards, {f"_archive/{name} (2026-12-01 10-00)/note.md": card})
        repos.append(prod)
    return repos


def test_finished_checks_every_card_before_it_moves_any(world, capsys):
    good, bad = two_finished_cards(world, b"\xff\xfe not utf-8 \x81\n")      # DEMO-9, the second, is bad
    before = snapshot(world)
    code, out = move(world, capsys, "--finished")
    assert code == 1
    assert "tracking_log.md" in out and "Nothing was moved" in out
    assert snapshot(world) == before
    assert (good / "tracking_log.md").is_file()


def test_finished_stopped_part_way_says_which_moved(world, capsys, monkeypatch):
    first, second = two_finished_cards(world, TRACKING)
    real = mtb.write_bytes

    def locked(path, data):
        if "DEMO-9" in Path(path).as_posix() and Path(path).name == "handoff.md":
            raise PermissionError(13, "Permission denied")
        real(path, data)

    monkeypatch.setattr(mtb, "write_bytes", locked)
    code, out = move(world, capsys, "--finished")
    assert code == 1
    assert "Moved before the stop: DEMO-10" in out
    assert "Nothing of DEMO-9 was moved" in out
    assert not (first / "tracking_log.md").exists()
    assert (second / "tracking_log.md").is_file()


def test_shared_leaves_open_item_files_git_does_not_keep(world, capsys):
    brain_with_open_items(world)
    put(world.brain, {"O.I._HANDOFFS/new.md": "# HANDOFF: New\n\n## Watch out\n- keep me\n\n## Next up\n- [ ] new box\n"})
    put(world.brain, {"O.I._HANDOFFS/vendor.md": "# HANDOFF: Vendor\n\n## Next up\n- [ ] call the vendor\n- [ ] edited\n"})
    code, out = move(world, capsys, "--shared")
    assert code == 0
    assert (world.brain / "O.I._HANDOFFS" / "new.md").read_text(encoding="utf-8").endswith("- [ ] new box\n")
    assert "- [ ] edited" in (world.brain / "O.I._HANDOFFS" / "vendor.md").read_text(encoding="utf-8")
    assert "O.I._HANDOFFS/new.md stays" in out and "O.I._HANDOFFS/vendor.md stays" in out
    assert not (world.brain / sb.OPEN_ITEMS).exists()          # committed, no unsaved change: it leaves
    assert "- [ ] new box" in (world.brain / "todos.md").read_text(encoding="utf-8")


def test_a_ticket_is_never_lost_when_the_brain_has_its_own_requirements(world, capsys):
    put(world.folder, {"requirements.md": "mine\n"})
    put(world.repo, {"ticket.md": TICKET})
    code, out = move(world, capsys, world.repo, "--dry-run")
    assert "ticket.md  ->  raw/requirements.md" in out
    move(world, capsys, world.repo)
    assert page(world, "requirements.md") == "mine\n"
    assert page(world, "raw/requirements.md").endswith("The late orders report must go out every Monday.\n")


def test_finished_keeps_the_index_line_of_every_card(world, capsys):
    two_finished_cards(world, TRACKING)
    assert move(world, capsys, "--finished")[0] == 0
    links = [p["link"] for p in sb.read_index(world.brain)["categories"]["completed_projects"]["pages"]]
    assert links == ["completed_projects/DEMO-10/overview.md", "completed_projects/DEMO-9/overview.md"]
