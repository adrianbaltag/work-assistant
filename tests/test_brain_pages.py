"""Milestone 6: a second-brain page named in the prompt is handed to Claude by the prompt hook, once per session.

All folders are fake (tmp_path), the Claude folder comes from CLAUDE_CONFIG_DIR, the clock is fixed.
"""
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import second_brain as sb

NOW = datetime(2026, 12, 14, 9, 12)
INDEX = """# Second brain: index

## projects
Holds: one page per open project.
- [PUMP | 4242](projects/pump.md): the pump swap.
- [Big report](projects/big.md): a long page.

## people
Holds: who knows what.
- [Dana](people/dana.md): owns the lab.
"""


@pytest.fixture
def claude(tmp_path, monkeypatch):
    """A fake Claude folder: the hook must never write into the real ~/.claude."""
    folder = tmp_path / "claude_home"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


@pytest.fixture
def brain(tmp_path):
    folder = tmp_path / "_2nd_brain"
    for name in ("projects", "people"):
        (folder / name).mkdir(parents=True)
    (folder / sb.INDEX).write_text(INDEX, encoding="utf-8")
    (folder / "projects" / "pump.md").write_text("# PUMP\nThe PUMP lives on shelf 2.\n", encoding="utf-8")
    (folder / "projects" / "big.md").write_text("# Big\n" + "x" * 3990 + "\n", encoding="utf-8")
    (folder / "people" / "dana.md").write_text("# Dana\nDana owns the lab.\n", encoding="utf-8")
    return folder


def marks(claude):
    return claude / "state" / "brain-handed"


# ---------- second_brain.py: page_names, named_pages ----------

def test_page_names_split_the_bracket_text(brain):
    assert sb.page_names(sb.read_index(brain)) == {
        "projects/pump.md": ["PUMP", "4242"], "projects/big.md": ["Big report"], "people/dana.md": ["Dana"]}


def test_named_pages_whole_word_capitals_ignored(brain):
    index = sb.read_index(brain)
    assert [p["link"] for p in sb.named_pages("check the pump page", index)] == ["projects/pump.md"]
    assert [p["link"] for p in sb.named_pages("ticket 4242 please", index)] == ["projects/pump.md"]
    assert sb.named_pages("the pumpx box, 42420", index) == []
    assert [p["link"] for p in sb.named_pages("Ask DANA and the big report", index)] == [
        "projects/big.md", "people/dana.md"]


def test_a_short_name_does_not_match_inside_a_word(brain):
    (brain / sb.INDEX).write_text(INDEX + "- [me](people/me.md): about me.\n", encoding="utf-8")
    index = sb.read_index(brain)
    assert sb.named_pages("write a memo", index) == []
    assert [p["link"] for p in sb.named_pages("tell me", index)] == ["people/me.md"]


# ---------- milestone 7b: the code-fact note ----------

def code_fact(brain, source, stamp_at=NOW, extra=""):
    """Add a fact read from the code to pump.md, the way brain_save.py writes it."""
    line = f"- {sb.stamp(stamp_at)}, read from the code ({source}): the job writes app.log.{extra}\n"
    with (brain / "projects" / "pump.md").open("a", encoding="utf-8") as page:
        page.write(line)


def touch(file, at):
    file.write_text("print('job')\n", encoding="utf-8")
    os.utime(file, (at.timestamp(), at.timestamp()))


def test_parse_stamp_reads_back_what_stamp_wrote():
    for moment in (datetime(2026, 12, 14, 9, 12), datetime(2026, 7, 4, 18, 5)):
        assert sb.parse_stamp(sb.stamp(moment)) == moment.astimezone().replace(second=0, microsecond=0)
    assert sb.parse_stamp("not a stamp") is None


def test_a_code_fact_file_that_cannot_be_read_is_logged_and_skipped(brain, claude, tmp_path, monkeypatch, caplog):
    source = tmp_path / "locked.py"
    touch(source, NOW + timedelta(hours=2))
    code_fact(brain, source)
    real_stat = Path.stat

    def locked(self, *args, **kwargs):
        if self == source:
            raise PermissionError(13, "Permission denied")
        return real_stat(self, *args, **kwargs)
    monkeypatch.setattr(Path, "stat", locked)

    assert sb.stale_code_facts((brain / "projects" / "pump.md").read_text(encoding="utf-8")) == []
    assert "Code fact not checked" in caplog.text and "locked.py" in caplog.text
