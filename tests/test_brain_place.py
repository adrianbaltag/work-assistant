"""Milestone 5 (setup rethink, group 2): the second brain gets its own place, from `brain_folder=` in settings.ini.

    brain_folder=C:\\Users\\YOU\\Desktop\\_2nd_brain     the only way any part finds the brain
    <brain>/usage.log                                  one stamped line per use (New York time)

Folders are fake (tmp_path), all names are made up.
"""
from datetime import datetime, timedelta, timezone

import pytest

import second_brain as sb

PASTE = "From a colleague's chat message:\n> the config files moved\n> to folder Y\n> on the report server\n> since today"


def setup(tmp_path):
    """settings dict + the projects folder, like settings.ini at work."""
    projects = tmp_path / "projects"
    projects.mkdir()
    (tmp_path / "work_repos").mkdir(exist_ok=True)
    return {"projects_folder": str(projects), "work_repos_folder": str(tmp_path / "work_repos"),
            "brain_folder": str(tmp_path / "_2nd_brain")}, projects        # 0.2.16: the brain's own place


def utc(text):
    return datetime.strptime(text, "%m/%d/%Y %H:%M").replace(tzinfo=timezone.utc)


# ---------- brain_folder(settings): the one finder ----------

def test_the_brain_folder_comes_from_its_settings_line(tmp_path):
    folder, why = sb.brain_folder({"brain_folder": str(tmp_path / "_2nd_brain")})
    assert folder == tmp_path / "_2nd_brain" and why == ""


def test_a_brain_folder_that_is_not_there_yet_is_fine_when_its_parent_is(tmp_path):
    """The starter is made there at the next session start (grill answer 3)."""
    folder, why = sb.brain_folder({"brain_folder": str(tmp_path / "new_brain")})
    assert folder == tmp_path / "new_brain" and why == ""


@pytest.mark.parametrize("settings", [{}, {"brain_folder": ""}, {"brain_folder": "   "}],
                         ids=["key missing", "path missing", "only spaces"])
def test_no_brain_folder_line_is_one_sentence_that_says_what_to_add(settings):
    folder, why = sb.brain_folder(settings)
    assert folder is None
    assert "brain_folder=" in why and "settings.ini" in why and why.count(". ") <= 1


def test_a_brain_folder_whose_parent_is_missing_says_what_to_fix(tmp_path):
    folder, why = sb.brain_folder({"brain_folder": str(tmp_path / "gone" / "_2nd_brain")})
    assert folder is None
    assert str(tmp_path / "gone") in why and "brain_folder=" in why


def test_a_brain_folder_that_is_a_file_says_what_to_fix(tmp_path):
    (tmp_path / "brain.txt").write_text("x", encoding="utf-8")
    folder, why = sb.brain_folder({"brain_folder": str(tmp_path / "brain.txt")})
    assert folder is None and "not a folder" in why


def test_a_relative_brain_folder_says_to_write_the_whole_path():
    folder, why = sb.brain_folder({"brain_folder": "_2nd_brain"})
    assert folder is None and "full path" in why


# ---------- make_starter(folder): the brain folder itself ----------

def test_make_starter_makes_the_brain_folder_itself(tmp_path):
    folder = tmp_path / "_2nd_brain"
    assert sb.make_starter(folder) is True
    assert (folder / sb.INDEX).is_file()
    for name in ("projects", "retro_issues", "ui_references"):
        assert (folder / name).is_dir()
    assert sb.check_index(folder) == []


def test_make_starter_makes_nothing_when_the_parent_is_missing(tmp_path):
    with pytest.raises(sb.BrainError) as err:
        sb.make_starter(tmp_path / "gone" / "_2nd_brain")
    assert "brain_folder=" in str(err.value)
    assert not (tmp_path / "gone").exists()


def test_a_new_starter_has_no_glossary_line(tmp_path):
    sb.make_starter(tmp_path / "_2nd_brain")
    assert "GLOSSARY" not in (tmp_path / "_2nd_brain" / sb.INDEX).read_text(encoding="utf-8")


def test_the_ten_categories_in_order():
    assert list(sb.CATEGORIES) == ["apis", "servers", "paths", "people", "libraries", "utils", "projects",
                                   "completed_projects", "retro_issues", "ui_references"]


# ---------- add_categories(folder): new folders reach an old brain ----------

OLD_INDEX = """# Second brain: index

Team words: see [GLOSSARY.md](../GLOSSARY.md), the word list for all of work_jira.

## servers
Holds: where things run and where files live.
- [Report server](servers/report-server.md): what is on it.

## utils
Holds: setup steps for your own laptop: installs, settings, fixes that worked.
"""


def old_brain(tmp_path, index=OLD_INDEX):
    folder = tmp_path / "_2nd_brain"
    (folder / "servers").mkdir(parents=True)
    (folder / "utils").mkdir()
    (folder / "servers" / "report-server.md").write_text("# Report server\n", encoding="utf-8")
    (folder / sb.INDEX).write_text(index, encoding="utf-8")
    return folder


def test_an_old_brain_gets_the_three_new_folders_and_keeps_every_line(tmp_path):
    folder = old_brain(tmp_path)
    assert sb.add_categories(folder) == ["projects", "retro_issues", "ui_references"]
    text = (folder / sb.INDEX).read_text(encoding="utf-8")
    assert text.startswith(OLD_INDEX)                       # nothing above changed, the old glossary line too
    for name in ("projects", "retro_issues", "ui_references"):
        assert f"## {name}\nHolds: {sb.CATEGORIES[name]}" in text and (folder / name).is_dir()
    assert sb.check_index(folder) == []
    assert sb.add_categories(folder) == []                  # the second time: nothing to add
    assert (folder / sb.INDEX).read_text(encoding="utf-8") == text


def test_an_index_with_no_last_newline_still_gets_clean_headings(tmp_path):
    folder = old_brain(tmp_path, OLD_INDEX.rstrip("\n"))
    sb.add_categories(folder)
    assert "fixes that worked.\n\n## projects\n" in (folder / sb.INDEX).read_text(encoding="utf-8")


def test_a_new_category_already_there_in_other_capitals_is_not_added_again(tmp_path):
    folder = old_brain(tmp_path, OLD_INDEX + "\n## Projects\nHolds: open work.\n")
    (folder / "Projects").mkdir()
    assert "projects" not in sb.add_categories(folder)


def test_new_categories_on_an_index_saved_on_windows_double_no_line_end(tmp_path):
    folder = old_brain(tmp_path)
    old = OLD_INDEX.replace("\n", "\r\n").encode("utf-8")
    (folder / sb.INDEX).write_bytes(old)
    sb.add_categories(folder)
    saved = (folder / sb.INDEX).read_bytes()
    assert b"\r\r" not in saved
    assert saved.startswith(old)                            # the old bytes stay as they are
    assert saved.count(b"\n") == saved.count(b"\r\n")       # the new lines end the way the file's own lines do
    assert sb.read_text(folder).startswith(OLD_INDEX)


def test_a_page_line_saved_while_the_new_categories_are_added_is_kept(tmp_path, monkeypatch):
    folder = old_brain(tmp_path)
    page = "- [Backup box](servers/backup-box.md): where the backups go."
    real_read_index = sb.read_index

    def save_lands_meanwhile(where):
        """A brain save (another program) writes index.md right after add_categories has read it."""
        found = real_read_index(where)
        text = (folder / sb.INDEX).read_text(encoding="utf-8")
        (folder / sb.INDEX).write_text(text.replace("what is on it.\n", f"what is on it.\n{page}\n"),
                                       encoding="utf-8", newline="\n")
        return found
    monkeypatch.setattr(sb, "read_index", save_lands_meanwhile)
    assert sb.add_categories(folder) == ["projects", "retro_issues", "ui_references"]
    text = (folder / sb.INDEX).read_text(encoding="utf-8")
    assert page in text.splitlines()
    assert "## ui_references" in text


def test_a_new_starter_index_has_plain_line_ends(tmp_path):
    sb.make_starter(tmp_path / "_2nd_brain")
    assert b"\r" not in (tmp_path / "_2nd_brain" / sb.INDEX).read_bytes()


def test_add_categories_in_a_locked_index_is_a_brain_error(tmp_path, monkeypatch):
    folder = old_brain(tmp_path)

    def locked(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(sb, "open", locked, raising=False)  # opening an index.md another program holds fails on Windows
    with pytest.raises(sb.BrainError) as err:
        sb.add_categories(folder)
    assert "index.md" in str(err.value) and "close it" in str(err.value)
    assert sb.read_text(folder) == OLD_INDEX


# ---------- in_git_repo(folder): a warning, the brain is still used ----------

def test_a_brain_inside_a_git_repo_gives_a_warning(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    folder = tmp_path / "repo" / "notes" / "_2nd_brain"
    folder.mkdir(parents=True)
    said = sb.in_git_repo(folder)
    assert "git" in said and str(tmp_path / "repo") in said and "brain_folder=" in said


def test_a_git_file_counts_too_and_a_brain_with_its_own_git_does(tmp_path):
    (tmp_path / "_2nd_brain").mkdir()
    (tmp_path / "_2nd_brain" / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    assert sb.in_git_repo(tmp_path / "_2nd_brain")


def test_a_brain_outside_any_repo_gives_no_warning(tmp_path):
    (tmp_path / "_2nd_brain").mkdir()
    assert sb.in_git_repo(tmp_path / "_2nd_brain") == ""


# ---------- stamp(now): New York time, standard library only ----------

@pytest.mark.parametrize("moment, expected", [
    ("03/08/2026 06:59", "03/08/2026 01:59 EST"),           # spring forward: 02:00 EST becomes 03:00 EDT
    ("03/08/2026 07:00", "03/08/2026 03:00 EDT"),
    ("11/01/2026 05:59", "11/01/2026 01:59 EDT"),           # fall back: 02:00 EDT becomes 01:00 EST
    ("11/01/2026 06:00", "11/01/2026 01:00 EST"),
    ("07/04/2026 16:00", "07/04/2026 12:00 EDT"),
    ("12/14/2026 14:12", "12/14/2026 09:12 EST"),
    ("01/01/2027 03:30", "12/31/2026 22:30 EST"),           # the day before, in New York
])
def test_stamp_is_new_york_time_with_its_label(moment, expected):
    assert sb.stamp(utc(moment)) == expected


def test_stamp_reads_a_time_in_another_zone_the_same_way():
    london = timezone(timedelta(hours=0))
    berlin = timezone(timedelta(hours=1))
    assert sb.stamp(utc("12/14/2026 14:12").astimezone(berlin)) == "12/14/2026 09:12 EST"
    assert sb.stamp(utc("12/14/2026 14:12").astimezone(london)) == "12/14/2026 09:12 EST"


def test_stamp_with_no_time_uses_now():
    assert sb.stamp().endswith((" EST", " EDT"))


# ---------- log_use(folder, action, page, now): one line in usage.log ----------

def test_log_use_adds_one_line(tmp_path):
    folder = tmp_path / "_2nd_brain"
    folder.mkdir()
    assert sb.log_use(folder, "handed", "projects/pump.md", utc("12/14/2026 14:12")) is True
    assert sb.log_use(folder, "saved", "people/me.md", utc("12/14/2026 14:13")) is True
    assert (folder / sb.USAGE_LOG).read_text(encoding="utf-8") == (
        "12/14/2026 09:12 EST  handed  projects/pump.md\n12/14/2026 09:13 EST  saved  people/me.md\n")


def test_log_use_with_a_missing_folder_makes_nothing_and_logs_why(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="second_brain"):
        assert sb.log_use(tmp_path / "gone", "handed", "x/y.md", utc("12/14/2026 14:12")) is False
    assert not (tmp_path / "gone").exists() and "gone" in caplog.text


def test_log_use_with_a_locked_log_returns_false_and_logs_why(tmp_path, monkeypatch, caplog):
    folder = tmp_path / "_2nd_brain"
    folder.mkdir()

    def locked(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(sb.Path, "open", locked)
    with caplog.at_level("WARNING", logger="second_brain"):
        assert sb.log_use(folder, "handed", "x/y.md", utc("12/14/2026 14:12")) is False
    assert "usage.log" in caplog.text


def test_the_usage_log_is_no_index_problem(tmp_path):
    folder = tmp_path / "_2nd_brain"
    sb.make_starter(folder)
    sb.log_use(folder, "handed", "x/y.md", utc("12/14/2026 14:12"))
    assert sb.check_index(folder) == []


# ---------- the hooks: the index in every folder, from brain_folder= ----------

def brain_settings(tmp_path):
    settings, _ = setup(tmp_path)
    assert settings["brain_folder"] == str(tmp_path / "_2nd_brain")       # the shared test helper has the line
    return settings


# ---------- review round 1 (2026-12-13) ----------

@pytest.mark.parametrize("where", ["work_repos", "."], ids=["work_repos itself", "the folder above it"])
def test_a_brain_folder_that_is_work_repos_or_above_it_is_refused(tmp_path, where):
    """Else every ticket file would count as a brain file and the gate would let code through."""
    settings, _ = setup(tmp_path)
    settings["brain_folder"] = str((tmp_path / where).resolve())
    folder, why = sb.brain_folder(settings)
    assert folder is None and "work_repos" in why and "brain_folder=" in why


def test_a_git_check_that_cannot_read_a_folder_logs_why(tmp_path, monkeypatch, caplog):
    (tmp_path / "_2nd_brain").mkdir()
    original = sb.Path.exists

    def denied(self, *args, **kwargs):
        if self.name == ".git":
            raise PermissionError(13, "Permission denied", str(self))
        return original(self, *args, **kwargs)
    monkeypatch.setattr(sb.Path, "exists", denied)
    with caplog.at_level("WARNING", logger="second_brain"):
        assert sb.in_git_repo(tmp_path / "_2nd_brain") == ""
    assert "git" in caplog.text


# ---------- move_project_folder: ✓ Complete moves the project's folder, Restore moves it back (redesign M3b) ----------

def project_brain(tmp_path):
    """A starter brain with projects/demo-12/overview.md and its one index line."""
    folder = tmp_path / "_2nd_brain"
    sb.make_starter(folder)
    (folder / "projects" / "demo-12").mkdir()
    (folder / "projects" / "demo-12" / sb.OVERVIEW).write_text("---\ntitle: Demo\n---\n", encoding="utf-8")
    index = (folder / sb.INDEX).read_text(encoding="utf-8").replace(
        "(done = it moves to completed_projects).\n",
        "(done = it moves to completed_projects).\n- [Demo | demo-12](projects/demo-12/overview.md): old files.\n")
    (folder / sb.INDEX).write_text(index, encoding="utf-8")
    return folder


def test_move_project_folder_moves_the_folder_and_its_index_line_and_back(tmp_path):
    folder = project_brain(tmp_path)
    moved = sb.move_project_folder(folder, "demo-12", done=True)
    assert moved == folder / "completed_projects" / "demo-12" and (moved / sb.OVERVIEW).is_file()
    index = (folder / sb.INDEX).read_text(encoding="utf-8")
    assert "(completed_projects/demo-12/overview.md)" in index and "(projects/demo-12/overview.md)" not in index
    assert index.index("(completed_projects/demo-12/") > index.index("## completed_projects")
    sb.move_project_folder(folder, "demo-12", done=False)
    assert (folder / "projects" / "demo-12" / sb.OVERVIEW).is_file()
    assert "(projects/demo-12/overview.md)" in (folder / sb.INDEX).read_text(encoding="utf-8")


def test_move_project_folder_puts_the_folder_back_when_the_index_cannot_be_saved(tmp_path, monkeypatch):
    folder = project_brain(tmp_path)
    before = (folder / sb.INDEX).read_text(encoding="utf-8")

    def locked(path, text):
        raise PermissionError(13, "in use", str(path))
    monkeypatch.setattr(sb, "write_whole", locked)
    with pytest.raises(PermissionError):
        sb.move_project_folder(folder, "demo-12", done=True)
    assert (folder / "projects" / "demo-12" / sb.OVERVIEW).is_file()
    assert not (folder / "completed_projects" / "demo-12").exists()
    assert (folder / sb.INDEX).read_text(encoding="utf-8") == before


def test_move_project_folder_never_overwrites_a_folder_of_that_name(tmp_path):
    folder = project_brain(tmp_path)
    (folder / "completed_projects" / "demo-12").mkdir()
    with pytest.raises(FileExistsError, match="already has a folder named demo-12"):
        sb.move_project_folder(folder, "demo-12", done=True)
    assert (folder / "projects" / "demo-12" / sb.OVERVIEW).is_file()
