"""Outside a repo: OPEN ITEMS live in the second brain (setup rethink M13).

The brain holds OPEN_ITEMS.md (one line per topic: `- <title> -> O.I._HANDOFFS/<slug>.md`) and each topic's handoff
in O.I._HANDOFFS/. Only `brain_save.py open-item add / close` changes OPEN_ITEMS.md, after his yes. Session start
outside a repo lists the topics; `done` on a new talk makes Claude ask "Should I add this to the OPEN ITEMS?"; a
resumed topic ticks like a repo handoff and, all boxes ticked, asks "Is <topic> finished?".

Made-up brain, made-up Claude folder (CLAUDE_CONFIG_DIR), made-up transcripts. Made-up topics only.
"""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

import second_brain as sb

GOOD = """# HANDOFF: garden-planner
Written (the hook fills this in). True then: check the code before acting.
This session: drew the watering list page.

## Now working on
The watering list page.

## Next up
- [x] Draw the watering list
- [ ] Add a sort button
- [ ] Show the next watering day

## Last update
- 2026-12-14 — watering list drawn
  with a made-up plant list

## Watch out
The plant names come from a made-up CSV.

## Files that matter
- garden.py

## Open, Claude's ideas
- A week view.
"""

SCRIPTS = Path(__file__).resolve().parent.parent / "ticket-flow" / "scripts"
NOW = datetime(2026, 12, 14, 14, 12, tzinfo=timezone.utc)       # 12/14/2026 09:12 EST
SESSION = "session-13"
TITLE = "Garden pump plan"
SLUG = "garden-pump-plan"


def load(name):
    """Import a plugin script from its file (Claude runs these as scripts; they are not on the import path)."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


brain_save = load("brain_save")


@pytest.fixture
def claude(tmp_path, monkeypatch):
    folder = tmp_path / "claude-home"
    folder.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


@pytest.fixture
def brain(tmp_path):
    folder = tmp_path / "_2nd_brain"
    sb.make_starter(folder)
    return folder


@pytest.fixture
def home(tmp_path, brain):
    """A Work Assistant folder whose settings.ini names the brain."""
    folder = tmp_path / "work-assistant"
    folder.mkdir()
    (folder / "settings.ini").write_text(f"projects_folder={tmp_path}\nbrain_folder={brain}\n", encoding="utf-8")
    return folder


@pytest.fixture
def desk(tmp_path):
    """A folder outside any repo, like the Desktop."""
    folder = tmp_path / "desk"
    folder.mkdir()
    return folder


def with_items(brain, *titles, handoffs=True, text=GOOD):
    """OPEN_ITEMS.md with these topics, and (handoffs=True) each topic's handoff."""
    lines = ["# OPEN ITEMS", ""]
    for title in titles:
        slug = title.lower().replace(" ", "-")
        lines.append(f"- {title} -> O.I._HANDOFFS/{slug}.md")
        if handoffs:
            (brain / "O.I._HANDOFFS").mkdir(exist_ok=True)
            (brain / "O.I._HANDOFFS" / f"{slug}.md").write_text(text, encoding="utf-8")
    (brain / "OPEN_ITEMS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def snapshot(folder):
    """Every file under the folder: its bytes and its time, to show nothing was written."""
    return {path.relative_to(folder).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
            for path in sorted(folder.rglob("*")) if path.is_file()}


def save(home, *argv):
    return brain_save.main(list(argv), home=home, now=NOW, claude=home.parent / "claude-home")


def refused(capsys, code):
    out, err = capsys.readouterr()
    assert code == 1 and out == ""
    assert len(err.strip().splitlines()) == 1
    return err.strip()


# ---------- the brain: OPEN_ITEMS.md and O.I._HANDOFFS/ ----------

def test_open_items_reads_each_topic_line(brain):
    with_items(brain, TITLE, "Bird feeder", handoffs=False)
    with open(brain / "OPEN_ITEMS.md", "a", encoding="utf-8") as file:
        file.write("a line that is not a topic\n")
    assert sb.open_items(brain) == [{"title": TITLE, "link": f"O.I._HANDOFFS/{SLUG}.md"},
                                    {"title": "Bird feeder", "link": "O.I._HANDOFFS/bird-feeder.md"}]


def test_no_open_items_file_means_no_topics(brain):
    assert sb.open_items(brain) == []


def test_the_index_check_is_quiet_about_open_items_and_their_handoffs(brain):
    with_items(brain, TITLE)
    (brain / "COMPLETED_HANDOFFS").mkdir()
    (brain / "COMPLETED_HANDOFFS" / "bird-feeder-20261201-0900.md").write_text(GOOD, encoding="utf-8")
    assert sb.check_index(brain) == []


# ---------- brain_save.py open-item add ----------


@pytest.mark.parametrize("title", ["pump -> tank", "pump [plan]", "", "two\nlines"])
def test_a_title_that_breaks_the_line_shape_is_refused(home, brain, claude, capsys, title):
    before = snapshot(brain)
    refused(capsys, save(home, "open-item", "add", title))
    assert snapshot(brain) == before


def test_add_with_the_brain_folder_missing_saves_nothing(home, brain, claude, tmp_path, desk, capsys):
    (home / "settings.ini").write_text(f"brain_folder={tmp_path / 'gone'}\n", encoding="utf-8")
    refused(capsys, save(home, "open-item", "add", TITLE))
    assert not (tmp_path / "gone").exists()
