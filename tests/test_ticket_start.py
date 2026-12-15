"""ticket_start.py: the starter files and folders of a ticket folder, and its project page in the brain (M27).

Every test gets a made-up Work Assistant folder (settings.ini with brain_folder=), a starter brain, a made-up
ticket folder and a fixed clock. Made-up names only.
"""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

import project_note as pn
import second_brain as sb
import ticket_start as ts

NOW = datetime(2026, 12, 14, 14, 12, tzinfo=timezone.utc)       # 12/14/2026 09:12 EST
RUNNER = Path(__file__).resolve().parent.parent / "ticket-flow" / "scripts" / "run_ticket_start.py"
FOLDERS = ["script", "queries", "meetings", "drafts", "data"]


@pytest.fixture
def home(tmp_path):
    """A Work Assistant folder whose settings.ini names a starter brain next to it."""
    folder = tmp_path / "work-assistant"
    folder.mkdir()
    sb.make_starter(tmp_path / "brain")
    (folder / "settings.ini").write_text(f"projects_folder={tmp_path}\nbrain_folder={tmp_path / 'brain'}\n",
                                         encoding="utf-8")
    return folder


@pytest.fixture
def ticket(tmp_path):
    """A ticket folder as + New project leaves it: a title line and the pasted ticket."""
    folder = tmp_path / "work_repos" / "DEMO-12"
    folder.mkdir(parents=True)
    (folder / "requirements.md").write_text(
        f"# DEMO-12\n\n{pn.TICKET_HEADING}\nCreated by: Sam Example\n\nList the old files in one folder.\n",
        encoding="utf-8")
    return folder


def brain(home):
    return home.parent / "brain"


def run(ticket, home, key="DEMO-12"):
    return ts.main([str(ticket), "--key", key], home=home, now=NOW)


def snapshot(folder):
    """Every file and folder under folder, with each file's bytes, to show what was (not) written."""
    return {path.relative_to(folder).as_posix(): (path.read_bytes() if path.is_file() else None)
            for path in sorted(folder.rglob("*"))}


def test_a_new_ticket_gets_the_three_starter_files_and_the_five_folders(ticket, home, capsys):
    assert run(ticket, home) == 0

    claude = (ticket / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.startswith("# DEMO-12\n")
    assert "\nGit: main, no push\n" in claude                      # the line the git guard reads (P4 L103)
    assert "`../GLOSSARY.md`" in claude                            # the one glossary above the repos
    handoff = (ticket / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8")
    assert handoff.startswith("# HANDOFF: DEMO-12\nWritten 12/14/2026 09:12 EST.")
    assert "2026-12-14 — folder set up, ticket read" in handoff
    assert "<" not in claude + handoff                              # every <...> part is filled in
    assert "meetings/" in (ticket / ".gitignore").read_text(encoding="utf-8").splitlines()
    for name in FOLDERS:
        assert (ticket / name).is_dir()
    out = capsys.readouterr().out
    assert "Made CLAUDE.md" in out and "Made handoffs/HANDOFF.md" in out and "Made the folder script/" in out


def test_the_starter_files_come_from_the_shapes_in_starter_files_md(ticket, home):
    """One copy of each shape: the skill's side file. A change there is what the script writes."""
    shapes = ts.shapes()
    assert set(shapes) == {"CLAUDE.md", "handoffs/HANDOFF.md", ".gitignore"}
    run(ticket, home)
    assert (ticket / ".gitignore").read_text(encoding="utf-8") == shapes[".gitignore"]
    assert (ticket / "CLAUDE.md").read_text(encoding="utf-8") == shapes["CLAUDE.md"].replace("<TICKET-KEY>", "DEMO-12")


def test_a_starter_file_that_is_there_is_never_overwritten(ticket, home):
    (ticket / "CLAUDE.md").write_text("# my own notes\n", encoding="utf-8")
    (ticket / ".gitignore").write_text("*.csv\n", encoding="utf-8")

    assert run(ticket, home) == 0

    assert (ticket / "CLAUDE.md").read_text(encoding="utf-8") == "# my own notes\n"
    assert (ticket / ".gitignore").read_text(encoding="utf-8") == "*.csv\n"
    assert (ticket / "handoffs" / "HANDOFF.md").is_file()           # the missing one is still made


def test_a_second_run_makes_nothing(ticket, home, capsys):
    run(ticket, home)
    before, brain_before = snapshot(ticket), snapshot(brain(home))
    capsys.readouterr()

    assert run(ticket, home) == 0

    assert snapshot(ticket) == before
    assert snapshot(brain(home)) == brain_before
    assert capsys.readouterr().out.strip() == ts.NOTHING_TO_MAKE


@pytest.mark.parametrize("old", ["report.py", "lookup.sql", "try.ipynb", "tests/test_report.py"])
def test_an_old_ticket_with_code_in_its_top_folder_gets_no_folders(ticket, home, old):
    (ticket / old).parent.mkdir(exist_ok=True)
    (ticket / old).write_text("x = 1\n", encoding="utf-8")

    assert run(ticket, home) == 0

    assert (ticket / "CLAUDE.md").is_file()                         # the notes still come
    for name in FOLDERS:
        assert not (ticket / name).exists()                          # plan-milestones offers the tidy instead


def test_a_ticket_that_said_no_to_tidy_gets_no_folders(ticket, home):
    (ticket / "CLAUDE.md").write_text("# DEMO-12\n\nLayout: old (code stays in the top folder)\n", encoding="utf-8")
    run(ticket, home)
    assert not (ticket / "script").exists()


def test_the_project_page_goes_into_the_brain_through_brain_save(ticket, home, capsys):
    assert run(ticket, home) == 0

    page = brain(home) / "projects" / "demo-12.md"
    lines = page.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# DEMO-12"
    assert f"- 12/14/2026 09:12 EST: where it is: {ticket}" in lines           # dated fact lines (SH L45-47)
    assert "- 12/14/2026 09:12 EST: what it is for: List the old files in one folder." in lines
    index = (brain(home) / sb.INDEX).read_text(encoding="utf-8")
    assert "- [DEMO-12](projects/demo-12.md): List the old files in one folder." in index
    assert "saved" in (brain(home) / "usage.log").read_text(encoding="utf-8")     # brain_save's own log line
    assert "Saved: the new page DEMO-12, in projects/demo-12.md." in capsys.readouterr().out


def test_a_page_that_is_there_is_left_alone(ticket, home):
    run(ticket, home)
    page = brain(home) / "projects" / "demo-12.md"
    before = page.read_bytes()
    (ticket / "CLAUDE.md").unlink()                                  # something else is still made...

    assert run(ticket, home) == 0

    assert page.read_bytes() == before                               # ...but the page is not touched


def test_no_brain_in_settings_skips_the_page_with_one_line(ticket, home, capsys):
    (home / "settings.ini").write_text(f"projects_folder={home.parent}\n", encoding="utf-8")

    assert run(ticket, home) == 0

    assert (ticket / "CLAUDE.md").is_file()
    assert not (brain(home) / "projects" / "demo-12.md").exists()
    out = capsys.readouterr().out
    assert [line for line in out.splitlines() if line.startswith("Second brain")] == [ts.NO_BRAIN]


def test_a_refused_brain_save_is_said_and_the_files_stay(ticket, home, capsys):
    (brain(home) / sb.INDEX).write_text("# Second brain: index\n", encoding="utf-8")   # no projects category

    assert run(ticket, home) == 0

    assert (ticket / "CLAUDE.md").is_file()
    out = capsys.readouterr().out
    assert "Second brain: no project page made: Nothing was saved: there is no category projects" in out


def test_a_missing_ticket_folder_is_a_plain_error_and_nothing_is_made(tmp_path, home, capsys):
    missing = tmp_path / "work_repos" / "DEMO-404"

    assert ts.main([str(missing), "--key", "DEMO-404"], home=home, now=NOW) == 1

    assert not missing.exists()
    err = capsys.readouterr().err
    assert str(missing) in err and "Nothing was made" in err
    assert not (brain(home) / "projects" / "demo-404.md").exists()


def test_a_locked_file_is_a_plain_error_and_nothing_is_half_written(ticket, home, capsys, monkeypatch):
    """HANDOFF.md can't be written: the CLAUDE.md made a moment ago goes again, and no brain page is made."""
    before = snapshot(ticket)
    write = ts.write_new

    def locked(path, text):
        if path.name == "HANDOFF.md":
            raise PermissionError(13, "Permission denied", str(path))
        write(path, text)

    monkeypatch.setattr(ts, "write_new", locked)

    assert run(ticket, home) == 1

    assert snapshot(ticket) == before
    assert not (brain(home) / "projects" / "demo-12.md").exists()
    err = capsys.readouterr().err
    assert "HANDOFF.md" in err and "Nothing was made" in err and "close it" in err.lower()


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
    assert not (ticket / "CLAUDE.md").exists() and not (ticket / "handoffs").exists()
    assert not (brain(home) / "projects" / "demo-12.md").exists()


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
