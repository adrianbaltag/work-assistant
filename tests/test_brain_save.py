"""brain_save.py: the one script that writes to the second brain (milestone 7a).

Every test gets a made-up Work Assistant folder (settings.ini with brain_folder=), a starter brain and a fixed
clock, and passes them to main(). Made-up names only.
"""
import importlib.util
import os
import stat
from datetime import datetime, timezone
from pathlib import Path

import pytest

import second_brain as sb

SCRIPT = Path(__file__).resolve().parent.parent / "ticket-flow" / "scripts" / "brain_save.py"
NOW = datetime(2026, 12, 14, 14, 12, tzinfo=timezone.utc)       # 12/14/2026 09:12 EST
STAMP = "12/14/2026 09:12 EST"
LATER = datetime(2026, 12, 20, 15, 30, tzinfo=timezone.utc)     # 12/20/2026 10:30 EST
LATER_STAMP = "12/20/2026 10:30 EST"


def load():
    """Import brain_save.py from its file (Claude runs it as a script, it is not on the import path)."""
    spec = importlib.util.spec_from_file_location("brain_save", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


brain_save = load()


@pytest.fixture
def home(tmp_path):
    """A Work Assistant folder whose settings.ini names a starter brain next to it."""
    folder = tmp_path / "work-assistant"
    folder.mkdir()
    brain = tmp_path / "brain"
    sb.make_starter(brain)
    (folder / "settings.ini").write_text(f"projects_folder={tmp_path}\nbrain_folder={brain}\n", encoding="utf-8")
    return folder


def brain_of(home):
    return home.parent / "brain"


def run(home, *argv, now=NOW):
    return brain_save.main(list(argv), home=home, now=now, claude=home.parent / "claude")


def snapshot(folder):
    """Every file under the folder and its bytes, to show nothing was written."""
    return {path.relative_to(folder).as_posix(): path.read_bytes()
            for path in sorted(folder.rglob("*")) if path.is_file()}


def make_page(home, capsys, page="servers/report-server", title="Report server", line="what is on it."):
    assert run(home, "new-page", page, title, line) == 0
    capsys.readouterr()


def page_lines(home, page="servers/report-server"):
    return (brain_of(home) / f"{page}.md").read_text(encoding="utf-8").splitlines()


def index_text(home):
    return (brain_of(home) / sb.INDEX).read_text(encoding="utf-8")


def refused(capsys, code):
    """The refusal shape: exit 1, nothing on stdout, one sentence on stderr. Returns that sentence."""
    out, err = capsys.readouterr()
    assert code == 1
    assert out == ""
    assert len(err.strip().splitlines()) == 1
    return err.strip()


# ---------- new-page ----------

def test_new_page_makes_the_page_and_its_index_line(home, capsys):
    code = run(home, "new-page", "servers/report-server", "Report server", "what is on it, folder by folder.",
               "--names", "rs|reports box")
    out, err = capsys.readouterr()
    assert code == 0
    assert err == ""
    assert out.splitlines()[0] == "Saved: the new page Report server, in servers/report-server.md."
    assert page_lines(home) == ["# Report server"]
    assert ("- [Report server | rs | reports box](servers/report-server.md): what is on it, folder by folder."
            in index_text(home).splitlines())
    assert sb.check_index(brain_of(home)) == []


def test_new_page_line_goes_under_its_own_heading(home, capsys):
    make_page(home, capsys)
    make_page(home, capsys, page="servers/build-box", title="Build box", line="where builds run.")
    make_page(home, capsys, page="people/lead", title="The lead", line="who owns the reports.")
    index = sb.read_index(brain_of(home))
    assert [p["link"] for p in index["categories"]["servers"]["pages"]] == [
        "servers/report-server.md", "servers/build-box.md"]
    assert [p["link"] for p in index["categories"]["people"]["pages"]] == ["people/lead.md"]
    assert sb.check_index(brain_of(home)) == []


def test_new_page_already_there_is_refused(home, capsys):
    make_page(home, capsys)
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "new-page", "servers/report-server", "Again", "again."))
    assert "already" in message
    assert snapshot(brain_of(home)) == before


def test_new_page_in_a_missing_category_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "new-page", "routers/edge-one", "Edge one", "an edge router."))
    assert "new-category" in message
    assert snapshot(brain_of(home)) == before


@pytest.mark.parametrize("page", ["report-server", "servers/../x", "a/b/c", "servers/bad name"])
def test_new_page_with_a_bad_page_name_is_refused(home, capsys, page):
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "new-page", page, "Title", "line."))
    assert snapshot(brain_of(home)) == before


def test_new_page_with_a_backslash_works_like_windows(home, capsys):
    assert run(home, "new-page", "servers\\report-server", "Report server", "what is on it.") == 0
    assert (brain_of(home) / "servers" / "report-server.md").is_file()


def test_new_page_title_with_a_bracket_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "new-page", "servers/x", "Report ] server", "line."))
    assert snapshot(brain_of(home)) == before


# ---------- add ----------

def test_add_appends_one_stamped_line(home, capsys):
    make_page(home, capsys)
    code = run(home, "add", "servers/report-server", "the config files are in folder X.")
    out, err = capsys.readouterr()
    assert code == 0
    assert err == ""
    assert out.splitlines()[0] == "Saved: one fact, in servers/report-server.md."
    assert page_lines(home) == ["# Report server", f"- {STAMP}: the config files are in folder X."]


def test_add_under_a_section_makes_it_and_keeps_its_lines_together(home, capsys):
    """M24 (GOAL L90): a library note keeps its sections, written through this script: --under puts the fact last
    in that ## section, and makes the section at the end of the page when it is not there yet."""
    make_page(home, capsys, page="libraries/ruamel-yaml", title="ruamel-yaml")
    assert run(home, "add", "libraries/ruamel-yaml", "Version 0.18, read for DEMO-3", "--under", "Answer") == 0
    assert run(home, "add", "libraries/ruamel-yaml", "a fact (link one)", "--under", "Key facts") == 0
    assert run(home, "add", "libraries/ruamel-yaml", "the answer line", "--under", "Answer") == 0
    assert run(home, "add", "libraries/ruamel-yaml", "a second fact (link two)", "--under", "Key facts") == 0
    assert page_lines(home, "libraries/ruamel-yaml") == [
        "# ruamel-yaml", "", "## Answer", f"- {STAMP}: Version 0.18, read for DEMO-3", f"- {STAMP}: the answer line",
        "", "## Key facts", f"- {STAMP}: a fact (link one)", f"- {STAMP}: a second fact (link two)"]


def test_add_under_with_replaces_marks_the_old_line_and_adds_in_the_section(home, capsys):
    make_page(home, capsys, page="libraries/ruamel-yaml", title="ruamel-yaml")
    run(home, "add", "libraries/ruamel-yaml", "old fact", "--under", "Key facts")
    run(home, "add", "libraries/ruamel-yaml", "a gotcha", "--under", "Gotchas")
    assert run(home, "add", "libraries/ruamel-yaml", "new fact", "--under", "Key facts", "--replaces",
               f"{STAMP}: old fact", now=LATER) == 0
    assert page_lines(home, "libraries/ruamel-yaml") == [
        "# ruamel-yaml", "", "## Key facts", f"- {STAMP}: old fact (replaced {LATER_STAMP})",
        f"- {LATER_STAMP}: new fact", "", "## Gotchas", f"- {STAMP}: a gotcha"]


def test_add_under_a_bad_section_name_is_refused(home, capsys):
    make_page(home, capsys)
    why = refused(capsys, run(home, "add", "servers/report-server", "a fact.", "--under", "## Two\nlines"))
    assert "section" in why


def test_add_accepts_the_page_with_md(home, capsys):
    make_page(home, capsys)
    assert run(home, "add", "servers/report-server.md", "a fact.") == 0
    assert page_lines(home)[-1] == f"- {STAMP}: a fact."


def test_add_from_code_saves_the_full_path(home, capsys, tmp_path, monkeypatch):
    """Milestone 7b: the hook later checks this file, from any folder, so a short path is made full."""
    monkeypatch.chdir(tmp_path)
    make_page(home, capsys)
    assert run(home, "add", "servers/report-server", "logs go to app.log.", "--from-code", "tools/job.py") == 0
    full = (tmp_path / "tools" / "job.py").resolve()
    assert page_lines(home)[-1] == f"- {STAMP}, read from the code ({full}): logs go to app.log."


def test_add_from_code_keeps_a_full_path(home, capsys, tmp_path):
    make_page(home, capsys)
    full = (tmp_path / "job.py").resolve()
    assert run(home, "add", "servers/report-server", "a fact.", "--from-code", str(full)) == 0
    assert page_lines(home)[-1] == f"- {STAMP}, read from the code ({full}): a fact."


def test_add_replaces_keeps_the_old_line_and_marks_it(home, capsys):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "the files are in folder X.")
    run(home, "add", "servers/report-server", "it runs at night.")
    old = f"- {STAMP}: the files are in folder X."
    capsys.readouterr()
    code = run(home, "add", "servers/report-server", "the files moved to folder Y.", "--replaces", old, now=LATER)
    assert code == 0
    assert page_lines(home) == [
        "# Report server",
        f"{old} (replaced {LATER_STAMP})",
        f"- {STAMP}: it runs at night.",
        f"- {LATER_STAMP}: the files moved to folder Y.",
    ]


def test_add_replaces_without_the_dash(home, capsys):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "old fact.")
    assert run(home, "add", "servers/report-server", "new fact.", "--replaces", f"{STAMP}: old fact.",
               now=LATER) == 0
    assert page_lines(home)[1] == f"- {STAMP}: old fact. (replaced {LATER_STAMP})"


def old_skill_line(home, line):
    """A line the old skill wrote with the Write tool: double quotes and all."""
    page = brain_of(home) / "servers" / "report-server.md"
    page.write_text(page.read_text(encoding="utf-8") + line + "\n", encoding="utf-8")


def test_add_replaces_finds_a_double_quoted_line_given_with_single_quotes(home, capsys):
    """M8 review: the skill writes a quote inside a fact as ', but older lines hold "."""
    make_page(home, capsys)
    old = '- 2026-12-06, from a chat message (ticket DEMO-12): "the config files are in folder X".'
    old_skill_line(home, old)
    given = old.replace('"', "'")
    assert run(home, "add", "servers/report-server", "moved to folder Y.", "--replaces", given, now=LATER) == 0
    assert page_lines(home)[1] == f"{old} (replaced {LATER_STAMP})"          # the page keeps its own quotes


def test_add_replaces_two_lines_that_differ_only_in_quotes_is_refused(home, capsys):
    make_page(home, capsys)
    old_skill_line(home, '- 2026-12-06: "folder X".')
    old_skill_line(home, "- 2026-12-06: 'folder X'.")
    capsys.readouterr()
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "add", "servers/report-server", "new.", "--replaces", "- 2026-12-06: 'folder X'."))
    assert "more than one line" in message
    assert snapshot(brain_of(home)) == before


def test_add_replaces_a_line_not_there_is_refused(home, capsys):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "old fact.")
    capsys.readouterr()
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "add", "servers/report-server", "new.", "--replaces", "- no such line"))
    assert "copy the old line" in message
    assert snapshot(brain_of(home)) == before


def test_add_replaces_a_line_already_replaced_is_refused(home, capsys):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "old fact.")
    old = f"- {STAMP}: old fact."
    run(home, "add", "servers/report-server", "new fact.", "--replaces", old, now=LATER)
    capsys.readouterr()
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "add", "servers/report-server", "newer.", "--replaces", f"{old} (replaced {LATER_STAMP})"))
    assert snapshot(brain_of(home)) == before


def test_add_to_a_missing_page_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "add", "servers/no-such-page", "a fact."))
    assert "new-page" in message
    assert snapshot(brain_of(home)) == before


def test_add_two_lines_in_one_fact_is_refused(home, capsys):
    make_page(home, capsys)
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "add", "servers/report-server", "one\ntwo"))
    assert snapshot(brain_of(home)) == before


# ---------- secrets ----------

SECRET = "password: Summer2026!"


@pytest.mark.parametrize("argv", [
    ("add", "servers/report-server", f"the login is {SECRET}"),
    ("add", "servers/report-server", "a fact.", "--from-code", f"x.py {SECRET}"),
    ("new-page", "servers/other", "Other", f"its {SECRET}"),
    ("new-page", "servers/other", "Other", "a line.", "--names", f"a|{SECRET}"),
    ("new-category", "routers", f"edge routers, {SECRET}"),
    ("add-name", "servers/report-server", "xoxb-1234567890-abcdefghij"),
])
def test_a_secret_is_refused_and_nothing_written(home, capsys, argv):
    make_page(home, capsys)
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, *argv))
    assert "secret" in message or "password" in message or "token" in message
    assert "Summer2026" not in message and "xoxb" not in message      # never repeat the secret
    assert snapshot(brain_of(home)) == before


# ---------- new-category ----------

def test_new_category_makes_folder_heading_and_holds(home, capsys):
    code = run(home, "new-category", "routers", "the edge routers: model and where each one is.")
    out, err = capsys.readouterr()
    assert code == 0
    assert err == ""
    assert out.splitlines()[0] == "Saved: the new category routers, in index.md."
    assert (brain_of(home) / "routers").is_dir()
    lines = index_text(home).splitlines()
    assert lines[-2:] == ["## routers", "Holds: the edge routers: model and where each one is."]
    assert sb.check_index(brain_of(home)) == []
    assert run(home, "new-page", "routers/edge-one", "Edge one", "the first edge router.") == 0


def test_new_category_already_there_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "new-category", "Servers", "again."))
    assert "already" in message
    assert snapshot(brain_of(home)) == before


def test_new_category_bad_name_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "new-category", "bad/name", "x."))
    assert snapshot(brain_of(home)) == before


# ---------- add-name ----------

def test_add_name_adds_one_name_in_the_brackets(home, capsys):
    run(home, "new-page", "servers/report-server", "Report server", "what is on it.", "--names", "rs")
    capsys.readouterr()
    code = run(home, "add-name", "servers/report-server", "reports box")
    out, _ = capsys.readouterr()
    assert code == 0
    assert out.splitlines()[0] == "Saved: the name reports box, in index.md for servers/report-server.md."
    assert "- [Report server | rs | reports box](servers/report-server.md): what is on it." in index_text(home)
    assert sb.check_index(brain_of(home)) == []


def test_add_name_to_a_page_with_no_names_yet(home, capsys):
    make_page(home, capsys)
    assert run(home, "add-name", "servers/report-server", "rs") == 0
    assert "- [Report server | rs](servers/report-server.md): what is on it." in index_text(home)


def test_add_name_already_there_is_refused(home, capsys):
    run(home, "new-page", "servers/report-server", "Report server", "what is on it.", "--names", "rs")
    capsys.readouterr()
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "add-name", "servers/report-server", "RS"))
    assert "already" in message
    assert snapshot(brain_of(home)) == before


def test_add_name_to_a_page_with_no_index_line_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "add-name", "servers/no-such-page", "x"))
    assert snapshot(brain_of(home)) == before


# ---------- the usage log and the index check ----------

def test_each_save_adds_a_usage_line(home, capsys):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "a fact.")
    run(home, "add-name", "servers/report-server", "rs")
    run(home, "new-category", "routers", "edge routers.")
    log = (brain_of(home) / sb.USAGE_LOG).read_text(encoding="utf-8").splitlines()
    assert log == [f"{STAMP}  saved  servers/report-server.md"] * 3 + [f"{STAMP}  saved  routers/"]


def test_a_refusal_adds_no_usage_line(home, capsys):
    refused(capsys, run(home, "add", "servers/none", "a fact."))
    assert not (brain_of(home) / sb.USAGE_LOG).exists()


def test_index_problems_are_shown_after_a_save(home, capsys):
    (brain_of(home) / "loose.md").write_text("# Loose\n", encoding="utf-8")
    code = run(home, "new-category", "routers", "edge routers.")
    out, _ = capsys.readouterr()
    assert code == 0
    assert "loose.md sits loose" in out


# ---------- settings.ini and the brain folder ----------

def test_settings_ini_missing_is_refused(home, capsys):
    (home / "settings.ini").unlink()
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "new-category", "routers", "edge routers."))
    assert "settings.ini" in message
    assert snapshot(brain_of(home)) == before


def test_no_brain_folder_line_is_refused(home, capsys):
    (home / "settings.ini").write_text("projects_folder=x\n", encoding="utf-8")
    message = refused(capsys, run(home, "new-category", "routers", "edge routers."))
    assert "brain_folder=" in message


def test_brain_folder_missing_is_refused(home, capsys, tmp_path):
    (home / "settings.ini").write_text(f"brain_folder={tmp_path / 'not-yet'}\n", encoding="utf-8")
    message = refused(capsys, run(home, "new-category", "routers", "edge routers."))
    assert "not there" in message
    assert not (tmp_path / "not-yet").exists()


def test_brain_index_missing_is_refused(home, capsys):
    (brain_of(home) / sb.INDEX).unlink()
    refused(capsys, run(home, "new-category", "routers", "edge routers."))
    assert not (brain_of(home) / "routers").exists()


def test_work_assistant_folder_not_found_is_refused(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(brain_save.run_hook, "find_home", lambda *_args: None)
    code = brain_save.main(["new-category", "routers", "x."], claude=tmp_path / "claude")
    message = refused(capsys, code)
    assert "check_setup.py" in message


def test_the_folder_is_found_like_the_hooks_find_it(home, capsys, monkeypatch):
    found = []
    monkeypatch.setattr(brain_save.run_hook, "find_home", lambda root, claude: found.append(claude) or home)
    assert brain_save.main(["new-category", "routers", "x."], now=NOW, claude=home.parent / "claude") == 0
    assert found == [home.parent / "claude"]


@pytest.mark.parametrize("argv", [[], ["fly"], ["add", "servers/x"], ["new-category", "x"],
                                  ["add", "servers/x", "fact", "--colour", "red"]])
def test_wrong_words_are_refused(home, capsys, argv):
    before = snapshot(brain_of(home))
    refused(capsys, run(home, *argv))
    assert snapshot(brain_of(home)) == before


# ---------- a locked file: nothing half-written ----------

def lock(path):
    path.chmod(stat.S_IREAD)


@pytest.fixture
def unlock():
    locked = []
    yield locked
    for path in locked:
        path.chmod(stat.S_IREAD | stat.S_IWRITE | (stat.S_IEXEC if path.is_dir() else 0))


needs_locks = pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes any file")


@needs_locks
def test_add_to_a_locked_page_writes_nothing(home, capsys, unlock):
    make_page(home, capsys)
    page = brain_of(home) / "servers" / "report-server.md"
    lock(page)
    unlock.append(page)
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "add", "servers/report-server", "a fact."))
    assert "close" in message
    assert snapshot(brain_of(home)) == before


@needs_locks
def test_new_page_with_a_locked_index_leaves_no_page(home, capsys, unlock):
    index = brain_of(home) / sb.INDEX
    lock(index)
    unlock.append(index)
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "new-page", "servers/report-server", "Report server", "what is on it."))
    assert snapshot(brain_of(home)) == before
    assert not (brain_of(home) / "servers" / "report-server.md").exists()


@needs_locks
def test_new_category_with_a_locked_index_leaves_no_folder(home, capsys, unlock):
    index = brain_of(home) / sb.INDEX
    lock(index)
    unlock.append(index)
    refused(capsys, run(home, "new-category", "routers", "edge routers."))
    assert not (brain_of(home) / "routers").exists()


@needs_locks
def test_add_name_with_a_locked_index_writes_nothing(home, capsys, unlock):
    make_page(home, capsys)
    index = brain_of(home) / sb.INDEX
    lock(index)
    unlock.append(index)
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "add-name", "servers/report-server", "rs"))
    assert snapshot(brain_of(home)) == before


# ---------- the clock-change Sundays (New York time) ----------

@pytest.mark.parametrize("now, label", [
    (datetime(2026, 3, 8, 6, 59, tzinfo=timezone.utc), "03/08/2026 01:59 EST"),    # a minute before spring forward
    (datetime(2026, 3, 8, 7, 0, tzinfo=timezone.utc), "03/08/2026 03:00 EDT"),     # 02:00 EST is 03:00 EDT
    (datetime(2026, 11, 1, 5, 59, tzinfo=timezone.utc), "11/01/2026 01:59 EDT"),   # the first 01:59
    (datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc), "11/01/2026 01:00 EST"),    # 02:00 EDT is 01:00 EST
])
def test_the_line_has_new_york_time_on_clock_change_sundays(home, capsys, now, label):
    make_page(home, capsys)
    assert run(home, "add", "servers/report-server", "a fact.", now=now) == 0
    assert page_lines(home)[-1] == f"- {label}: a fact."
    assert (brain_of(home) / sb.USAGE_LOG).read_text(encoding="utf-8").splitlines()[-1].startswith(label)


def test_new_page_whose_index_swap_fails_takes_the_page_back(home, capsys, monkeypatch):
    """The index can be opened but the swap fails (Windows: another program holds it): the new page goes too."""
    def swap_fails(path, text):
        raise PermissionError(13, "The process cannot access the file")
    monkeypatch.setattr(brain_save, "write_whole", swap_fails)
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "new-page", "servers/report-server", "Report server", "what is on it."))
    assert snapshot(brain_of(home)) == before


def test_new_category_whose_index_swap_fails_takes_the_folder_back(home, capsys, monkeypatch):
    def swap_fails(path, text):
        raise PermissionError(13, "The process cannot access the file")
    monkeypatch.setattr(brain_save, "write_whole", swap_fails)
    refused(capsys, run(home, "new-category", "routers", "edge routers."))
    assert not (brain_of(home) / "routers").exists()


def test_a_failed_swap_leaves_no_side_file(home, capsys, monkeypatch):
    make_page(home, capsys)
    before = snapshot(brain_of(home))
    def replace_fails(src, dst):
        raise PermissionError(13, "The process cannot access the file")
    monkeypatch.setattr(brain_save.os, "replace", replace_fails)
    refused(capsys, run(home, "add", "servers/report-server", "a fact."))
    assert snapshot(brain_of(home)) == before


# ---------- review round 1 ----------

TOKEN_NAME = "xoxb-1234567890-abcdefghij"     # made up, shaped like a Slack token


def test_a_token_as_a_page_name_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "new-page", f"servers/{TOKEN_NAME}", "Report server", "what is on it."))
    assert "token" in message and "xoxb" not in message
    assert snapshot(brain_of(home)) == before


def test_a_secret_in_a_bad_page_name_never_reaches_the_log(home, capsys, caplog):
    caplog.set_level("DEBUG")
    refused(capsys, run(home, "add", "servers/x password=Summer2026!", "a fact."))
    assert "Summer2026" not in caplog.text


def test_a_command_not_understood_is_logged(home, capsys, caplog):
    caplog.set_level("WARNING")
    message = refused(capsys, run(home, "fly-away", "servers/x"))
    assert "not understood" in message
    assert "not understood" in caplog.text


def test_an_unexpected_error_is_one_plain_sentence_and_logged(home, capsys, caplog, monkeypatch):
    def broken(*args):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setitem(brain_save.ACTIONS, "add", broken)
    caplog.set_level("WARNING")
    message = refused(capsys, run(home, "add", "servers/report-server", "a fact."))
    assert message.startswith("Nothing was saved:") and "Traceback" not in message
    assert "Permission denied" in caplog.text


def test_log_to_file_writes_warnings_to_the_state_log(tmp_path):
    root = __import__("logging").getLogger()
    before = list(root.handlers)
    try:
        brain_save.log_to_file(tmp_path / "claude")
        brain_save.log.warning("a made-up warning")
        for handler in root.handlers:
            handler.flush()
        assert "a made-up warning" in (tmp_path / "claude" / "state" / brain_save.LOG_NAME).read_text(encoding="utf-8")
    finally:
        for handler in [h for h in root.handlers if h not in before]:
            handler.close()
            root.removeHandler(handler)


def test_log_to_file_with_no_state_folder_still_works(tmp_path):
    root = __import__("logging").getLogger()
    before = list(root.handlers)
    blocker = tmp_path / "claude"
    blocker.write_text("a file where the folder should be", encoding="utf-8")   # mkdir fails: OSError
    try:
        brain_save.log_to_file(blocker)
        brain_save.log.warning("goes nowhere")
    finally:
        for handler in [h for h in root.handlers if h not in before]:
            handler.close()
            root.removeHandler(handler)


# ---------- remove (M9 review: a note the user takes back) ----------

def test_remove_marks_the_line_and_keeps_it(home, capsys):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "the files are in folder X.")
    run(home, "add", "servers/report-server", "it runs at night.")
    capsys.readouterr()
    code = run(home, "remove", "servers/report-server", f"- {STAMP}: the files are in folder X.", now=LATER)
    out, _ = capsys.readouterr()
    assert code == 0 and out.startswith("Saved: ")
    assert page_lines(home) == [
        "# Report server",
        f"- {STAMP}: the files are in folder X. (removed {LATER_STAMP})",
        f"- {STAMP}: it runs at night.",
    ]
    log = (brain_of(home) / sb.USAGE_LOG).read_text(encoding="utf-8").splitlines()
    assert log[-1] == f"{LATER_STAMP}  removed  servers/report-server.md"


def test_remove_finds_a_double_quoted_line_given_with_single_quotes(home, capsys):
    make_page(home, capsys)
    old = '- 2026-12-06: "folder X".'
    old_skill_line(home, old)
    assert run(home, "remove", "servers/report-server", old.replace('"', "'"), now=LATER) == 0
    assert page_lines(home)[1] == f"{old} (removed {LATER_STAMP})"


def test_remove_a_line_not_there_is_refused(home, capsys):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "a fact.")
    capsys.readouterr()
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "remove", "servers/report-server", "- no such line"))
    assert "no line" in message and "copy the old line" in message
    assert snapshot(brain_of(home)) == before


def test_remove_two_matching_lines_is_refused(home, capsys):
    make_page(home, capsys)
    old_skill_line(home, '- 2026-12-06: "folder X".')
    old_skill_line(home, "- 2026-12-06: 'folder X'.")
    capsys.readouterr()
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "remove", "servers/report-server", "- 2026-12-06: 'folder X'."))
    assert "more than one line" in message
    assert snapshot(brain_of(home)) == before


def test_remove_a_line_already_removed_is_refused(home, capsys):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "a fact.")
    run(home, "remove", "servers/report-server", f"- {STAMP}: a fact.", now=LATER)
    capsys.readouterr()
    before = snapshot(brain_of(home))
    refused(capsys, run(home, "remove", "servers/report-server", f"- {STAMP}: a fact. (removed {LATER_STAMP})"))
    refused(capsys, run(home, "add", "servers/report-server", "new.", "--replaces",
                        f"- {STAMP}: a fact. (removed {LATER_STAMP})"))
    assert snapshot(brain_of(home)) == before


def test_remove_from_a_missing_page_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "remove", "servers/no-such-page", "- a line"))
    assert "is not there" in message
    assert snapshot(brain_of(home)) == before


def test_remove_with_the_brain_folder_missing_is_refused(home, capsys, tmp_path):
    (home / "settings.ini").write_text(f"brain_folder={tmp_path / 'not-yet'}\n", encoding="utf-8")
    message = refused(capsys, run(home, "remove", "servers/report-server", "- a line"))
    assert "not there" in message
    assert not (tmp_path / "not-yet").exists()


@needs_locks
def test_remove_on_a_locked_page_writes_nothing(home, capsys, unlock):
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "a fact.")
    capsys.readouterr()
    page = brain_of(home) / "servers" / "report-server.md"
    lock(page)
    unlock.append(page)
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "remove", "servers/report-server", f"- {STAMP}: a fact."))
    assert "close" in message
    assert snapshot(brain_of(home)) == before


def test_the_script_has_no_mark_pattern_of_its_own():
    """One pattern: brain_save.py uses second_brain.MARKED, the one session start drops lines by."""
    assert not hasattr(brain_save, "MARKED") and not hasattr(brain_save, "REPLACED")
    assert not hasattr(sb, "REPLACED_END")


@pytest.mark.parametrize("action", ["remove", "replace"])
def test_a_fact_ending_in_plain_brackets_can_be_removed_or_replaced(home, capsys, action):
    """M9 review round 2: "(removed in v3)" is part of the fact, not the script's mark."""
    make_page(home, capsys)
    run(home, "add", "servers/report-server", "the --fast flag (removed in v3)")
    old = f"- {STAMP}: the --fast flag (removed in v3)"
    argv = (["remove", "servers/report-server", old] if action == "remove"
            else ["add", "servers/report-server", "new.", "--replaces", old])
    assert run(home, *argv, now=LATER) == 0
    assert page_lines(home)[1].startswith(f"{old} (")


# ---------- milestone 21: a retro_issues page named by the clock (retro-NOW) ----------
# The retro at work saves one file per retro; Claude never types a stamp (SH L670-673, L901-916).

SUMMER = datetime(2026, 7, 3, 18, 5, tzinfo=timezone.utc)       # 07/03/2026 14:05 EDT


def test_file_stamp_is_the_new_york_stamp_without_slash_or_colon():
    assert sb.file_stamp(NOW) == "12-14-2026_0912_EST"
    assert sb.file_stamp(SUMMER) == "07-03-2026_1405_EDT"
    for moment in (NOW, SUMMER, LATER):
        assert "/" not in sb.file_stamp(moment) and ":" not in sb.file_stamp(moment)


def test_new_page_retro_now_gets_the_stamp(home, capsys):
    code = run(home, "new-page", "retro_issues/retro-NOW", "Retro of the report job", "what the retro found.")
    out, err = capsys.readouterr()
    assert code == 0, err
    page = brain_of(home) / "retro_issues" / "retro-12-14-2026_0912_EST.md"
    assert page.read_text(encoding="utf-8") == "# Retro of the report job\n"
    assert out.splitlines()[0] == ("Saved: the new page Retro of the report job, in "
                                   "retro_issues/retro-12-14-2026_0912_EST.md.")
    assert ("- [Retro of the report job](retro_issues/retro-12-14-2026_0912_EST.md): what the retro found."
            in index_text(home).splitlines())
    assert not list((brain_of(home) / "retro_issues").glob("*NOW*"))
    assert sb.check_index(brain_of(home)) == []


def test_now_is_only_a_whole_word(home, capsys):
    assert run(home, "new-page", "servers/NOWHERE-box", "Nowhere box", "a box.") == 0
    assert (brain_of(home) / "servers" / "NOWHERE-box.md").is_file()


def test_two_retros_a_minute_apart_get_two_files(home, capsys):
    assert run(home, "new-page", "retro_issues/retro-NOW", "First retro", "one.") == 0
    assert run(home, "new-page", "retro_issues/retro-NOW", "Second retro", "two.", now=LATER) == 0
    names = sorted(path.name for path in (brain_of(home) / "retro_issues").iterdir())
    assert names == ["retro-12-14-2026_0912_EST.md", "retro-12-20-2026_1030_EST.md"]


def test_a_retro_issue_line_has_the_agreed_shape(home, capsys):
    assert run(home, "new-page", "retro_issues/retro-NOW", "Retro", "the retro.") == 0
    capsys.readouterr()
    code = run(home, "add", "retro_issues/retro-12-14-2026_0912_EST", "open | the hook said nothing", now=LATER)
    assert code == 0
    lines = (brain_of(home) / "retro_issues" / "retro-12-14-2026_0912_EST.md").read_text(encoding="utf-8")
    assert lines.splitlines()[-1] == f"- {LATER_STAMP} | open | the hook said nothing"


def test_other_pages_keep_their_line_shape(home, capsys):
    make_page(home, capsys)
    assert run(home, "add", "servers/report-server", "open | a fact with a bar") == 0
    assert page_lines(home)[-1] == f"- {STAMP}: open | a fact with a bar"


# ---------- subfolders, move, map: the brain stays easy to find in as it grows ----------

def test_new_category_makes_a_subfolder_right_after_its_parent(home, capsys):
    assert run(home, "new-category", "utils/network", "network tools: one page each.") == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0] == "Saved: the new category utils/network, in index.md."
    assert (brain_of(home) / "utils" / "network").is_dir()
    names = list(sb.read_index(brain_of(home))["categories"])
    assert names[names.index("utils") + 1] == "utils/network"
    assert sb.check_index(brain_of(home)) == []


def test_a_page_goes_in_a_subfolder_under_its_own_heading(home, capsys):
    run(home, "new-category", "utils/network", "network tools: one page each.")
    capsys.readouterr()
    make_page(home, capsys, page="utils/network/ping-sweep", title="Ping sweep", line="sweeps a subnet.")
    assert run(home, "add", "utils/network/ping-sweep", "runs with python3 sweep.py") == 0
    index = sb.read_index(brain_of(home))
    assert [p["link"] for p in index["categories"]["utils/network"]["pages"]] == ["utils/network/ping-sweep.md"]
    assert page_lines(home, "utils/network/ping-sweep")[-1] == f"- {STAMP}: runs with python3 sweep.py"
    assert sb.check_index(brain_of(home)) == []


def test_a_subfolder_with_no_parent_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "new-category", "nothing/here", "x."))
    assert message.startswith("Nothing was saved: there is no folder nothing;")
    assert snapshot(brain_of(home)) == before


def test_a_folder_too_deep_is_refused(home, capsys):
    message = refused(capsys, run(home, "new-category", "utils/a/b/c", "x."))
    assert "more than 3 folders deep" in message
    message = refused(capsys, run(home, "new-page", "utils/a/b/c/page", "T", "x."))
    assert "is not a page name" in message


def test_move_takes_the_page_and_its_index_line_and_keeps_history(home, capsys):
    make_page(home, capsys, page="utils/ping-sweep", title="Ping sweep", line="sweeps a subnet.")
    run(home, "add", "utils/ping-sweep", "runs with python3 sweep.py")
    run(home, "new-category", "utils/network", "network tools: one page each.")
    make_page(home, capsys, page="paths/tools", title="Tools folder", line="where tools live.")
    run(home, "add", "paths/tools", "see utils/ping-sweep.md for the sweep")
    capsys.readouterr()
    assert run(home, "move", "utils/ping-sweep", "utils/network", now=LATER) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0] == (
        "Saved: utils/ping-sweep.md moved to utils/network/ping-sweep.md, with its index line; these pages still "
        "name utils/ping-sweep.md, add a fact to each that it moved: paths/tools.md.")
    assert not (brain_of(home) / "utils" / "ping-sweep.md").exists()
    assert page_lines(home, "utils/network/ping-sweep") == [
        "# Ping sweep", f"- {STAMP}: runs with python3 sweep.py",
        f"- {LATER_STAMP}: moved here from utils/ping-sweep.md"]
    index = sb.read_index(brain_of(home))
    assert [p["link"] for p in index["categories"]["utils/network"]["pages"]] == ["utils/network/ping-sweep.md"]
    assert "utils/ping-sweep.md" not in [p["link"] for p in index["categories"]["utils"]["pages"]]
    assert sb.check_index(brain_of(home)) == []


def test_move_to_a_folder_that_is_not_there_is_refused(home, capsys):
    make_page(home, capsys, page="utils/ping-sweep", title="Ping sweep", line="sweeps a subnet.")
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "move", "utils/ping-sweep", "utils/network"))
    assert message.startswith("Nothing was saved: there is no folder utils/network;")
    assert snapshot(brain_of(home)) == before


def test_map_shows_the_tree_and_writes_nothing(home, capsys):
    run(home, "new-category", "utils/network", "network tools: one page each.")
    capsys.readouterr()
    before = snapshot(brain_of(home))
    assert run(home, "map") == 0
    out, _ = capsys.readouterr()
    lines = out.splitlines()
    assert lines[0] == "The brain's folders (indent = subfolder):"
    assert "  - utils/network/ (0 pages): network tools: one page each." in lines
    assert snapshot(brain_of(home)) == before


def test_holds_rewrites_the_folders_holds_line_only(home, capsys):
    before = index_text(home)
    assert run(home, "holds", "utils", "your own tools, one page each, and laptop setup steps.") == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0] == "Saved: the Holds: line of utils, in index.md."
    after = index_text(home)
    assert "## utils\nHolds: your own tools, one page each, and laptop setup steps.\n" in after
    assert len(after.splitlines()) == len(before.splitlines())
    assert sb.check_index(brain_of(home)) == []


def test_holds_for_a_folder_that_is_not_there_is_refused(home, capsys):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "holds", "nothing", "x."))
    assert message.startswith("Nothing was saved: there is no folder nothing")
    assert snapshot(brain_of(home)) == before


# ---------- redesign M5: todo add, story save, open-item gone ----------

def test_todo_add_puts_one_open_line_in_the_brain_list(home, capsys):
    (brain_of(home) / "todos.md").write_text("# To do (edited by the Work Assistant To do page)\n\n"
                                             "- [x] send the weekly report\n", encoding="utf-8")

    assert run(home, "todo", "add", "  Ask Sam about the late orders query ") == 0

    assert (brain_of(home) / "todos.md").read_text(encoding="utf-8").splitlines() == [
        "# To do (edited by the Work Assistant To do page)", "",
        "- [x] send the weekly report",
        "- [ ] Ask Sam about the late orders query"]
    assert "Saved: the To do line Ask Sam about the late orders query, in todos.md." in capsys.readouterr().out
    assert "  saved  todos.md" in (brain_of(home) / "usage.log").read_text(encoding="utf-8")


def test_todo_add_makes_the_list_when_there_is_none(home, capsys):
    assert run(home, "todo", "add", "Tidy the test folder") == 0
    assert "- [ ] Tidy the test folder" in (brain_of(home) / "todos.md").read_text(encoding="utf-8").splitlines()


def test_todo_add_refuses_a_secret(home, capsys):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "todo", "add", f"rotate the key, {SECRET}"))
    assert "Summer2026" not in message
    assert snapshot(brain_of(home)) == before


@pytest.mark.parametrize("text", ["", "   ", "(high) call the vendor", "x" * 501])
def test_todo_add_refuses_what_the_list_cannot_hold(home, capsys, text):
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "todo", "add", text))
    assert message.startswith("Nothing was saved:")
    assert snapshot(brain_of(home)) == before


STORY = "The late orders report lists every order that left the warehouse after its promised day."


def finished(home, name="late-orders"):
    """A finished project's brain folder, as ✓ Complete leaves it, and the two drafts of its story."""
    folder = brain_of(home) / "completed_projects" / name
    folder.mkdir(parents=True)
    (folder / "overview.md").write_text("---\ntitle: Late orders\n---\n\n## Goal\nA report.\n", encoding="utf-8")
    drafts = brain_of(home) / ".drafts"
    drafts.mkdir(exist_ok=True)
    (drafts / f"{name}.md").write_text(STORY + "\n", encoding="utf-8")
    (drafts / f"{name}.notes.md").write_text("main.py reads the orders table.\n", encoding="utf-8")
    return folder


def test_story_save_writes_story_md_into_the_finished_projects_folder(home, capsys):
    folder = finished(home)
    index_before = index_text(home)

    assert run(home, "story", "save", "late-orders") == 0

    assert (folder / "story.md").read_text(encoding="utf-8") == STORY + "\n"
    assert not (brain_of(home) / ".drafts" / "late-orders.md").exists()
    assert not (brain_of(home) / ".drafts" / "late-orders.notes.md").exists()
    assert index_text(home) == index_before                      # the project folder has its one line already
    assert "Saved: the story of late-orders, in completed_projects/late-orders/story.md." in capsys.readouterr().out


def test_a_draft_saved_on_windows_lands_with_plain_line_ends(home, capsys):
    folder = finished(home)
    wrapped = "The late orders report lists every order\r\nthat left the warehouse after its promised day.\r\n"
    (brain_of(home) / ".drafts" / "late-orders.md").write_bytes(wrapped.encode("utf-8"))

    assert run(home, "story", "save", "late-orders") == 0

    assert b"\r" not in (folder / "story.md").read_bytes()


def test_story_save_for_a_project_that_is_not_finished_is_refused(home, capsys):
    finished(home)
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "story", "save", "other-project"))
    assert "completed_projects/other-project" in message and "✓ Complete" in message
    assert snapshot(brain_of(home)) == before


def test_story_save_keeps_its_one_paragraph_check(home, capsys):
    finished(home)
    (brain_of(home) / ".drafts" / "late-orders.md").write_text("## Story\n" + STORY + "\n", encoding="utf-8")
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, "story", "save", "late-orders"))
    assert "one plain paragraph" in message and "a heading" in message
    assert snapshot(brain_of(home)) == before


def test_story_save_over_a_story_needs_rewrite(home, capsys):
    folder = finished(home)
    (folder / "story.md").write_text("An older story.\n", encoding="utf-8")
    refused(capsys, run(home, "story", "save", "late-orders"))
    assert (folder / "story.md").read_text(encoding="utf-8") == "An older story.\n"

    assert run(home, "story", "save", "late-orders", "--rewrite") == 0
    assert (folder / "story.md").read_text(encoding="utf-8") == STORY + "\n"


@pytest.mark.parametrize("argv", [("open-item", "add", "Garden pump"), ("story", "ask", "late-orders")])
def test_open_item_and_story_ask_are_gone(home, capsys, argv):
    finished(home)
    before = snapshot(brain_of(home))
    message = refused(capsys, run(home, *argv))
    assert "not understood" in message and "map, todo or story" in message
    assert snapshot(brain_of(home)) == before
