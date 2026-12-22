"""M4 of the brain-first redesign: the plugin runs four hooks (session start and three guards), and the gates leave.

Every test builds a made-up brain, a made-up Work Assistant folder (its settings.ini) and, where it needs one, a
made-up repo with real git in tmp_path. The hooks are sent their events through door.py's main, as Claude Code does.
"""
import io
import json
import subprocess
import sys
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "ticket-flow"
sys.path.insert(0, str(PLUGIN / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

import door  # noqa: E402
import guards  # noqa: E402
import old_layout_sample  # noqa: E402
import session_start  # noqa: E402

NOW = datetime(2026, 12, 19, 14, 30, tzinfo=timezone.utc)      # 09:30 in New York, on any laptop's clock
STAMP = "12/19/2026 09:30 EST"

INDEX = """# Second brain: index

## paths
Holds: folders and shares: what is in each one.
- [Prod share | prod](paths/prod.md): the Z: share where the jobs run

## session_handoffs
Holds: one page per Claude session.
{handoffs}
"""

HANDOFF = """# late-orders: handoff

## Now working on
M2 — email the report

## Next up
M3 — the hourly job

## Last update
- 2026-12-18 — M1 ticked, 6 tests pass
- 2026-12-10 — plan approved

## Parked
Ask Dana about the old csv format
"""

REQUIREMENTS = """# late-orders — requirements

## Milestones
- [x] M1 — read the orders file · Done when: 6 tests pass
- [ ] M2 — email the report · Done when: 3 tests pass
- [ ] M3 — the hourly job · Done when: user check

## The ticket, as pasted (never change)
Please send the late orders every hour. - [ ] M9 — not a real milestone
"""


def handoff_line(day, hour):
    return (f"- [Session handoff 12/{day:02d}/2026 {hour:02d}:00 EST](session_handoffs/"
            f"handoff-12-{day:02d}-2026_{hour:02d}00_EST.md): 12/{day:02d}/2026 {hour:02d}:00 EST: session {day}")


def git(folder, *args):
    subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True)


@pytest.fixture
def setup(tmp_path):
    """(home, brain, work_repos): a Work Assistant folder whose settings.ini names a made-up brain and work_repos."""
    brain, work_repos, home = tmp_path / "brain", tmp_path / "work_repos", tmp_path / "wa"
    for folder in (brain / "projects", work_repos, home):
        folder.mkdir(parents=True)
    (brain / "index.md").write_text(INDEX.format(handoffs=handoff_line(17, 22)), encoding="utf-8")
    (home / "settings.ini").write_text(f"brain_folder={brain}\nwork_repos_folder={work_repos}\n", encoding="utf-8")
    return home, brain, work_repos


def make_repo(work_repos, name="late-orders"):
    repo = work_repos / name
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    (repo / "app.py").write_text("print('hi')\n", encoding="utf-8")
    git(repo, "add", "app.py")
    git(repo, "commit", "-q", "-m", "first")
    return repo


def brain_project(brain, name="late-orders"):
    folder = brain / "projects" / name
    folder.mkdir()
    (folder / "overview.md").write_text("---\ntitle: Late orders\n---\n\n## Goal\nSend them.\n", encoding="utf-8")
    (folder / "handoff.md").write_text(HANDOFF, encoding="utf-8")
    (folder / "requirements.md").write_text(REQUIREMENTS, encoding="utf-8")
    (folder / "decisions.md").write_text("# decisions\n", encoding="utf-8")
    return folder


def send(event, home, tmp_path):
    """Send one hook event through door.py. Returns (exit code, the JSON answer or None, Claude's folder)."""
    out, claude = io.StringIO(), tmp_path / "claude"
    code = door.main(stdin=io.StringIO(json.dumps(event)), env={"CLAUDE_CONFIG_DIR": str(claude)},
                     home=home, out=out, err=io.StringIO())
    return code, (json.loads(out.getvalue()) if out.getvalue().strip() else None), claude


def denied(answer):
    inner = (answer or {}).get("hookSpecificOutput") or {}
    return inner.get("permissionDecisionReason", "") if inner.get("permissionDecision") == "deny" else ""


def bash(command, cwd="/tmp"):
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": cwd, "tool_input": {"command": command}}


def powershell(command, cwd="C:\\work"):
    """Claude Code on Windows can have a PowerShell tool next to Bash, or in place of it."""
    return {**bash(command, cwd), "tool_name": "PowerShell"}


# ---------- hooks.json ----------

def test_hooks_json_runs_only_session_start_and_three_guards():
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert set(hooks) == {"SessionStart", "PreToolUse"}
    assert [group.get("matcher") for group in hooks["SessionStart"]] == [None]
    assert sorted(group["matcher"] for group in hooks["PreToolUse"]) == ["Bash|PowerShell",
                                                                          "Write|Edit|MultiEdit|NotebookEdit"]
    for groups in hooks.values():
        for group in groups:
            assert [hook["args"] for hook in group["hooks"]] == [["${CLAUDE_PLUGIN_ROOT}/scripts/door.py"]]


# ---------- session start ----------

def test_session_start_hands_the_time_and_the_brain_index(setup, tmp_path):
    home, brain, _ = setup
    text = session_start.text(tmp_path, home, NOW)
    assert f"Now: {STAMP}" in text
    assert str(brain) in text
    assert "- [Prod share | prod](paths/prod.md): the Z: share where the jobs run" in text
    assert "session 17" in text


def test_only_the_last_10_session_handoffs_are_handed(setup, tmp_path):
    home, brain, _ = setup
    lines = "\n".join(handoff_line(day, 10) for day in range(1, 13))
    (brain / "index.md").write_text(INDEX.format(handoffs=lines), encoding="utf-8")
    text = session_start.text(tmp_path, home, NOW)
    assert "session 12" in text and "session 3" in text
    assert "session 2:" not in text.replace("session 12", "")
    assert "2 older handoffs" in text


def test_a_long_index_is_handed_as_the_folder_map(setup, tmp_path):
    home, brain, _ = setup
    pages = "\n".join(f"- [Page {n}](paths/page-{n}.md): what page {n} holds, in a long line" for n in range(150))
    (brain / "index.md").write_text(INDEX.format(handoffs=handoff_line(17, 22)).replace(
        "- [Prod share", pages + "\n- [Prod share"), encoding="utf-8")
    text = session_start.text(tmp_path, home, NOW)
    assert "folder map" in text
    assert "- paths/ (151 pages; over 20: split it into subfolders): folders and shares: what is in each one." in text
    assert "page-7.md" not in text
    assert "session 17" in text


def test_session_start_lists_the_open_todos_numbered(setup, tmp_path):
    home, brain, _ = setup
    (brain / "todos.md").write_text("# To do\n\n- [ ] call the vendor\n- [x] send the report\n- [ ] (high) fix "
                                    "the job\n", encoding="utf-8")
    text = session_start.text(tmp_path, home, NOW)
    assert "1. call the vendor\n2. (high) fix the job" in text
    assert "send the report" not in text
    assert "show the user this numbered To do list and ask which one to work on" in text


def team_words(text):
    return [line for line in text.splitlines() if line.startswith("Team words:")]


def test_session_start_names_the_glossary_when_the_brain_has_one(setup, tmp_path):
    home, brain, _ = setup
    (brain / "GLOSSARY.md").write_text("# Team words\n\n- **Late order**: an order past its due day.\n", encoding="utf-8")
    text = session_start.text(tmp_path, home, NOW)
    assert team_words(text) == [f"Team words: {brain / 'GLOSSARY.md'}"]
    assert "Late order" not in text                             # the page is named, not handed


def test_session_start_names_no_glossary_when_the_brain_has_none(setup, tmp_path):
    home, _, _ = setup
    assert team_words(session_start.text(tmp_path, home, NOW)) == []


def test_in_a_repo_session_start_hands_the_short_parts(setup):
    home, brain, work_repos = setup
    repo = make_repo(work_repos)
    folder = brain_project(brain)
    (folder / "handoff.md").write_text(HANDOFF, encoding="utf-8")       # newer than the commit: not behind
    text = session_start.text(repo / "app.py", home, NOW).replace("\\", "/")
    assert "projects/late-orders/" in text
    assert "Now working on: M2 — email the report" in text
    assert "Next up: M3 — the hourly job" in text
    assert "Last update: 2026-12-18 — M1 ticked, 6 tests pass" in text
    assert "- [ ] M2 — email the report · Done when: 3 tests pass\n- [ ] M3 — the hourly job" in text
    assert "decisions.md" in text and "overview.md" in text
    assert "Notes behind" not in text


def test_the_short_parts_leave_out_the_rest_of_the_pages(setup):
    home, brain, work_repos = setup
    repo = make_repo(work_repos)
    brain_project(brain)
    text = session_start.text(repo, home, NOW)
    assert "Ask Dana about the old csv format" not in text
    assert "Please send the late orders" not in text
    assert "M9" not in text
    assert "M1 — read the orders file" not in text
    assert "plan approved" not in text


def test_a_repo_found_by_the_overview_repo_line(setup, tmp_path):
    home, brain, _ = setup
    repo = make_repo(tmp_path, "elsewhere")
    folder = brain_project(brain, "orders-job")
    (folder / "overview.md").write_text(f"---\ntitle: Orders\nrepo: {repo}\n---\n\n## Goal\nx\n", encoding="utf-8")
    text = session_start.text(repo, home, NOW).replace("\\", "/")
    assert "projects/orders-job/" in text
    assert "Now working on: M2 — email the report" in text


def test_in_a_repo_with_no_brain_folder_session_start_says_so(setup):
    home, brain, work_repos = setup
    repo = make_repo(work_repos)
    text = session_start.text(repo, home, NOW).replace("\\", "/")
    assert "The repo late-orders has no brain folder projects/late-orders/" in text
    assert "Now working on" not in text


def test_notes_behind_are_named_with_the_offer_and_nothing_is_refused(setup, tmp_path):
    home, brain, work_repos = setup
    folder = brain_project(brain)
    old = datetime(2026, 1, 1).timestamp()
    os.utime(folder / "handoff.md", (old, old))
    repo = make_repo(work_repos)
    text = session_start.text(repo, home, NOW)
    assert "Notes behind: handoff.md is older than the newest commit" in text
    assert "offer to write the missing Last update lines from the commits" in text
    code, answer, _ = send({"hook_event_name": "SessionStart", "cwd": str(repo)}, home, tmp_path)
    assert code == 0 and not denied(answer)
    assert "Notes behind" in answer["hookSpecificOutput"]["additionalContext"]


def test_what_the_check_says_about_this_repo_is_handed(setup):
    home, brain, work_repos = setup
    folder = brain_project(brain)
    repo = make_repo(work_repos)
    (repo / "tracking_log.md").write_text("old notes\n", encoding="utf-8")
    make_repo(work_repos, "other-repo")              # the check names it too, but it is not this repo
    text = session_start.text(repo, home, NOW)
    assert "still holds tracking_log.md" in text
    assert "other-repo" not in text
    assert folder.is_dir()


def test_outside_a_repo_no_project_part_is_handed(setup, tmp_path):
    home, brain, _ = setup
    brain_project(brain)
    plain = tmp_path / "plain"
    plain.mkdir()
    text = session_start.text(plain, home, NOW)
    assert "Now working on" not in text
    assert "brain folder projects" not in text
    assert f"Now: {STAMP}" in text


def test_the_whole_text_stays_under_10000_characters(setup):
    home, brain, work_repos = setup
    pages = "\n".join(f"- [Page {n}](paths/page-{n}.md): " + "x" * 90 for n in range(300))
    handoffs = "\n".join(handoff_line(day, hour) + " " + "y" * 300 for day in range(1, 29) for hour in (9, 21))
    (brain / "index.md").write_text(INDEX.format(handoffs=handoffs).replace("- [Prod share", pages + "\n- [Prod"),
                                    encoding="utf-8")
    (brain / "todos.md").write_text("".join(f"- [ ] todo {n} " + "z" * 200 + "\n" for n in range(80)),
                                    encoding="utf-8")
    repo = make_repo(work_repos)
    folder = brain_project(brain)
    (folder / "handoff.md").write_text(HANDOFF.replace("M2 — email the report", "w" * 3000), encoding="utf-8")
    text = session_start.text(repo, home, NOW)
    assert len(text) < 10_000
    assert text.startswith(f"Now: {STAMP}")


def test_no_brain_folder_setting_makes_session_start_say_what_to_fix(setup, tmp_path):
    home, _, _ = setup
    (home / "settings.ini").write_text("work_repos_folder=x\n", encoding="utf-8")
    text = session_start.text(tmp_path, home, NOW)
    assert f"Now: {STAMP}" in text
    assert "settings.ini has no brain_folder= line: add one" in text


# ---------- session start makes the brain, and upgrades an old one (M8c) ----------

TEN_CATEGORIES = ["apis", "servers", "paths", "people", "libraries", "utils", "projects", "completed_projects",
                  "retro_issues", "ui_references"]
NEW_BRAIN = "A new, empty brain was made at"


def headings(index_text):
    """The `## ` headings of an index text, in order (tests/test_old_layout_sample.py uses it too)."""
    return [line[3:].strip() for line in index_text.splitlines() if line.startswith("## ")]


def old_brain(brain):
    """The work laptop's 0.2.10 brain (the sample tool's index and its 2 pages); one page saved on Windows (\\r\\n).
    Gives {page: its bytes}."""
    pages = {}
    for rel, content in old_layout_sample.BRAIN_PAGES.items():
        page = brain / rel
        page.parent.mkdir(parents=True, exist_ok=True)
        pages[page] = (content.replace("\n", "\r\n") if rel.startswith("people/") else content).encode("utf-8")
        page.write_bytes(pages[page])
    (brain / "index.md").write_bytes(old_layout_sample.OLD_INDEX.encode("utf-8"))
    return pages


def session_text(home, cwd, tmp_path):
    code, answer, _ = send({"hook_event_name": "SessionStart", "cwd": str(cwd)}, home, tmp_path)
    assert code == 0
    return answer["hookSpecificOutput"]["additionalContext"]


def test_session_start_makes_a_missing_brain_whose_parent_is_there(tmp_path):
    home, brain = tmp_path / "wa", tmp_path / "Desktop" / "_2nd_brain"
    home.mkdir()
    brain.parent.mkdir()
    (home / "settings.ini").write_text(f"brain_folder={brain}\n", encoding="utf-8")
    text = session_text(home, tmp_path, tmp_path)
    index = (brain / "index.md").read_text(encoding="utf-8")
    assert headings(index) == TEN_CATEGORIES
    assert all((brain / name).is_dir() for name in TEN_CATEGORIES)
    assert "can't be found" not in text
    assert "## ui_references" in text and str(brain) in text
    assert (f"{NEW_BRAIN} {brain}: if your facts are in another folder, point brain_folder= in settings.ini at it, "
            "then start a new session.") in text
    assert NEW_BRAIN not in session_text(home, tmp_path, tmp_path)      # said once, at the start that made it


def test_session_start_gives_an_old_brain_the_new_categories_and_keeps_every_page(tmp_path):
    home, brain = tmp_path / "wa", tmp_path / "work_jira" / "_2nd_brain"
    home.mkdir()
    pages = old_brain(brain)
    (home / "settings.ini").write_text(f"brain_folder={brain}\n", encoding="utf-8")
    text = session_text(home, tmp_path, tmp_path)
    index = (brain / "index.md").read_text(encoding="utf-8")
    for name in ("projects", "retro_issues", "ui_references"):
        assert (brain / name).is_dir()
        assert f"## {name}" in index
    assert all(line in index.splitlines() for line in old_layout_sample.OLD_INDEX.splitlines() if line.strip())
    assert all(page.read_bytes() == data for page, data in pages.items())
    assert "## retro_issues" in text and "owns the sample orders feed" in text
    assert NEW_BRAIN not in text


def test_session_start_with_a_brain_it_cannot_upgrade_still_starts(tmp_path, monkeypatch):
    home, brain = tmp_path / "wa", tmp_path / "work_jira" / "_2nd_brain"
    home.mkdir()
    old_brain(brain)
    (home / "settings.ini").write_text(f"brain_folder={brain}\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(REPO))
    import second_brain

    def refuse(folder):
        raise second_brain.BrainError("Couldn't add the new folders to index.md (locked): close it in other "
                                      "programs; the hook tries again next session.")
    monkeypatch.setattr(second_brain, "add_categories", refuse)
    text = session_text(home, tmp_path, tmp_path)
    assert text.startswith("Now: ")
    assert "Couldn't add the new folders to index.md (locked): close it in other programs" in text
    assert "owns the sample orders feed" in text


# ---------- the git guards ----------

@pytest.mark.parametrize("command", [
    "git push --force", "git push -f origin main", "git push --force-with-lease", "git push origin +main",
    "git push -uf origin x", "git -C some/dir push -f", "cd x && git push --force",
    "(git push -f)", "(cd x && git push --force)", "git push origin $(git branch --show-current) --force",
    "grep '<<<<<<< HEAD' app.py\ngit push -f",
    "(\ncat > notes.md <<'EOF'\nhi\nEOF\ngit add notes.md && git push --force origin main\n)",
    "(cd sub && git commit -m \"$(cat <<'EOF'\nhi\nEOF\n)\" && git push --force origin main)",
    "# a note (one\ngit push -f", 'echo "$(echo "a # b")" && git push -f', "(git push -f) # a note",
    "# don't wait for the checks\ngit push -f origin main", "git status # don't wait\ngit push -f",
    'echo "$(echo "a # b")" && (git push -f)', "echo a#b; git push -f", "echo ${#name}; git push -f", "echo a\\ #b; git push -f",
    "echo '# x' && git push -f",
    "r=${line%% #*}; git push -f", 'while read -r line; do r=${line%% #*}; git -C "$r" push -f; done < repos.txt',
    'echo "`echo "a # b"`" && git push -f', "cat <<< EOF\ndon't\nEOF\ngit push -f"])
def test_a_force_push_is_refused(command):
    assert guards.force_push(command)


@pytest.mark.parametrize("command", ["# by name; git add . is refused\ngit add app.py"])
def test_a_git_word_after_a_mark_in_a_bash_comment_stays_refused(command):
    """On purpose: a Bash command is read with its comments and without them, and either reading can refuse. The
    price is this harmless command; the gain is that no mistake in finding a comment lets a force push through."""
    assert guards.adds_all(command)


@pytest.mark.parametrize("command", ["git push", "git push -u origin rebuild/brain-first", "git push origin main",
                                     "# plain push (git push -f is refused)\ngit push",
                                     "(cd x && git push) # not (git push -f)"])
def test_a_plain_push_goes_through(command):
    assert guards.force_push(command) == ""


@pytest.mark.parametrize("command", [
    "git add .", "git add -A", "git add --all", "git add *", "git commit -a -m x", "git commit -am 'save'",
    "git add app.py && git add .", "git add ./*", "(git add .)", "# it's all\ngit add ."])
def test_git_add_dot_and_add_all_are_refused(command):
    assert guards.adds_all(command)


@pytest.mark.parametrize("command", ["git add app.py tests/test_app.py", "git commit -m 'add all of it'",
                                     "git add ./app.py", "# name the files (git add . is refused)\ngit add app.py"])
def test_git_add_by_name_goes_through(command):
    assert guards.adds_all(command) == ""


@pytest.mark.parametrize("command", [
    'git commit -m "never git push -f here"', "echo git push --force", "git commit -m 'git add .'",
    "cat <<'EOF' > notes.txt\ngit push --force\ngit add .\nEOF", 'git commit -m "$(cat <<\'EOF\'\ngit add -A\nEOF\n)"'])
def test_a_git_word_inside_a_message_or_heredoc_is_not_a_command(command):
    assert guards.force_push(command) == ""
    assert guards.adds_all(command) == ""


# ---------- the secret guard ----------

SECRET = "the vendor login: password: Summer2026!"


def write(path, content):
    return {"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": "/tmp",
            "tool_input": {"file_path": str(path), "content": content}}


def edit(path, new):
    return {"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": "/tmp",
            "tool_input": {"file_path": str(path), "old_string": "x", "new_string": new}}


def test_a_secret_shaped_value_written_into_the_brain_is_refused(tmp_path):
    brain = tmp_path / "brain"
    assert guards.secret_in_brain(write(brain / "apis" / "vendor.md", SECRET), brain)
    assert guards.secret_in_brain(edit(brain / "apis" / "vendor.md", SECRET), brain)
    multi = {"hook_event_name": "PreToolUse", "tool_name": "MultiEdit", "tool_input": {
        "file_path": str(brain / "x.md"), "edits": [{"old_string": "a", "new_string": "ok"},
                                                     {"old_string": "b", "new_string": SECRET}]}}
    assert guards.secret_in_brain(multi, brain)


def test_the_same_value_outside_the_brain_goes_through(tmp_path):
    brain = tmp_path / "brain"
    assert guards.secret_in_brain(write(tmp_path / "repo" / "notes.md", SECRET), brain) == ""
    assert guards.secret_in_brain(write(tmp_path / "brain-old" / "x.md", SECRET), brain) == ""
    assert guards.secret_in_brain(bash(f"echo '{SECRET}' > {tmp_path / 'repo' / 'x.md'}"), brain) == ""


@pytest.mark.parametrize("value", ["password: <ask the lead>", "password=$TOKEN", "token: ${VAULT_TOKEN}"])
def test_a_placeholder_is_no_secret(tmp_path, value):
    brain = tmp_path / "brain"
    assert guards.secret_in_brain(write(brain / "apis" / "vendor.md", value), brain) == ""


def test_a_shell_command_that_writes_a_secret_into_the_brain_is_refused(tmp_path):
    brain = tmp_path / "brain"
    assert guards.secret_in_brain(bash(f"echo '{SECRET}' >> {brain / 'apis' / 'vendor.md'}"), brain)
    assert guards.secret_in_brain(bash(f"echo 'password: <ask>' >> {brain / 'apis' / 'vendor.md'}"), brain) == ""


def test_a_shell_command_run_inside_the_brain_is_judged(tmp_path):
    brain = tmp_path / "brain"
    assert guards.secret_in_brain(bash(f"echo '{SECRET}' >> apis/vendor.md", cwd=str(brain)), brain)
    assert guards.secret_in_brain(bash(f"echo '{SECRET}' >> x.md", cwd=str(brain / "apis")), brain)
    assert guards.secret_in_brain(bash(f"echo '{SECRET}' >> x.md", cwd=str(tmp_path / "repo")), brain) == ""


@pytest.mark.parametrize("spelling", ["$HOME/{rest}", "${{HOME}}/{rest}", '"$HOME/{rest}"', "$env:USERPROFILE\\{win}",
                                      "%USERPROFILE%\\{win}"])
def test_a_brain_path_written_with_the_home_variable_is_judged(spelling):
    brain = Path.home() / "Desktop" / "_2nd_brain"
    target = spelling.format(rest="Desktop/_2nd_brain/apis/x.md", win="Desktop\\_2nd_brain\\apis\\x.md")
    assert guards.secret_in_brain(bash(f"echo '{SECRET}' >> {target}"), brain)
    other = spelling.format(rest="Desktop/other/x.md", win="Desktop\\other\\x.md")
    assert guards.secret_in_brain(bash(f"echo '{SECRET}' >> {other}"), brain) == ""


def test_a_windows_path_and_capitals_still_name_the_brain():
    brain = Path(r"C:\Users\me\Desktop\_2nd_brain")
    assert guards.secret_in_brain(write(r"c:\users\ME\desktop\_2ND_BRAIN\apis\vendor.md", SECRET), brain)
    assert guards.secret_in_brain(write("C:/Users/me/Desktop/_2nd_brain/apis/vendor.md", SECRET), brain)
    assert guards.secret_in_brain(bash(f"Add-Content C:\\USERS\\me\\Desktop\\_2nd_brain\\x.md '{SECRET}'"), brain)
    assert guards.secret_in_brain(write(r"C:\Users\me\Desktop\other\x.md", SECRET), brain) == ""


# ---------- the same guards on Claude's PowerShell tool ----------

@pytest.mark.parametrize("command", [
    "git push -f", "cd C:\\work\\repo\\; git push --force", 'Set-Location "C:\\my repo\\"; git push -f origin main',
    "git add app.py; if ($?) { git push -f }", "git push `\n  --force", "git push `\r\n  --force",
    '& "C:\\Program Files\\Git\\cmd\\git.exe" push -f', "C:\\Git\\cmd\\git.exe push -f",
    "git push origin ${branch} --force", "git -C ${repo} push -f", "git push origin HEAD@{0} --force",
    "$out = git push --force 2>&1", "$out=git push -f", "[string]$out = git push -f", "$all += git push -f",
    'Write-Output "5`" pipe"; git push -f', 'Write-Output "a ""b"; git push -f"" c"; git push -f',
    "# don't wait\ngit push -f", "Select-String -Path app.py -Pattern '<<<<<<< HEAD'\ngit push -f",
    'git commit -m @"\nsay "hi\n"@; git push -f',
    "(git push -f)", "$out = (git push --force)", "git push origin $(git branch --show-current) --force",
    "foreach ($r in $repos) { git -C $r push -f }", "git push origin main <# note #> --force",
    "<# two\nlines #> git push -f", "[string] $out = git push -f", "$a = $b = git push -f", "$out =git push -f",
    'Write-Output "$(Write-Output "a # b")"; git push -f', "Write-Output `# x; git push -f",
    "cd C:\\work\\repo\\ # it's the clone\nif ($?) { git push -f }"])
def test_a_force_push_through_powershell_is_refused(setup, tmp_path, command):
    assert "force push" in denied(send(powershell(command), setup[0], tmp_path)[1])


@pytest.mark.parametrize("command", ["git add .", "git add .\\", "git add -A; git commit -m x", "git commit -am 'save'",
                                     "if (Test-Path x) { git add . }", "git -C ${repo} add .", "$null = git add .",
                                     "[void](git add .)", "git add .\\*"])
def test_adding_every_file_through_powershell_is_refused(setup, tmp_path, command):
    assert "name the files" in denied(send(powershell(command), setup[0], tmp_path)[1])


@pytest.mark.parametrize("command", [
    "git push origin main", "# by name; git add . is refused\ngit add app.py",
    "git add .\\app.py tests\\test_app.py", "Get-ChildItem -Force", "git stash show stash@{0}",
    'git commit -m "never git push -f here"', "git commit -m @'\nit's text:\ngit push -f\ngit add .\n'@",
    "Write-Output 'git add .'", 'git commit -m "refuse `"git commit -a`" too"', "git add ${file}",
    'git commit -m "refuse ""git commit -a"" too"', "$out = git status", "<# git push -f #> git push",
    "git add (Get-Item app.py -Force)",
    'git commit -m "a note (git push -f)"', 'git commit -m @"\nsay "hi: git add .\n"@', "# git push -f"])
def test_a_harmless_powershell_command_goes_through(setup, tmp_path, command):
    assert send(powershell(command), setup[0], tmp_path)[1] is None


def test_a_secret_written_into_the_brain_through_powershell_is_refused(setup, tmp_path):
    home, brain, _ = setup
    page = brain / "apis" / "vendor.md"
    assert "second brain" in denied(send(powershell(f"Add-Content '{page}' '{SECRET}'"), home, tmp_path)[1])
    assert "second brain" in denied(send(powershell(f"Add-Content x.md '{SECRET}'", str(brain)), home, tmp_path)[1])
    in_home = Path.home() / "Desktop" / "made_up_brain"
    for start in ("$env:USERPROFILE", "${env:USERPROFILE}"):
        event = powershell(f'Add-Content "{start}\\Desktop\\made_up_brain\\apis\\x.md" \'{SECRET}\'')
        assert guards.secret_in_brain(event, in_home), start
    assert send(powershell(f"Add-Content C:\\repo\\x.md '{SECRET}'"), home, tmp_path)[1] is None


# ---------- the door ----------

def test_a_refusal_says_what_to_do_in_plain_english(setup, tmp_path):
    home, brain, _ = setup
    for event in (bash("git push --force"), bash("git add ."), write(brain / "apis" / "x.md", SECRET)):
        code, answer, _ = send(event, home, tmp_path)
        reason = denied(answer)
        assert code == 0 and answer["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
        assert reason.count(". ") <= 1 and reason.endswith(".")          # one sentence
        assert any(word in reason for word in ("instead", "name the files", "push without"))
    code, answer, _ = send(bash("git add app.py"), home, tmp_path)
    assert code == 0 and answer is None


def test_a_crash_in_a_hook_refuses_nothing_and_is_logged(setup, tmp_path):
    home, _, _ = setup
    code, answer, claude = send({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": ["x"]},
                                home, tmp_path)
    assert code == 0 and not denied(answer)
    log = (claude / "state" / "ticket-flow-errors.log").read_text(encoding="utf-8")
    assert "Traceback" in log and "PreToolUse" in log
    code, answer, _ = send({"hook_event_name": "SessionStart", "cwd": 42}, home, tmp_path)
    assert code == 0 and not denied(answer)


def test_a_crash_on_a_powershell_command_refuses_nothing_and_is_logged(setup, tmp_path):
    code, answer, claude = send({"hook_event_name": "PreToolUse", "tool_name": "PowerShell", "tool_input": ["x"]},
                                setup[0], tmp_path)
    assert (code, answer) == (0, None)
    assert "hook crashed" in (claude / "state" / door.CRASH_LOG_NAME).read_text(encoding="utf-8")


def test_without_the_work_assistant_folder_the_guards_still_run(tmp_path):
    out = io.StringIO()
    code = door.main(stdin=io.StringIO(json.dumps(bash("git push -f"))), env={"CLAUDE_CONFIG_DIR": str(tmp_path)},
                     home=None, out=out, err=io.StringIO())
    assert code == 0 and denied(json.loads(out.getvalue()))


def still_there(path):
    """A file, or a folder that holds a file outside __pycache__. A git pull deletes the tracked files but leaves a
    folder that holds only __pycache__ (seen on Windows, M8b): that folder is a leftover, not the old code."""
    if not path.is_dir():
        return path.exists()
    return any(p.is_file() and "__pycache__" not in p.relative_to(path).parts for p in path.rglob("*"))


def test_the_gates_and_the_old_hooks_are_gone_from_the_plugin():
    gone = ["ticket-flow/scripts/gates", "work_repos_hooks.py", "handoff.py", "dashboard_inbox.py",
            "ticket-flow/startup-note.md", "ticket-flow/skills/ui-standards/scripts/mockup_yes.py", "tests/gates",
            *(f"ticket-flow/scripts/{name}.py" for name in ("swap_handoff", "his_yes", "set_test_command",
                                                             "small_helpers", "doctor_due", "helper_checks",
                                                             "statusline"))]
    assert [name for name in gone if still_there(REPO / name)] == []
    scripts = sorted(path.name for path in (PLUGIN / "scripts").glob("*.py"))
    assert scripts == ["brain_save.py", "door.py", "glue.py", "glue_shim.py", "guards.py", "run_bring_in.py",
                       "run_hook.py", "run_ticket_start.py", "session_start.py"]
