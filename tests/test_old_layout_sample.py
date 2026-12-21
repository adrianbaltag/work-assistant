"""tools/old_layout_sample.py (redesign M8c): a made-up copy of the work laptop's old layout, for the rehearsal of
M9 on the personal Windows laptop. Made-up names in tmp_path, the real git, no network."""
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "ticket-flow" / "scripts"))

import brain_projects as bp     # noqa: E402
import move_to_brain as mtb     # noqa: E402
import old_layout_sample as sample      # noqa: E402
import session_start            # noqa: E402
from test_hooks import headings     # noqa: E402

OLD_HEADINGS = ["apis", "servers", "paths", "people", "libraries", "utils", "completed_projects"]
OLD_GLOSSARY_LINE = "Team words: see [GLOSSARY.md](../GLOSSARY.md), the word list for all of work_jira."
NOW = datetime(2026, 12, 20, 15, 0, tzinfo=timezone.utc)


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, encoding="utf-8",
                          check=True).stdout.strip()


def page_lines(text):
    return [line for line in text.splitlines() if line.startswith("- [")]


def test_the_sample_has_the_work_laptop_shape(tmp_path, capsys):
    folder = tmp_path / "wa_rehearsal"
    assert sample.main([str(folder)]) == 0
    work, cards = folder / "work_jira", folder / "projects"
    brain = work / "_2nd_brain"
    index = (brain / "index.md").read_text(encoding="utf-8")
    assert headings(index) == OLD_HEADINGS
    assert OLD_GLOSSARY_LINE in index.splitlines()
    assert len(page_lines(index)) == 2
    for line in page_lines(index):
        assert (brain / line.split("](")[1].split(")")[0]).is_file()
    assert (work / "GLOSSARY.md").is_file()
    ticket = work / "DEMO-OLD-1"
    assert (ticket / ".git").is_dir()
    for name in ("tracking_log.md", "ticket.md", "requirements.md"):
        assert name in git(ticket, "ls-files").splitlines()
    assert [p.suffix for p in ticket.glob("*.py")] == [".py"]
    assert list((ticket / "handoffs" / "__pycache__").iterdir())
    requirements = (ticket / "requirements.md").read_text(encoding="utf-8")
    assert requirements.count("- [x] M") == 1 and "- [ ] M" in requirements
    assert (cards / "DEMO-OLD-1" / "note.md").is_file()
    assert len([p for p in (cards / "_archive").iterdir() if (p / "note.md").is_file()]) == 1
    assert (cards / "todos.md").is_file() and (cards / "ideas.md").is_file()
    out = capsys.readouterr().out
    assert f"work_jira_folder={work}" in out and f"projects_folder={cards}" in out
    before = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))
    assert sample.main([str(folder)]) == 1
    assert "is already there" in capsys.readouterr().err
    assert sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*")) == before


def test_the_sample_moved_end_to_end_gives_0_problems_and_keeps_the_old_pages(tmp_path, capsys):
    folder = tmp_path / "wa_rehearsal"
    assert sample.main([str(folder)]) == 0
    work, cards = folder / "work_jira", folder / "projects"
    brain = work / "_2nd_brain"
    old_pages = {p: p.read_bytes() for p in brain.rglob("*.md") if p.name != "index.md"}
    assert len(old_pages) == 2
    # M9 block 1: the brain gets git and a first commit, so the move can be undone
    git(brain, "init", "-q")
    for key, value in (("user.email", "sam@example.com"), ("user.name", "Sam"), ("commit.gpgsign", "false")):
        git(brain, "config", key, value)
    git(brain, "add", "-A")
    git(brain, "commit", "-q", "-m", "the brain before the move")
    # M9 block 2: brain_folder= names the brain where it is; the old keys stay as work has them
    home = tmp_path / "wa"
    home.mkdir()
    settings = home / "settings.ini"
    settings.write_text(f"work_jira_folder={work}\nprojects_folder={cards}\nbrain_folder={brain}\n", encoding="utf-8")
    text = session_start.text(tmp_path, home, NOW)
    assert "## projects" in text and "can't be found" not in text
    # M9 blocks 3 and 4: the moves
    for args in ([work / "DEMO-OLD-1"], ["--finished"], ["--shared"]):
        code = mtb.main([str(a) for a in args], settings_path=settings, now=datetime(2026, 12, 20, 10, 0))
        out = capsys.readouterr()
        assert code == 0, out.out + out.err
    # M9 block 5: the check
    assert bp.check(brain, work) == []
    assert all(page.read_bytes() == data for page, data in old_pages.items())
    # what the rehearsal on Windows found (12/20/2026): the old Team words line stayed, a card line went on top
    assert (brain / "GLOSSARY.md").is_file() and OLD_GLOSSARY_LINE not in (brain / "index.md").read_text("utf-8")
    dates = [line[2:12] for line in (brain / "projects" / "DEMO-OLD-1" / "handoff.md").read_text("utf-8").splitlines()
             if line.startswith("- 2026-")]
    assert dates == ["2026-12-20", "2026-11-12", "2026-11-11", "2026-11-10"]
