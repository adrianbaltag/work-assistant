"""Browser tests: the real page in a real (hidden) browser, on a real local web server.

The server runs the app on a made-up second brain and a made-up work_repos (tmp_path) and a free port.
Nothing here touches your real notes, the real port 5050 or the network: Claude is a fake that fails if
called, and the browser may only talk to this one local server.
"""
import os
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest
from werkzeug.serving import make_server

import brain_projects
import second_brain
from app import create_app

LONG_ENTRY = ("M7 done: the settings page with its folders, the check, save and reset buttons, the archived "
              "companies moved here from under the table, a backup button with a summary, and an about box "
              "with the version and the data folder. All tests are green, the review passed after two rounds "
              "and every step was checked on screen with made-up data")
LONG_NEXT = ("M9 · Release: the start file for Windows, the start file for the Mac, the script that builds the "
             "release, the guide for the people who install it, and the first release on the download page")
# A project's handoff.md. {now} / {next} = its two sections; the Last update lines are the ones given.
HANDOFF = "# {name}: handoff\n\n## Now working on\n{now}\n\n## Next up\n{next}\n\n## Last update\n{last}\n"
LONG_AGO = 1_500_000_000        # a file time in 2017: older than any commit made in a test


def git(repo, *args, **env):
    """Run one git command in a repo (the commit dates come from env: GIT_COMMITTER_DATE ...)."""
    done = subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
                          capture_output=True, text=True, check=True, env={**os.environ, **env})
    return done.stdout.strip()


def make_repo(repo, date="2020-01-01T12:00:00"):
    """A real git repo with one commit, dated long ago, so a handoff.md written now is never "behind" it."""
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "job.py").write_text("print('hi')\n", encoding="utf-8")
    git(repo, "add", "job.py")
    git(repo, "commit", "-q", "-m", "first", GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    return repo


def project(brain, name, title="", goal="A made-up goal.", now="", next_up="", last="", **fields):
    """projects/NAME/ in the brain: overview.md (+ its index line) and, with now / next_up / last, handoff.md.
    last = the Last update lines (a list, newest first)."""
    folder = brain_projects.new_project(brain, name, title, goal)
    if fields:
        brain_projects.set_overview(folder, fields)
    if now or next_up or last:
        (folder / brain_projects.HANDOFF).write_text(
            HANDOFF.format(name=name, now=now, next=next_up, last="\n".join(last)), encoding="utf-8")
    return folder


@pytest.fixture
def folders(tmp_path):
    """(brain folder, work_repos folder) with three made-up projects.

    DEMO-1  = a personal project (no repo, no requirements.md = an idea): one long and one short Last update
              line, a long Next step.
    DEMO-42 = a project with a repo (work_repos/DEMO-42, a real git repo): its handoff.md gives the dashboard row.
    BAD-1   = a project whose overview.md is saved in the wrong encoding (ANSI instead of UTF-8).
    tmp_path also holds the made-up home folder, where PROD_SCRIPTS is looked for.
    """
    brain, work_repos = tmp_path / "brain", tmp_path / "work_repos"
    brain.mkdir()
    work_repos.mkdir()
    (brain / second_brain.INDEX).write_text(second_brain.starter_index(), encoding="utf-8")
    project(brain, "DEMO-1", "Demo one", now="M8 of 9 · Email alerts", next_up=LONG_NEXT,
            last=[f"- 2025-11-07 — {LONG_ENTRY}", "- 2025-11-06 — M1 ticked"])
    project(brain, "DEMO-42", now="M2 — parse the alarm file", next_up="M3 — email the report",
            last=["- 2025-11-17 — M1 ticked"])
    make_repo(work_repos / "DEMO-42")
    bad = project(brain, "BAD-1")
    (bad / brain_projects.OVERVIEW).write_bytes("---\ntitle: Café\n---\nbody\n".encode("cp1252"))
    return brain, work_repos


@contextmanager
def serve(brain, work_repos):
    """Run the app on a free port of 127.0.0.1 for as long as the `with` block lasts. Gives the address.

    A browser test must never call Claude. The app turns every error into a plain "something went
    wrong" answer, so an error raised by the fake Claude would be swallowed. That is why each call is
    counted here, and the count is checked when the server stops.
    """
    claude_calls = []

    def no_claude():
        claude_calls.append("called")
        raise AssertionError("a browser test must never call Claude")

    # home = the made-up folder too: ✓ Complete must never look for (or make) PROD_SCRIPTS in your real Documents
    app = create_app(brain, work_repos_folder=str(work_repos), claude=no_claude, home=Path(brain).parent)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()           # serve_forever also closes the port when it stops
        thread.join()
    assert not claude_calls, f"a browser test must never call Claude, and this one did ({len(claude_calls)} time(s))"


@pytest.fixture
def live_url(folders):
    """The app on a free port of 127.0.0.1 while the test runs."""
    with serve(*folders) as url:
        yield url


@pytest.fixture
def dash(page, live_url):
    """The dashboard, opened in the browser. Anything that is not this local server is blocked (fonts, etc.).
    A JavaScript error on the page fails the test when it ends."""
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(live_url) else route.abort())
    page.goto(live_url)
    yield page
    assert not errors, f"the page raised a JavaScript error: {errors}"
