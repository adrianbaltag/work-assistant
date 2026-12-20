"""ticket_start.py: a repo's starter files and folders, and its folder in the second brain (redesign M5).

The notes (requirements.md, plan.md, handoff.md, review-notes.md) are pages in the brain folder projects/<KEY>/,
never files in the repo. Every test gets a made-up Work Assistant folder (settings.ini with brain_folder= and
work_repos_folder=), a starter brain, a made-up repo folder in work_repos and a fixed clock. Made-up names only.
"""
import importlib.util
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

import second_brain as sb
import ticket_start as ts

NOW = datetime(2026, 12, 14, 14, 12, tzinfo=timezone.utc)       # 12/14/2026 09:12 EST
RUNNER = Path(__file__).resolve().parent.parent / "ticket-flow" / "scripts" / "run_ticket_start.py"
FOLDERS = ["script", "queries", "data"]
BRAIN_LINE = "Notes: second brain, projects/DEMO-12/ (requirements.md, plan.md, handoff.md, review-notes.md)."


@pytest.fixture
def home(tmp_path):
    """A Work Assistant folder whose settings.ini names a starter brain and work_repos next to it."""
    folder = tmp_path / "work-assistant"
    folder.mkdir()
    sb.make_starter(tmp_path / "brain")
    (folder / "settings.ini").write_text(f"brain_folder={tmp_path / 'brain'}\n"
                                         f"work_repos_folder={tmp_path / 'work_repos'}\n", encoding="utf-8")
    return folder


@pytest.fixture
def ticket(tmp_path):
    """A new repo in work_repos, with git, as the engineer makes it for a ticket."""
    folder = tmp_path / "work_repos" / "DEMO-12"
    folder.mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
    return folder


def brain(home):
    return home.parent / "brain"


def project(home, key="DEMO-12"):
    return brain(home) / "projects" / key


def run(ticket, home, key="DEMO-12"):
    return ts.main([str(ticket), "--key", key], home=home, now=NOW)


def snapshot(folder):
    """Every file and folder under folder, with each file's bytes, to show what was (not) written. Not .git/."""
    return {path.relative_to(folder).as_posix(): (path.read_bytes() if path.is_file() else None)
            for path in sorted(folder.rglob("*")) if ".git" not in path.relative_to(folder).parts}


def git_status(folder):
    return subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=folder,
                          capture_output=True, text=True, check=True).stdout.splitlines()


def jira_line(home, key):
    return next(line for line in (project(home, key) / "overview.md").read_text(encoding="utf-8").splitlines()
                if line.startswith("jira:"))


def test_a_key_that_is_not_a_jira_key_gets_an_empty_jira_line(tmp_path, home):
    """M5 review: a brought-in folder like old-scripts is not a Jira ticket: no Jira pill, no Open in Jira."""
    for key in ("old-scripts", "OLD_REPORT", "phase-2"):
        folder = tmp_path / "work_repos" / key
        folder.mkdir(parents=True)
        assert run(folder, home, key=key) == 0
        assert jira_line(home, key) == "jira:"


def test_a_jira_key_is_the_jira_line(ticket, home):
    assert run(ticket, home) == 0
    assert jira_line(home, "DEMO-12") == "jira: DEMO-12"


def test_ticket_start_makes_the_brain_folder_and_the_claude_md_line(ticket, home, capsys):
    assert run(ticket, home) == 0

    claude = (ticket / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.startswith("# DEMO-12\n")
    assert f"\n{BRAIN_LINE}\n" in claude
    assert "\nGit: main, no push\n" in claude
    assert "<" not in claude                                        # every <...> part is filled in
    assert "data/" in (ticket / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert not (ticket / "meetings").exists() and not (ticket / "drafts").exists()     # those are in the brain
    for name in FOLDERS:
        assert (ticket / name).is_dir()
    # The notes are in the brain: the repo gets no notes file.
    assert sorted(git_status(ticket)) == ["?? .gitignore", "?? CLAUDE.md"]
    folder = project(home)
    assert sorted(path.name for path in folder.iterdir()) == ["handoff.md", "overview.md"]
    overview = (folder / "overview.md").read_text(encoding="utf-8")
    assert overview.startswith("---\ntitle: DEMO-12\npriority: normal\n")
    assert "\njira: DEMO-12\n" in overview and "\nrepo:\n" in overview      # repo: empty = work_repos/DEMO-12
    assert overview.endswith("\n## Goal\na ticket, its goal not written yet\n")
    assert (folder / "handoff.md").read_text(encoding="utf-8") == (
        "# DEMO-12: handoff\n\n## Now working on\nUnderstand the ticket\n\n## Next up\n"
        "- [ ] Get the creator's yes on the real issue\n\n## Last update\n- 2026-12-14 — folder set up, ticket read\n")
    assert "- [DEMO-12](projects/DEMO-12/overview.md): a ticket, its goal not written yet" in (
        brain(home) / sb.INDEX).read_text(encoding="utf-8").splitlines()
    out = capsys.readouterr().out
    assert "Made CLAUDE.md" in out and "Made the folder script/" in out
    assert "Second brain: made projects/DEMO-12/ (overview.md, handoff.md)" in out


def test_ticket_start_twice_makes_nothing_new(ticket, home, capsys):
    run(ticket, home)
    before, brain_before = snapshot(ticket), snapshot(brain(home))
    capsys.readouterr()

    assert run(ticket, home) == 0

    assert snapshot(ticket) == before
    assert snapshot(brain(home)) == brain_before
    assert capsys.readouterr().out.strip() == ts.NOTHING_TO_MAKE


def test_ticket_start_takes_back_what_it_made_when_a_write_fails(ticket, home, capsys, monkeypatch):
    """handoff.md in the brain can't be written: the repo's CLAUDE.md and .gitignore, the brain folder and its
    index line, all made a moment ago, go again."""
    before, brain_before = snapshot(ticket), snapshot(brain(home))
    write = ts.write_new

    def locked(path, text):
        if path.name == "handoff.md":
            raise PermissionError(13, "Permission denied", str(path))
        write(path, text)

    monkeypatch.setattr(ts, "write_new", locked)

    assert run(ticket, home) == 1

    assert snapshot(ticket) == before
    assert snapshot(brain(home)) == brain_before
    err = capsys.readouterr().err
    assert "handoff.md" in err and "Nothing was made" in err and "close it" in err.lower()


def test_the_starter_files_come_from_the_shapes_in_starter_files_md(ticket, home):
    """One copy of each shape: the skill's side file. A change there is what the script writes."""
    shapes = ts.shapes()
    assert {"CLAUDE.md", ".gitignore", "overview.md", "handoff.md"} <= set(shapes)
    run(ticket, home)
    assert (ticket / ".gitignore").read_text(encoding="utf-8") == shapes[".gitignore"]
    assert (ticket / "CLAUDE.md").read_text(encoding="utf-8") == shapes["CLAUDE.md"].replace("<TICKET-KEY>", "DEMO-12")


def test_a_starter_file_that_is_there_is_never_overwritten(ticket, home):
    (ticket / "CLAUDE.md").write_text("# my own notes\n", encoding="utf-8")
    (ticket / ".gitignore").write_text("*.csv\n", encoding="utf-8")

    assert run(ticket, home) == 0

    assert (ticket / "CLAUDE.md").read_text(encoding="utf-8") == "# my own notes\n"
    assert (ticket / ".gitignore").read_text(encoding="utf-8") == "*.csv\n"
    assert (project(home) / "handoff.md").is_file()                  # the missing ones are still made


def test_a_brain_folder_that_is_there_gets_only_its_missing_handoff(ticket, home):
    run(ticket, home)
    overview = (project(home) / "overview.md").read_bytes()
    (project(home) / "handoff.md").unlink()
    index = (brain(home) / sb.INDEX).read_bytes()

    assert run(ticket, home) == 0

    assert (project(home) / "overview.md").read_bytes() == overview
    assert (project(home) / "handoff.md").is_file()
    assert (brain(home) / sb.INDEX).read_bytes() == index


def test_a_repo_outside_work_repos_gets_its_path_on_the_repo_line(tmp_path, home):
    elsewhere = tmp_path / "elsewhere" / "DEMO-12"
    elsewhere.mkdir(parents=True)

    assert run(elsewhere, home) == 0

    assert f"\nrepo: {elsewhere}\n" in (project(home) / "overview.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("old", ["report.py", "lookup.sql", "try.ipynb", "tests/test_report.py"])
def test_an_old_ticket_with_code_in_its_top_folder_gets_no_folders(ticket, home, old):
    (ticket / old).parent.mkdir(exist_ok=True)
    (ticket / old).write_text("x = 1\n", encoding="utf-8")

    assert run(ticket, home) == 0

    assert (ticket / "CLAUDE.md").is_file()                         # the starter files still come
    for name in FOLDERS:
        assert not (ticket / name).exists()                          # plan-milestones offers the tidy instead


def test_a_ticket_that_said_no_to_tidy_gets_no_folders(ticket, home):
    (ticket / "CLAUDE.md").write_text("# DEMO-12\n\nLayout: old (code stays in the top folder)\n", encoding="utf-8")
    run(ticket, home)
    assert not (ticket / "script").exists()


def test_no_brain_in_settings_skips_the_brain_folder_with_one_line(ticket, home, capsys):
    (home / "settings.ini").write_text(f"work_repos_folder={ticket.parent}\n", encoding="utf-8")

    assert run(ticket, home) == 0

    assert (ticket / "CLAUDE.md").is_file()
    assert not project(home).exists()
    out = capsys.readouterr().out
    assert [line for line in out.splitlines() if line.startswith("Second brain")] == [ts.NO_BRAIN]


def test_a_brain_with_no_projects_heading_is_said_and_the_files_stay(ticket, home, capsys):
    (brain(home) / sb.INDEX).write_text("# Second brain: index\n", encoding="utf-8")

    assert run(ticket, home) == 0

    assert (ticket / "CLAUDE.md").is_file()
    assert not project(home).exists()
    out = capsys.readouterr().out
    assert "Second brain: no project folder made: index.md has no `## projects` heading" in out


def test_a_missing_ticket_folder_is_a_plain_error_and_nothing_is_made(tmp_path, home, capsys):
    missing = tmp_path / "work_repos" / "DEMO-404"

    assert ts.main([str(missing), "--key", "DEMO-404"], home=home, now=NOW) == 1

    assert not missing.exists()
    err = capsys.readouterr().err
    assert str(missing) in err and "Nothing was made" in err
    assert not project(home, "DEMO-404").exists()


def test_a_locked_repo_file_is_a_plain_error_and_nothing_is_half_written(ticket, home, capsys, monkeypatch):
    """.gitignore can't be written: the CLAUDE.md made a moment ago goes again, and no brain folder is made."""
    before, brain_before = snapshot(ticket), snapshot(brain(home))
    write = ts.write_new

    def locked(path, text):
        if path.name == ".gitignore":
            raise PermissionError(13, "Permission denied", str(path))
        write(path, text)

    monkeypatch.setattr(ts, "write_new", locked)

    assert run(ticket, home) == 1

    assert snapshot(ticket) == before
    assert snapshot(brain(home)) == brain_before
    err = capsys.readouterr().err
    assert ".gitignore" in err and "Nothing was made" in err and "close it" in err.lower()


@pytest.mark.parametrize("key", ["", "DEMO 12", "../x", "DEMO-12|x"])
def test_a_bad_key_is_refused_and_nothing_is_made(ticket, home, capsys, key):
    before = snapshot(ticket)
    assert run(ticket, home, key=key) == 1
    assert snapshot(ticket) == before
    assert "Nothing was made" in capsys.readouterr().err


def load_runner():
    spec = importlib.util.spec_from_file_location("run_ticket_start", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_plugin_runner_hands_the_folder_and_key_to_the_apps_own_python(tmp_path):
    home = tmp_path / "work-assistant"
    (home / ".venv" / "bin").mkdir(parents=True)
    (home / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    runner, seen = load_runner(), []

    code = runner.main(["/x/DEMO-12", "--key", "DEMO-12"], home=home, run=lambda command: seen.append(command) or 0)

    assert code == 0
    assert seen == [[str(home / ".venv" / "bin" / "python"), str(home / "ticket_start.py"), "/x/DEMO-12",
                     "--key", "DEMO-12"]]


def test_the_plugin_runner_without_the_app_folder_says_what_to_do(tmp_path, capsys):
    runner = load_runner()
    assert runner.main(["/x/DEMO-12", "--key", "DEMO-12"], home=None, claude=tmp_path / "claude",
                       plugin_root=tmp_path / "plugin") == 1
    assert "check_setup.py" in capsys.readouterr().err


# ---------- the script layout, at the plan step (M30) ----------

ROOT = Path(__file__).resolve().parent.parent
GLUE = ROOT / "ticket-flow" / "scripts" / "glue.py"


def layout(ticket, home, kind):
    return ts.main([str(ticket), "--layout", kind], home=home, now=NOW)


def test_a_python_layout_makes_src_standalone_tests_pytest_ini_and_job_kit(ticket, home, capsys):
    assert layout(ticket, home, "python") == 0

    script = ticket / "script"
    for name in ("src", "standalone", "tests"):
        assert (script / name).is_dir(), name
    assert not (script / "cold_fusion").exists()
    assert (script / "src" / "job_kit.py").read_bytes() == (ROOT / "tools" / "job_kit.py").read_bytes()
    assert (script / "tests" / "test_job_kit.py").read_bytes() == (ROOT / "tools" / "test_job_kit.py").read_bytes()
    ini = (script / "pytest.ini").read_text(encoding="utf-8")
    assert "[pytest]" in ini and "pythonpath = src" in ini and "testpaths = tests" in ini
    out = capsys.readouterr().out
    assert "script/src/" in out and "script/pytest.ini" in out


def test_a_layout_needs_no_key_and_leaves_the_brain_and_starter_files_alone(ticket, home):
    assert layout(ticket, home, "python") == 0
    assert not (ticket / "CLAUDE.md").exists()
    assert not project(home).exists()


def test_a_cold_fusion_layout_makes_only_the_cold_fusion_folder(ticket, home):
    assert layout(ticket, home, "cold_fusion") == 0
    script = ticket / "script"
    assert sorted(path.name for path in script.iterdir()) == ["cold_fusion"]


def test_a_second_layout_run_makes_nothing_and_never_overwrites(ticket, home, capsys):
    assert layout(ticket, home, "python") == 0
    (ticket / "script" / "pytest.ini").write_text("[pytest]\npythonpath = src\n# mine\n", encoding="utf-8")
    before = snapshot(ticket)
    capsys.readouterr()

    assert layout(ticket, home, "python") == 0

    assert snapshot(ticket) == before
    assert "Nothing to make" in capsys.readouterr().out


@pytest.mark.parametrize("old", ["script/report.py", "CLAUDE.md"])
def test_a_ticket_with_code_straight_in_script_stays_as_it_is(ticket, home, capsys, old):
    """Code straight in script/, or a `Layout: old` ticket: refused in one line, nothing made."""
    (ticket / "script").mkdir()
    (ticket / old).write_text("Layout: old\n" if old == "CLAUDE.md" else "x = 1\n", encoding="utf-8")
    before = snapshot(ticket)

    assert layout(ticket, home, "python") == 1

    assert snapshot(ticket) == before
    err = capsys.readouterr().err
    assert "stays as it is" in err and "Nothing was made" in err


def test_a_layout_for_a_missing_folder_is_a_plain_error(tmp_path, home, capsys):
    assert layout(tmp_path / "NOPE-1", home, "python") == 1
    err = capsys.readouterr().err
    assert "NOPE-1" in err and "Nothing was made" in err


def test_a_locked_file_in_the_layout_takes_back_what_was_made(ticket, home, capsys, monkeypatch):
    before = snapshot(ticket)
    write = ts.write_new

    def locked(path, text):
        if path.name == "pytest.ini":
            raise PermissionError(13, "Permission denied", str(path))
        write(path, text)

    monkeypatch.setattr(ts, "write_new", locked)

    assert layout(ticket, home, "python") == 1

    assert snapshot(ticket) == before
    err = capsys.readouterr().err
    assert "pytest.ini" in err and "Nothing was made" in err


def test_no_key_and_no_layout_is_refused(ticket, home, capsys):
    assert ts.main([str(ticket)], home=home, now=NOW) == 1
    assert "--key" in capsys.readouterr().err


def test_a_python_layout_is_ready_for_the_glue_check(ticket, home, capsys):
    """The made layout + one main.py: --check runs job_kit's tests on src and on the glued file, same count."""
    assert layout(ticket, home, "python") == 0
    (ticket / "script" / "src" / "main.py").write_text(
        'from job_kit import JobKit\n\nkit = JobKit("demo")\n\n\ndef main():\n    kit.log.info("hi")\n\n\n'
        'if __name__ == "__main__":\n    kit.run(main)\n', encoding="utf-8")
    spec = importlib.util.spec_from_file_location("glue", GLUE)
    glue = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(glue)
    capsys.readouterr()

    assert glue.main([str(ticket), "--check"]) == 0

    shown = [line for line in capsys.readouterr().out.splitlines() if line.startswith(("src:", "glued:"))]
    assert len(shown) == 2 and shown[0].split(":")[1] == shown[1].split(":")[1] and "passed" in shown[0]


# ---------- M6b review: an old ticket's own handoff is not hidden behind a starter one ----------

@pytest.mark.parametrize("old", ["handoffs/HANDOFF.md", "tracking_log.md", "Handoffs/handoff.md"])
def test_a_folder_that_holds_an_old_handoff_gets_no_starter_handoff(old, ticket, home, capsys):
    """tools/move_to_brain.py never writes over a brain page: with a starter handoff.md there, the real handoff
    landed in raw/. So the ticket start leaves handoff.md to the move, and says so."""
    (ticket / old).parent.mkdir(exist_ok=True)
    (ticket / old).write_text("# Handoff\n", encoding="utf-8")

    assert run(ticket, home) == 0

    assert sorted(path.name for path in project(home).iterdir()) == ["overview.md"]
    said = capsys.readouterr().out
    assert "Second brain: made projects/DEMO-12/ (overview.md)" in said
    assert f"no starter handoff.md: the folder holds {old}" in said and "tools/move_to_brain.py" in said
    assert (ticket / old).read_text(encoding="utf-8") == "# Handoff\n"        # the old one is not touched
    assert run(ticket, home) == 0                                             # a second run makes none either
    assert not (project(home) / "handoff.md").exists()

