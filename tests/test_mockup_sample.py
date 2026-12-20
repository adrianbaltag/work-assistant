"""tools/mockup_sample.py: the made-up brain it builds holds what the approved mock-up shows (redesign M8)."""
import shutil
from datetime import datetime
from pathlib import Path

import pytest

from app import create_app
from tools import mockup_sample as sample

ROOT = Path(__file__).parent.parent
MOCKUP = (ROOT / "design-system" / "mockup-index.html").read_text(encoding="utf-8")


@pytest.fixture
def client(tmp_path):
    """The app on the sample's made-up folders, as the tool starts it, asked through Flask's test client."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    now = datetime.now()
    brain, work = sample.make_brain(tmp_path, now)
    app = create_app(brain, work_repos_folder=str(work), claude=sample.no_claude, slack=sample.SampleSlack(now),
                     home=tmp_path)
    app.config.update(TESTING=True)
    return app.test_client()


def test_the_sample_holds_the_open_projects_of_the_mock_up(client):
    rows = client.get("/api/projects").json["projects"]
    assert len(rows) == 10
    # the mock-up shows 8 of its 10 rows ("Showing 1–8 of 10"): those 8 names are here, the other 2 are made up
    assert sorted(row["title"] for row in rows if row["title"] not in MOCKUP) == ["Alarm digest", "Site list refresh"]
    assert [row["title"] for row in rows if row["priority"] == "critical"] == ["Late orders report"]
    assert sorted(row["id"] for row in rows if row["shown_status"] == "pending") == ["DEMO-118", "DEMO-131", "DEMO-140"]
    assert [row["id"] for row in rows if row["notes_behind"]] == ["DEMO-101"]
    assert [row["id"] for row in rows if row["ready"] == "closed"] == ["DEMO-124"]
    assert [row["id"] for row in rows if row["quiet"]] == ["DEMO-097"]
    late = next(row for row in rows if row["id"] == "DEMO-101")
    assert (late["working_on"], late["next"]) == ("M3 of 5 · the hourly job", "M4 · email the report")
    assert (late["milestones_done"], late["milestones_total"]) == (2, 5)
    assert late["git_text"].endswith(" · main · 2 unsaved")
    assert not [row["id"] for row in rows if row.get("problem")]


def test_the_sample_holds_the_other_pages_of_the_mock_up(client):
    done = client.get("/api/projects").json["completed"]
    assert [(row["title"], row["finished"]) for row in done] == [
        ("Fiber outage summary", "2026-12-14"), ("VLAN name checker", "2026-12-02"), ("Old ticket archive", "2026-11-20")]
    todo = client.get("/api/todos").json
    assert (todo["open"], todo["open_high"], len(todo["todos"])) == (6, 2, 8)
    assert client.get("/api/ideas").json["count"] == 3
    slack = client.get("/api/slack").json
    assert (slack["count"], len(slack["mentions"]), len(slack["dms"])) == (4, 2, 2)


def test_the_sample_names_no_real_place():
    """Made-up content only (this repo is public): its one web address is example.com, its channels are C0SAMPLE<n>."""
    text = (ROOT / "tools" / "mockup_sample.py").read_text(encoding="utf-8")
    assert "https://jira.example.com" in text and text.count("https://") == 1
    assert 'f"C0SAMPLE{number}"' in text


def test_the_sample_has_one_port_and_no_option_for_it():
    text = (ROOT / "tools" / "mockup_sample.py").read_text(encoding="utf-8")
    assert sample.PORT == 5051 and "--port" not in text and "argparse" not in text
