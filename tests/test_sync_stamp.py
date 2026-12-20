"""What is left of the S2 sync tests after the cards went (redesign M5): the dashboard list, newest_change, days ago.

All folders are fake (tmp_path), all text is made up, nothing touches the network.
"""
import os
from datetime import datetime

import pytest

import brain_projects
import notes
import second_brain
from app import create_app

NOW = datetime(2026, 10, 23, 9, 30)

REQS = """## Milestones
- [ ] M<n> — <what it delivers> · Done when: <proof>
- [x] M1 — read the file · Done when: test_read passes
- [ ] M2 — parse the alarm file · Done when: test_parse passes
- [ ] M3 — email the report · Done when: user check — report arrives
"""


def setup(tmp_path):
    """settings dict + the projects folder, like settings.ini at work."""
    projects = tmp_path / "projects"
    projects.mkdir()
    (tmp_path / "work_repos").mkdir(exist_ok=True)
    return {"projects_folder": str(projects), "work_repos_folder": str(tmp_path / "work_repos"),
            "brain_folder": str(tmp_path / "_2nd_brain")}, projects        # 0.2.16: the brain's own place


def same_mtime_as(path, other):
    stat = other.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))


# ---------- 1. the stored stamp ----------

# ---------- 2. more moments to sync ----------

def test_the_dashboard_list_answers_without_a_work_repos_folder(tmp_path):
    """Since M3b the list is read from the second brain and git: no work_repos folder, or one that is away, is no
    reason to fail. (The copy step this section tested is gone.)"""
    brain = tmp_path / "brain"
    (brain / "projects").mkdir(parents=True)
    (brain / "index.md").write_text(second_brain.starter_index(), encoding="utf-8")
    brain_projects.new_project(brain, "DEMO-1", "Demo", "A goal.")
    for folder in ("", str(tmp_path / "nowhere")):
        app = create_app(brain, work_repos_folder=folder)
        app.config.update(TESTING=True)
        response = app.test_client().get("/api/projects")
        assert response.status_code == 200 and [r["id"] for r in response.json["projects"]] == ["DEMO-1"]


# ---------- 3. PENDING ----------

# ---------- 4. last update ----------

# ---------- 5. a log that is not UTF-8 ----------

# ---------- 6. days ago ----------

def work_project(root, name):
    """A made-up work_repos\\<name> folder with one file in it."""
    folder = root / "work_repos" / name
    folder.mkdir(parents=True)
    (folder / "report.py").write_text("x = 1\n", encoding="utf-8")
    return folder


def make_card(tmp_path, name, stamp, extra=()):
    folder = tmp_path / "cards" / name
    folder.mkdir(parents=True)
    (folder / "note.md").write_text("---\ntitle: x\n" + "".join(f"{k}: {v}\n" for k, v in extra) + "---\nbody\n",
                                    encoding="utf-8")
    os.utime(folder / "note.md", (stamp, stamp))
    return folder


def test_newest_change_skips_dot_files_and_system_files(tmp_path):
    folder = make_card(tmp_path, "DEMO-1", 1000)
    for name in (".DS_Store", "desktop.ini", "Thumbs.db", "THUMBS.DB"):
        (folder / name).write_text("x", encoding="utf-8")
        os.utime(folder / name, (9000, 9000))
    (folder / ".hidden").mkdir()
    (folder / ".hidden" / "a.md").write_text("x", encoding="utf-8")
    os.utime(folder / ".hidden" / "a.md", (9000, 9000))
    assert notes.newest_change(folder) == 1000


def test_newest_change_survives_a_dangling_symlink(tmp_path):
    folder = make_card(tmp_path, "DEMO-1", 1000)
    try:
        (folder / "gone.md").symlink_to(tmp_path / "nowhere.md")
    except OSError:
        pytest.skip("this machine cannot make symlinks")
    assert notes.newest_change(folder) == 1000


# ---------- 7. the loop and the reminder ----------


