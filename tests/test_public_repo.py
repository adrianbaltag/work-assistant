"""This repo is public: no real project or ticket name from this laptop may sit in a file git tracks.

The real names are the folder names in projects_folder (and its _archive) and work_repos_folder, read
from this laptop's settings.ini. A name counts as a whole word, in a file's text or in its path.
Harmless names go in settings.ini as public_ok= (a gitignored file, so that list stays private too).
No settings.ini, or no folder reachable: the real check is skipped, with the reason.
"""

import re
import subprocess
from pathlib import Path

import pytest

import notes

ROOT = Path(__file__).resolve().parent.parent
MADE_UP = ("DEMO-",)        # the names tests and tools/demo_ticket.py use on purpose
SHORTEST = 4                # shorter folder names ("old", "x") would match ordinary words


def real_names(settings):
    """The folder names under projects_folder, its _archive, and work_repos_folder.

    Hidden, _ and made-up names are left out, and so are the names listed in public_ok= (any case).
    """
    folders = notes.load_settings(settings)
    names = set()
    for key in ("projects_folder", "work_repos_folder"):
        top = folders.get(key, "").strip()
        for place in ([Path(top), Path(top) / notes.ARCHIVE_FOLDER] if top else []):
            if place.is_dir():
                names |= {notes.archived_name(p.name) for p in place.iterdir() if p.is_dir()}
    ok = {n.strip().casefold() for n in folders.get("public_ok", "").split(",")}
    return {n for n in names
            if len(n) >= SHORTEST and not n.startswith((".", "_") + MADE_UP) and n.casefold() not in ok}


def hits(names, files, root):
    """{name: [files whose path or text has it]}, as a whole word in any letter case.

    files are paths inside root, as git lists them. A file that is not text is checked by its path only.
    """
    words = {name: re.compile(rf"(?<![a-z0-9]){re.escape(name.casefold())}(?![a-z0-9])") for name in names}
    found = {}
    for file in files:
        try:
            text = (Path(root) / file).read_text(encoding="utf-8").casefold()
        except (OSError, UnicodeDecodeError):
            text = ""
        for name, word in words.items():
            if word.search(str(file).casefold()) or word.search(text):
                found.setdefault(name, []).append(str(file))
    return found


def tracked_files(root):
    """The files git tracks in root, as paths inside it. -z: names with accents come through as they are."""
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True, encoding="utf-8",
                         check=True).stdout
    return [name for name in out.split("\0") if name]


def look(settings, root):
    """{name: [files]} for this laptop's real names in root's tracked files. Skips when there is nothing to look for."""
    names = real_names(settings)
    if not names:
        pytest.skip(f"no project folders reachable from {settings} (VPN off, or a typo?): nothing was checked")
    return hits(names, tracked_files(root), root)


# ---------- the helpers, on fake folders ----------

def test_real_names_are_the_folders_of_both_places_and_the_archive(tmp_path):
    projects, work = tmp_path / "projects", tmp_path / "work"
    for folder in ["acme-report", "_archive/old-thing (2026-12-01 09-00)", ".hidden", "DEMO-9001", "abc"]:
        (projects / folder).mkdir(parents=True)
    (work / "XYZ-123").mkdir(parents=True)
    (projects / "notes.md").write_text("a file, not a folder", encoding="utf-8")
    settings = tmp_path / "settings.ini"
    settings.write_text(f"projects_folder={projects}\nwork_repos_folder={work}\n", encoding="utf-8")
    assert real_names(settings) == {"acme-report", "old-thing", "XYZ-123"}


def test_hits_finds_a_name_in_any_letter_case_and_skips_binary_files(tmp_path):
    (tmp_path / "a.py").write_text('keep = "Acme-Report"\n', encoding="utf-8")
    (tmp_path / "b.md").write_text("nothing here\n", encoding="utf-8")
    (tmp_path / "c.png").write_bytes(b"\x89PNG acme-report\xff\xfe")
    assert hits({"acme-report"}, ["a.py", "b.md", "c.png"], tmp_path) == {"acme-report": ["a.py"]}


# ---------- the real check ----------

def test_no_real_folder_name_from_this_laptop_is_in_a_tracked_file():
    settings = ROOT / "settings.ini"
    if not settings.is_file():
        pytest.skip("no settings.ini on this laptop: no real names to look for")
    found = look(settings, ROOT)
    assert not found, ("Real folder names from this laptop are in files git tracks (this repo is public). "
                       "Replace each with a made-up name, or add a harmless one to public_ok= in "
                       f"settings.ini: {found}")


# ---------- review round 1 ----------

def write_settings(tmp_path, projects, extra=""):
    settings = tmp_path / "settings.ini"
    settings.write_text(f"projects_folder={projects}\n{extra}", encoding="utf-8")
    return settings


def test_whole_words_only_a_name_inside_a_longer_name_is_fine(tmp_path):
    (tmp_path / "a.py").write_text('TAG = ".acme-reporting"\nkey = "ABC-1234"\n', encoding="utf-8")
    (tmp_path / "b.py").write_text('keep = "Acme-Report"\n', encoding="utf-8")
    assert hits({"acme-report", "ABC-123"}, ["a.py", "b.py"], tmp_path) == {"acme-report": ["b.py"]}


def test_a_name_in_a_file_path_counts_too(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "ABC-123-notes.md").write_text("nothing here\n", encoding="utf-8")
    assert hits({"ABC-123"}, ["docs/ABC-123-notes.md"], tmp_path) == {"ABC-123": ["docs/ABC-123-notes.md"]}


def test_public_ok_in_settings_lets_listed_names_through_in_any_case(tmp_path):
    projects = tmp_path / "projects"
    for folder in ["notes", "Slack", "acme-report"]:
        (projects / folder).mkdir(parents=True)
    settings = write_settings(tmp_path, projects, "public_ok=NOTES, slack\n")
    assert real_names(settings) == {"acme-report"}


def test_no_reachable_folder_skips_with_a_reason_instead_of_passing(tmp_path):
    settings = write_settings(tmp_path, tmp_path / "not-reachable")
    with pytest.raises(pytest.skip.Exception, match="no project folders"):
        look(settings, ROOT)


def test_tracked_files_keeps_names_with_accents(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "café.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "café.md"], cwd=tmp_path, check=True)
    assert tracked_files(tmp_path) == ["café.md"]
