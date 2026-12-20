"""Run the app on the mock-up's made-up data, so the real page can be held against the approved mock-up.

    .venv/bin/python tools/mockup_sample.py              # http://127.0.0.1:5051, Ctrl+C stops it

The compare step (ui-standards, compare_mockup.py) takes its picture at the load event, before this page's data is
in: hand it a saved copy of the loaded page, not the address.

It makes a second brain and a work_repos in a temp folder (removed when it stops) with the projects, todos, ideas
and Slack rows of design-system/mockup-index.html. Your real brain, settings.ini and port 5050 are not touched.
Claude and Slack are fakes: nothing leaves this laptop. Made-up content only: this repo is public.

Where the page cannot say what the mock-up says, the page is right and the picture differs there:
- the rows are in the app's own order (critical first, then the longest untouched);
- a commit's short name is whatever git gives, and a repo with nothing to commit says "0 unsaved";
- an idea never counts as gone quiet, so one project is gone quiet here, not two;
- a project with no ticket (Weekly capacity chart) ends in Complete: you decide when it is done.
"""

import base64
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))     # run as a script: find app.py etc.

import brain_projects           # noqa: E402
import ideas                    # noqa: E402
import second_brain             # noqa: E402
import slack_inbox              # noqa: E402
import todos                    # noqa: E402
from app import create_app      # noqa: E402

PORT = 5051
OPEN_TICKET = "**Status:** CONFIRMED BY CREATOR (2026-12-01)\n\n## Milestones\nPlan approved by Sam Example (2026-12-02)\n"
CLOSED = "\n## Closed\n\nDone, the creator said yes.\n"
HANDOFF = "# {name}: handoff\n\n## Now working on\n{now}\n\n## Next up\n{next}\n\n## Last update\n{last}\n"

# One open project of the mock-up. milestones = (how many are ticked, their names); days = untouched for so long;
# unsaved = files in the repo that are not committed; behind = its handoff is older than its newest commit.
PROJECTS = [
    dict(name="DEMO-101", title="Late orders report", priority="critical", repo=True, unsaved=2, behind=True, days=0,
         goal="Every hour, list the orders that are more than 2 days late and email the list to the Northeast team.",
         milestones=(2, ["read the orders", "find the late ones", "the hourly job", "email the report", "the handover"]),
         tags="reports, orders",
         files=["meetings/2026-12-15.md", "meetings/2026-12-18.md", "drafts/email-to-dana.md",
                "raw/late-orders-sample.csv", "raw/job-error.png"],
         last=["2026-12-20 — M2 ticked, 14 tests pass.",
               "2026-12-18 — Dana said: Northeast markets only. The report goes out at 07:00, and a second one at "
               "13:00 when more than 20 orders are late. She wants the order number, the customer, the market and the "
               "number of days late, sorted by days late.",
               "2026-12-15 — Plan approved, 5 milestones."]),
    dict(name="DEMO-118", title="Router config backup", priority="high", repo=True, branch="fix/retry", days=2,
         my_blocker="waiting for the firewall rule",
         milestones=(1, ["the nightly copy", "retry on timeout", "the restore test", "the handover"])),
    dict(name="DEMO-097", title="Switch inventory sync", priority="high", repo=True, unsaved=5, days=16,
         milestones=(3, ["read the switches", "read the inventory", "match them", "compare with the last run",
                         "the weekly email", "the handover"])),
    dict(name="DEMO-124", title="Port audit script", repo=True, days=1, closed=True,
         milestones=(6, ["list the ports", "find the open ones", "the report", "the schedule", "the email", "the handover"])),
    dict(name="DEMO-131", title="Ticket export to CSV", repo=True, days=3,
         pending="PENDING (Dana, 2026-12-17): Dana must confirm the columns.",
         milestones=(0, ["the column list", "the export job", "the handover"])),
    dict(name="DEMO-140", title="Circuit ID cleanup", repo=True, unsaved=1, days=5,
         my_blocker="needs the March file from Maya",
         milestones=(1, ["read the circuits", "match the old IDs", "the dry run list", "the real run", "the handover"])),
    dict(name="vendor_contacts", title="Vendor contact list", jira="", days=4, ticket=OPEN_TICKET,
         now="Collect the missing phone numbers", next="Ask the NOC lead for the list"),
    dict(name="capacity_chart", title="Weekly capacity chart", jira="", days=21, next="Write the requirements"),
    dict(name="DEMO-150", title="Alarm digest", repo=True, days=0,
         milestones=(0, ["read the alarm file", "the daily digest"])),
    dict(name="DEMO-152", title="Site list refresh", repo=True, days=0,
         milestones=(1, ["read the site list", "the weekly refresh", "the handover"])),
]
COMPLETED = [
    ("DEMO-088", "Fiber outage summary", "DEMO-088", "2026-12-14 — The report runs every Monday at 07:00. Dana checked the first two."),
    ("DEMO-073", "VLAN name checker", "DEMO-073", "2026-12-02 — The script is in PROD_SCRIPTS. Three sites checked, no wrong name left."),
    ("old_ticket_archive", "Old ticket archive", "", "2026-11-20 — 412 tickets moved, the list sent to the team."),
]
TODOS = ("- [ ] (high) Send the firewall request for the backup job\n- [ ] (high) Answer Dana about the column list\n"
         "- [ ] Book the change window for Friday\n- [ ] Ask Maya for the March circuit file\n"
         "- [ ] Read the new backup policy\n- [ ] Clean the old test folders\n"
         "- [x] Send the port audit list\n- [x] Renew the lab VPN login\n")
IDEAS = ("## 2026-12-19 · Daily link-flap digest\nOne email at 07:00 with the ports that flapped more than 5 "
         "times in a day.\n\n## 2026-12-16 · One page for all site contacts\nWho to call per site, taken from the vendor "
         "list and the on-call sheet.\n\n## 2026-12-10 · Check config drift before every change\n")
# (kind, who, where, tags, text, minutes ago)
SLACK = [
    ("mention", "Priya R.", "#demo-team", ["DEMO-118"], "@you the firewall rule is in, can you run the backup again?", 4),
    ("mention", "Tom L.", "#demo-changes", [], "@you is the port audit done for Friday?", 60),
    ("dm", "Dana K.", "DM", [], "Northeast markets only. Can you confirm the columns today?", 12),
    ("dm", "Maya L.", "group DM", [], "Sharing the March circuit file in a minute.", 120),
]


# The smallest picture there is (one see-through dot), for the card's raw\ folder.
ONE_DOT_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def git(repo, *args, when=None):
    """One git command in a made-up repo. when = the commit's date (a datetime)."""
    env = dict(os.environ)
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when.strftime("%Y-%m-%dT%H:%M:%S")
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Sample", "-c", "user.email=sample@example.com", *args],
                   capture_output=True, text=True, check=True, env=env)


def requirements(ticked, names, closed):
    lines = [f"- [{'x' if i < ticked else ' '}] M{i + 1} — {name}" for i, name in enumerate(names)]
    return OPEN_TICKET + "\n".join(lines) + "\n" + (CLOSED if closed else "")


def touch(folder, when):
    """Give every file in a folder the same age, so the row says "3 days ago" (hidden files are not looked at)."""
    stamp = when.timestamp()
    for path in folder.rglob("*"):
        if path.is_file() and ".git" not in path.parts:
            os.utime(path, (stamp, stamp))


def make_project(brain, work, clock, name, title, priority="normal", jira=None, repo=False, branch="", unsaved=0,
                 behind=False, days=0, goal="A made-up goal.", milestones=None, closed=False, ticket="", pending="",
                 my_blocker="", tags="", last=(), files=(), **handoff):
    """One open project: its brain folder, and its repo when it has one. clock = the time now; handoff = the
    words under Now working on (now=) and Next up (next=) of a project with no milestones."""
    when = clock - timedelta(days=days)
    folder = brain_projects.new_project(brain, name, title, goal, jira=name if jira is None else jira)
    fields = {"priority": priority, "tags": tags, "my_blocker": my_blocker}
    brain_projects.set_overview(folder, {key: value for key, value in fields.items() if value})
    if milestones:
        (folder / brain_projects.REQUIREMENTS).write_text(requirements(*milestones, closed), encoding="utf-8")
    elif ticket:
        (folder / brain_projects.REQUIREMENTS).write_text(ticket, encoding="utf-8")
    if milestones or handoff or last or pending:
        working = pending or handoff.get("now", "")
        lines = "\n".join(f"- {line}" for line in last) or f"- {when:%Y-%m-%d} — made-up line"
        (folder / brain_projects.HANDOFF).write_text(
            HANDOFF.format(name=name, now=working, next=handoff.get("next", ""), last=lines), encoding="utf-8")
    for file in files:              # the card's meetings, drafts and raw files
        (folder / file).parent.mkdir(exist_ok=True)
        if file.endswith(".png"):
            (folder / file).write_bytes(ONE_DOT_PNG)
        else:
            (folder / file).write_text("Made-up text.\n", encoding="utf-8")
    touch(folder, when)
    if repo:
        code = work / name
        code.mkdir()
        git(code, "init", "-q", "-b", "main")
        (code / "job.py").write_text("# made-up job\n", encoding="utf-8")
        git(code, "add", "job.py")
        git(code, "commit", "-q", "-m", "first", when=when - timedelta(hours=1))       # older than the handoff
        if branch:
            git(code, "checkout", "-q", "-b", branch)
        for number in range(unsaved):
            (code / f"draft_{number + 1}.py").write_text("# not committed yet\n", encoding="utf-8")
        touch(code, when)
        if behind:      # the handoff is older than the newest commit: the red "notes are behind" label
            old = (when - timedelta(days=1)).timestamp()
            os.utime(folder / brain_projects.HANDOFF, (old, old))


def make_brain(root, now):
    """(brain, work_repos) in root, holding what the mock-up shows."""
    brain, work = root / "brain", root / "work_repos"
    brain.mkdir()
    work.mkdir()
    (brain / second_brain.INDEX).write_text(second_brain.starter_index(), encoding="utf-8")
    for one in PROJECTS:
        make_project(brain, work, now, **one)
    for name, title, jira, ended in COMPLETED:
        folder = brain_projects.new_project(brain, name, title, "A made-up goal.", jira=jira)
        (folder / brain_projects.HANDOFF).write_text(
            HANDOFF.format(name=name, now="", next="", last=f"- {ended}"), encoding="utf-8")
        second_brain.move_project_folder(brain, name, True)
    (brain / todos.TODO_FILE).write_text(f"{todos.HEADER}\n\n{TODOS}", encoding="utf-8")
    (brain / ideas.IDEA_FILE).write_text(f"{ideas.HEADER}\n\n{IDEAS}", encoding="utf-8")
    return brain, work


class SampleSlack:
    """Stands in for the running Slack part: a real Inbox with the mock-up's four messages. Starts no threads."""

    def __init__(self, now):
        self.inbox = slack_inbox.Inbox()
        for number, (kind, who, where, tags, text, minutes) in enumerate(SLACK):
            ts = f"{now.timestamp() - minutes * 60:.6f}"
            channel = f"C0SAMPLE{number}"
            self.inbox.add({"kind": kind, "channel": channel, "ts": ts, "tags": tags, "thread": None, "who": who,
                            "where": where, "convo": who, "text": text, "link": "#"})

    def status(self):
        return {"state": "connected", "message": "", "mode": "instant", **self.inbox.summary(datetime.now())}


def no_claude():
    raise RuntimeError("The sample app has no Claude. Ask in the real app (python app.py).")


def main():
    root = Path(tempfile.mkdtemp(prefix="wa-mockup-sample-"))
    now = datetime.now()
    try:
        brain, work = make_brain(root, now)
        app = create_app(brain, jira_url="https://jira.example.com", work_repos_folder=str(work), claude=no_claude,
                         slack=SampleSlack(now), home=root)
        print(f"The mock-up's made-up data is in {root} (removed when this stops).")
        print(f"The page: http://127.0.0.1:{PORT}  Ctrl+C stops it.")
        sys.stdout.flush()
        app.run(host="127.0.0.1", port=PORT, debug=False)
    finally:
        time.sleep(0.2)             # git on Windows may still hold a file for a moment
        shutil.rmtree(root, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
