"""Tests for the proof checks: tests on stop, reviewer diff and result, Adrian's OK, commit check."""

import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from gate_helpers import commit_all, git, write

import gate_core
import gate_proof
import gates

SCRIPT = Path(gates.__file__)
PASSES = f'"{sys.executable}" -c "pass"'
FAILS = f'"{sys.executable}" -c "raise SystemExit(3)"'
LEAKY = f'"{sys.executable}" -c "print(\'secret-output\'); raise SystemExit(1)"'
COUNTS = f'''"{sys.executable}" -c "open('ran.txt', 'a').write('x')"'''
WRITES_CACHE = (f'''"{sys.executable}" -c "import os, time; os.makedirs('tests/__pycache__', exist_ok=True); '''
                f'''open('tests/__pycache__/t.cpython-310.pyc', 'w').write(str(time.time()))"''')
WRITES_PAGE = f'''"{sys.executable}" -c "import time; open('report.html', 'w').write(str(time.time()))"'''
NO_GIT_VARIABLES =f'''"{sys.executable}" -c "import os, sys; sys.exit(any(k.startswith('GIT_') for k in os.environ))"'''


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)), args=[])


def settings(repo, **fields):
    """Change gates.json and return the loaded config."""
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), **fields}), encoding="utf-8")
    return gate_core.load_config(repo)


def transcript_file(repo):
    return repo.parent / "transcript.jsonl"


def stop_event(repo, session="s1"):
    return {"hook_event_name": "Stop", "session_id": session, "cwd": str(repo), "stop_hook_active": False,
            "transcript_path": str(transcript_file(repo))}


def prompt_event(repo, prompt, prompt_id="p1", session="s1"):
    return {"hook_event_name": "UserPromptSubmit", "session_id": session, "cwd": str(repo), "prompt": prompt,
            "prompt_id": prompt_id, "transcript_path": str(transcript_file(repo))}


def reviewer_event(repo, name, agent_type="code-reviewer", agent="a1", **extra):
    return {"hook_event_name": name, "session_id": "s1", "cwd": str(repo), "agent_id": agent,
            "agent_type": agent_type, **extra}


def handback_event(repo, message, name="PostToolUse", agent_type="code-reviewer", agent="a1"):
    return reviewer_event(repo, name, agent_type, agent, tool_name="SubagentHandback",
                          tool_input={"message": message})


def transcript(repo, *rows):
    transcript_file(repo).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def human_row(prompt_id="p1"):
    return {"type": "user", "promptId": prompt_id, "origin": {"kind": "human"}}


def code_of(repo):
    return gate_proof.code_id(repo, gate_core.load_config(repo))


# ---------- the hash of the code ----------

def test_same_code_gives_the_same_id(repo):
    assert code_of(repo) == code_of(repo)


@pytest.mark.parametrize("name, text", [
    ("app.py", "VALUE = 2\n"),
    ("new.py", "NEW = 1\n"),
    ("tests/test_app.py", "def test_it(): pass\n"),
    ("static/app.css", "p { margin: 0; }\n"),
    ("templates/page.html", "<p>hi</p>\n"),
    ("static/page.js", "const a = 1;\n"),
])
def test_a_code_change_gives_a_new_id(repo, name, text):
    before = code_of(repo)

    write(repo, name, text)

    assert code_of(repo) != before


@pytest.mark.parametrize("name", ["README.md", "scripts/tool.py", "requirements.md", "tracking_log.md",
                                  "tests/__pycache__/test_app.cpython-310.pyc", "__pycache__/app.cpython-310.pyc",
                                  "app.pyc"])
def test_paperwork_exempt_and_cache_files_keep_the_id(repo, name):
    before = code_of(repo)

    write(repo, name, "text\n")

    assert code_of(repo) == before


def test_a_deleted_file_gives_a_new_id(repo):
    before = code_of(repo)

    (repo / "app.py").unlink()

    assert code_of(repo) != before


def test_a_file_git_ignores_keeps_the_id(repo):
    before = code_of(repo)

    write(repo, ".claude/state/left.py", "X = 1\n")

    assert code_of(repo) == before


def test_id_outside_git_logs_why_and_is_none(tmp_path):
    write(tmp_path, ".claude/gates.json", "{}")

    assert code_of(tmp_path) is None
    assert "not a git repository" in log_of(tmp_path)


# ---------- tests on stop ----------

def test_green_tests_are_saved_against_this_code(repo):
    settings(repo, test_command=PASSES)

    fire(stop_event(repo))

    proof = gate_core.read_proof(repo, "tests")
    assert proof == {"code": code_of(repo), "command": PASSES, "result": "green"}
    assert f"NOTED tests green, code {code_of(repo)[:8]}" in log_of(repo)


def test_red_tests_are_flagged_with_the_exit_code(repo):
    settings(repo, test_command=FAILS)

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "tests")["result"] == "red"
    assert "FLAG tests red, exit 3" in log_of(repo)


def test_test_output_never_reaches_the_log(repo):
    settings(repo, test_command=LEAKY)

    fire(stop_event(repo))

    assert "secret-output" not in log_of(repo)


def test_the_tests_run_in_the_project_folder(repo):
    settings(repo, test_command=COUNTS)

    fire(stop_event(repo))

    assert (repo / "ran.txt").is_file()


def test_tests_do_not_rerun_on_the_same_code(repo):
    settings(repo, test_command=COUNTS)

    fire(stop_event(repo))
    fire(stop_event(repo))

    assert (repo / "ran.txt").read_text() == "x"


def test_tests_rerun_after_a_code_change(repo):
    settings(repo, test_command=COUNTS)

    fire(stop_event(repo))
    write(repo, "app.py", "VALUE = 2\n")
    fire(stop_event(repo))

    assert (repo / "ran.txt").read_text() == "xx"


@pytest.mark.parametrize("unfinished", ["not-run", "timed-out"])
def test_a_run_that_did_not_finish_runs_again_on_the_same_code(repo, unfinished):
    settings(repo, test_command=COUNTS)
    gate_core.save_proof(repo, "tests", {"code": code_of(repo), "command": COUNTS, "result": unfinished})

    fire(stop_event(repo))

    assert (repo / "ran.txt").read_text() == "x"
    assert gate_core.read_proof(repo, "tests")["result"] == "green"


def test_fixing_a_broken_test_command_runs_the_tests_on_the_same_code(repo):
    settings(repo, test_command="no-such-program-here")
    fire(stop_event(repo))

    settings(repo, test_command=COUNTS)
    fire(stop_event(repo))

    assert (repo / "ran.txt").read_text() == "x"


def test_a_new_test_command_runs_again_even_after_green(repo):
    settings(repo, test_command=PASSES)
    fire(stop_event(repo))

    settings(repo, test_command=COUNTS)
    fire(stop_event(repo))

    assert (repo / "ran.txt").read_text() == "x"


@pytest.mark.parametrize("command", ["", "   "])
def test_no_test_command_is_flagged_and_nothing_is_saved(repo, command):
    settings(repo, test_command=command)

    fire(stop_event(repo))

    assert "FLAG tests no test_command in gates.json" in log_of(repo)
    assert gate_core.read_proof(repo, "tests") == {}


@pytest.mark.parametrize("command, reason", [
    ("no-such-program-here --flag", "failed to start"),
    ('python -c "unclosed', "failed to start"),
])
def test_a_test_command_that_cannot_start_says_why(repo, command, reason):
    settings(repo, test_command=command)

    fire(stop_event(repo))

    assert f"FLAG tests not-run, {reason}" in log_of(repo)
    assert gate_core.read_proof(repo, "tests")["result"] == "not-run"


def test_tests_that_run_too_long_are_stopped_and_flagged(repo, monkeypatch):
    monkeypatch.setattr(gate_proof, "TEST_TIMEOUT", 0.2)
    settings(repo, test_command=f'"{sys.executable}" -c "import time; time.sleep(30)"')

    fire(stop_event(repo))

    assert "FLAG tests timed-out, stopped after 0.2s" in log_of(repo)
    assert gate_core.read_proof(repo, "tests")["result"] == "timed-out"


def test_stop_outside_git_logs_why_and_runs_no_tests(tmp_path):
    write(tmp_path, ".claude/gates.json", json.dumps({"test_command": COUNTS}))

    fire(stop_event(tmp_path))

    assert not (tmp_path / "ran.txt").exists()
    assert "not a git repository" in log_of(tmp_path)


# ---------- repeats ----------

def test_repeated_findings_are_summed_up_at_stop(repo):
    settings(repo, test_command=PASSES)
    for _ in range(3):
        gate_core.finding(repo, "s1", "FLAG", "ruff", "app.py:1 T201")

    fire(stop_event(repo))

    assert "NOTED repeats ruff app.py:1 T201: seen 3 times this session" in log_of(repo)


def test_a_finding_seen_once_has_no_summary(repo):
    settings(repo, test_command=PASSES)
    gate_core.finding(repo, "s1", "FLAG", "ruff", "app.py:1 T201")

    fire(stop_event(repo))

    assert "repeats" not in log_of(repo)


def test_a_summary_is_not_repeated_until_the_count_grows(repo):
    settings(repo, test_command=PASSES)
    gate_core.finding(repo, "s1", "FLAG", "ruff", "app.py:1 T201")
    gate_core.finding(repo, "s1", "FLAG", "ruff", "app.py:1 T201")

    fire(stop_event(repo))
    fire(stop_event(repo))
    assert log_of(repo).count("seen 2 times") == 1

    gate_core.finding(repo, "s1", "FLAG", "ruff", "app.py:1 T201")
    fire(stop_event(repo))
    assert log_of(repo).count("seen 3 times") == 1


# ---------- reviewer diff ----------

@pytest.fixture
def branch(repo):
    """A project on its own branch, with one committed change."""
    settings(repo, test_command=PASSES)
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/thing")
    write(repo, "app.py", "VALUE = 2\n")
    commit_all(repo)
    return repo


def saved_diff(repo):
    return (repo / ".claude" / "state" / "reviewer.diff").read_text(encoding="utf-8")


def test_reviewer_start_saves_the_diff_since_the_branch_split(branch):
    write(branch, "other.py", "OTHER = 1\n")
    git(branch, "add", "other.py")

    fire(reviewer_event(branch, "SubagentStart"))

    assert "+VALUE = 2" in saved_diff(branch)
    assert "+OTHER = 1" in saved_diff(branch)


def test_saved_diff_includes_new_code_files(branch):
    write(branch, "new.py", "NEW = 1\n")

    fire(reviewer_event(branch, "SubagentStart"))

    assert "+NEW = 1" in saved_diff(branch)


@pytest.mark.parametrize("name", ["deploy.sh", "pyproject.toml", "settings.yaml", "notes.md", "scripts/tool.py",
                                  "data.csv"])
def test_saved_diff_includes_every_ordinary_new_file(branch, name):
    write(branch, name, "some-new-text\n")

    fire(reviewer_event(branch, "SubagentStart"))

    assert "+some-new-text" in saved_diff(branch)
    assert "left out" not in log_of(branch)


@pytest.mark.parametrize("name", [".env", ".env.local", "server.pem", "api.key", "id_rsa", "config/secrets.yaml",
                                  "my_token.txt", "credentials.json", "password.txt", "Secrets.YAML",
                                  "secrets/prod.yaml", "prod.env"])
def test_saved_diff_leaves_out_names_that_look_like_secrets(branch, name):
    write(branch, name, "TOKEN=abc123\n")

    fire(reviewer_event(branch, "SubagentStart"))

    assert "abc123" not in saved_diff(branch)
    assert f"FLAG reviewer-diff left out {name}: looks like a secret" in log_of(branch)


@pytest.mark.parametrize("name", ["auth/password_reset.py", "token_refresh.py", "tests/test_token.py",
                                  "tokens/colours.css", "static/secret_menu.js"])
def test_code_goes_in_whatever_its_name(branch, name):
    write(branch, name, "some-new-code\n")

    fire(reviewer_event(branch, "SubagentStart"))

    assert "+some-new-code" in saved_diff(branch)
    assert "left out" not in log_of(branch)


@pytest.mark.parametrize("add", [("add",), ("add", "-N")])
def test_saved_diff_leaves_out_a_secret_already_added(branch, add):
    write(branch, ".env", "TOKEN=abc123\n")
    git(branch, *add, ".env")

    fire(reviewer_event(branch, "SubagentStart"))

    assert "abc123" not in saved_diff(branch)
    assert "FLAG reviewer-diff left out .env: looks like a secret" in log_of(branch)


def test_saved_diff_leaves_out_a_secret_committed_on_the_branch(branch):
    write(branch, ".env", "TOKEN=abc123\n")
    commit_all(branch)

    fire(reviewer_event(branch, "SubagentStart"))

    assert "abc123" not in saved_diff(branch)
    assert "FLAG reviewer-diff left out .env: looks like a secret" in log_of(branch)


@pytest.mark.parametrize("committed", [True, False])
def test_saved_diff_leaves_out_a_secret_deleted_on_the_branch(repo, committed):
    settings(repo, test_command=PASSES)
    write(repo, ".env", "TOKEN=abc123\n")
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/thing")
    (repo / ".env").unlink()
    if committed:
        commit_all(repo)

    fire(reviewer_event(repo, "SubagentStart"))

    assert "abc123" not in saved_diff(repo)
    assert "FLAG reviewer-diff left out .env: looks like a secret" in log_of(repo)


def test_saved_diff_keeps_a_deleted_code_file(repo):
    settings(repo, test_command=PASSES)
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/thing")
    (repo / "app.py").unlink()

    fire(reviewer_event(repo, "SubagentStart"))

    assert "-VALUE = 1" in saved_diff(repo)


def test_saved_diff_leaves_out_a_big_file_committed_on_the_branch(branch):
    write(branch, "dump.csv", "1,2,3\n" * 200_000)
    commit_all(branch)

    fire(reviewer_event(branch, "SubagentStart"))

    assert "1,2,3" not in saved_diff(branch)
    assert "FLAG reviewer-diff left out dump.csv: over 1 MB" in log_of(branch)


def test_saved_diff_leaves_out_a_secret_in_a_project_inside_a_bigger_repo(repo):
    write(repo, "sub/.claude/gates.json", "{}")
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/thing")
    project = repo / "sub"
    write(project, ".env", "TOKEN=abc123\n")
    write(project, "notes.md", "some-new-text\n")

    fire(reviewer_event(project, "SubagentStart"))

    assert "abc123" not in saved_diff(project)
    assert "+some-new-text" in saved_diff(project)


def test_saved_diff_covers_only_the_project_inside_a_bigger_repo(repo):
    write(repo, "sub/.claude/gates.json", "{}")
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/thing")
    write(repo, "other/.env", "TOKEN=abc123\n")
    write(repo, "sub/app.py", "SUB = 1\n")
    commit_all(repo)

    fire(reviewer_event(repo / "sub", "SubagentStart"))

    assert "abc123" not in saved_diff(repo / "sub")
    assert "+SUB = 1" in saved_diff(repo / "sub")


def test_the_checks_own_files_stay_out_of_the_diff_when_git_does_not_ignore_them(branch):
    write(branch, ".gitignore", "")
    commit_all(branch)
    fire(reviewer_event(branch, "SubagentStart"))
    write(branch, ".claude/state/typed-waiting.json", "state-file-text\n")

    fire(reviewer_event(branch, "SubagentStart", agent="a2"))

    assert "state-file-text" not in saved_diff(branch)
    assert "diff --git a/.claude/state" not in saved_diff(branch)
    assert "left out" not in log_of(branch)


def test_a_secret_in_the_global_ignore_list_never_reaches_the_diff(branch, private_git_settings):
    write(private_git_settings, "git/ignore", ".env\n")
    write(branch, "tests/.env", "TOKEN=abc123\n")

    fire(reviewer_event(branch, "SubagentStart"))

    assert "abc123" not in saved_diff(branch)
    assert "left out" not in log_of(branch)


def test_saved_diff_leaves_out_big_files(branch):
    write(branch, "dump.csv", "1,2,3\n" * 200_000)

    fire(reviewer_event(branch, "SubagentStart"))

    assert "1,2,3" not in saved_diff(branch)
    assert "FLAG reviewer-diff left out dump.csv: over 1 MB" in log_of(branch)


def test_the_project_tokens_file_is_not_treated_as_a_secret(branch):
    settings(branch, tokens_file="static/tokens.css")
    write(branch, "static/tokens.css", "--brand: #112233;\n")

    fire(reviewer_event(branch, "SubagentStart"))

    assert "#112233" in saved_diff(branch)


def test_saving_the_diff_leaves_the_real_index_alone(branch):
    write(branch, "new.py", "NEW = 1\n")
    before = git(branch, "status", "--short")

    fire(reviewer_event(branch, "SubagentStart"))

    assert git(branch, "status", "--short") == before


def test_saved_diff_is_noted_in_the_log(branch):
    fire(reviewer_event(branch, "SubagentStart"))

    assert "NOTED reviewer-diff saved" in log_of(branch)


def test_other_agents_do_not_save_a_diff(branch):
    fire(reviewer_event(branch, "SubagentStart", agent_type="Explore"))

    assert not (branch / ".claude" / "state" / "reviewer.diff").exists()


def test_a_diff_that_cannot_be_made_says_why(repo):
    settings(repo, base_branch="no-such-branch")

    fire(reviewer_event(repo, "SubagentStart"))

    assert "FLAG reviewer-diff can't save the diff: git merge-base no-such-branch HEAD failed" in log_of(repo)


# ---------- reviewer result ----------

@pytest.mark.parametrize("report, verdict", [
    ("Looks good.\n\nVERDICT: PASS", "PASS"),
    ("VERDICT: PASS\n", "PASS"),
    ("file.py:1 — BUG — wrong\n\nVERDICT: FIX", "FIX"),
    ("VERDICT: PASS is what I would say, but no.\n\nVERDICT: FIX", "FIX"),
])
def test_a_verdict_is_read_from_the_last_line(report, verdict):
    assert gate_proof.verdict_in(report) == verdict


@pytest.mark.parametrize("report", [None, "", "No verdict here", "VERDICT: PASS\nand then more text",
                                    "**VERDICT: PASS**", "VERDICT: MAYBE"])
def test_anything_else_is_no_verdict(report):
    assert gate_proof.verdict_in(report) is None


def test_pass_from_the_reviewer_stop_is_saved_against_this_code(repo):
    fire(reviewer_event(repo, "SubagentStart"))
    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="Fine.\n\nVERDICT: PASS"))

    assert gate_core.read_proof(repo, "review") == {"code": code_of(repo), "verdict": "PASS"}
    assert "NOTED reviewer-result PASS" in log_of(repo)


def test_the_plugin_reviewer_by_its_full_name_counts_too(repo):
    """Inside a ticket folder Claude starts the reviewer as ticket-flow:code-reviewer."""
    fire(reviewer_event(repo, "SubagentStart", agent_type="ticket-flow:code-reviewer"))
    fire(reviewer_event(repo, "SubagentStop", agent_type="ticket-flow:code-reviewer",
                        last_assistant_message="Fine.\n\nVERDICT: PASS"))

    assert gate_core.read_proof(repo, "review") == {"code": code_of(repo), "verdict": "PASS"}


def test_fix_from_the_reviewer_stop_is_saved_too(repo):
    fire(reviewer_event(repo, "SubagentStart"))
    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="a.py:1 — BUG — no\n\nVERDICT: FIX"))

    assert gate_core.read_proof(repo, "review")["verdict"] == "FIX"
    assert "NOTED reviewer-result FIX" in log_of(repo)


@pytest.mark.parametrize("name", ["PreToolUse", "PostToolUse"])
def test_a_report_handed_back_is_saved(repo, name):
    fire(reviewer_event(repo, "SubagentStart"))
    fire(handback_event(repo, "Fine.\n\nVERDICT: PASS", name))

    assert gate_core.read_proof(repo, "review")["verdict"] == "PASS"


def test_a_handback_then_a_stop_with_closing_text_is_not_flagged(repo):
    fire(reviewer_event(repo, "SubagentStart"))
    fire(handback_event(repo, "Fine.\n\nVERDICT: PASS"))
    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="Report delivered."))

    assert "FLAG" not in log_of(repo)
    assert log_of(repo).count("reviewer-result") == 1


def test_a_stop_with_no_verdict_anywhere_is_flagged(repo):
    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="All done."))

    assert "FLAG reviewer-result a1: no verdict line in the report" in log_of(repo)
    assert gate_core.read_proof(repo, "review") == {}


def test_a_handback_with_no_verdict_is_flagged_at_stop(repo):
    fire(handback_event(repo, "All done."))
    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="Delivered."))

    assert "FLAG reviewer-result a1: no verdict line in the report" in log_of(repo)


def test_other_agents_never_count_as_a_review(repo):
    fire(reviewer_event(repo, "SubagentStop", agent_type="Explore", last_assistant_message="VERDICT: PASS"))
    fire(handback_event(repo, "VERDICT: PASS", agent_type="Explore"))

    assert gate_core.read_proof(repo, "review") == {}


def test_pass_counts_for_the_code_the_reviewer_started_on(repo):
    fire(reviewer_event(repo, "SubagentStart"))
    started_on = code_of(repo)
    write(repo, "app.py", "VALUE = 2\n")

    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="VERDICT: PASS"))

    assert gate_core.read_proof(repo, "review")["code"] == started_on


def test_a_pass_with_no_start_record_saves_no_proof_and_says_so(repo):
    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="VERDICT: PASS"))

    assert gate_core.read_proof(repo, "review") == {}
    assert "FLAG reviewer-result a1: PASS not counted, no record of the code it started on" in log_of(repo)


def test_a_handback_with_no_start_record_is_flagged_once(repo):
    fire(handback_event(repo, "VERDICT: PASS"))
    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="Delivered."))

    assert gate_core.read_proof(repo, "review") == {}
    assert log_of(repo).count("FLAG reviewer-result") == 1


def test_a_start_that_could_not_hash_the_code_saves_no_proof(repo, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(gate_proof, "code_id", lambda root, config: None)
        fire(reviewer_event(repo, "SubagentStart"))

    fire(reviewer_event(repo, "SubagentStop", last_assistant_message="VERDICT: PASS"))

    assert gate_core.read_proof(repo, "review") == {}


def test_two_reviewers_are_told_apart(repo):
    fire(reviewer_event(repo, "SubagentStart", agent="a1"))
    fire(reviewer_event(repo, "SubagentStop", agent="a1", last_assistant_message="VERDICT: PASS"))
    fire(reviewer_event(repo, "SubagentStart", agent="a2"))
    fire(reviewer_event(repo, "SubagentStop", agent="a2", last_assistant_message="All done."))

    assert "FLAG reviewer-result a2" in log_of(repo)


# ---------- Adrian's OK ----------

@pytest.mark.parametrize("prompt, word", [
    ("tested ok", "tested-ok"),
    ("quick fix", "quick-fix"),
    ("  tested ok\n", "tested-ok"),
    ("<system-reminder>\nLinked sessions now: top\n</system-reminder>\ntested ok", "tested-ok"),
    ("<system-reminder>a</system-reminder>\n<system-reminder>b</system-reminder>\nquick fix", "quick-fix"),
])
def test_the_exact_words_count(prompt, word):
    assert gate_proof.ok_word(prompt) == word


@pytest.mark.parametrize("prompt", ["", "Tested OK", "tested ok.", "yes, tested ok", "tested ok please", "quick  fix",
                                    "QUICK FIX", "tested ok <system-reminder>x</system-reminder>"])
def test_anything_else_does_not(prompt):
    assert gate_proof.ok_word(prompt) is None


def test_typed_ok_is_saved_at_stop_against_the_code_at_that_moment(repo):
    settings(repo, test_command=PASSES)
    transcript(repo, human_row())
    fire(prompt_event(repo, "tested ok"))
    typed_on = code_of(repo)
    write(repo, "app.py", "VALUE = 2\n")

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "tested-ok")["code"] == typed_on
    assert f"NOTED tested-ok typed by you, saved against code {typed_on[:8]}" in log_of(repo)


def test_quick_fix_is_saved_with_its_session(repo):
    settings(repo, test_command=PASSES)
    transcript(repo, human_row())
    fire(prompt_event(repo, "quick fix"))

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "quick-fix")["session"] == "s1"


def test_nothing_is_saved_when_the_message_is_not_marked_human(repo):
    settings(repo, test_command=PASSES)
    transcript(repo, {"type": "user", "promptId": "p1", "turnOrigin": "sdk"})
    fire(prompt_event(repo, "tested ok"))

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "tested-ok") == {}
    assert "FLAG tested-ok not counted, the transcript doesn't mark it as typed by a person" in log_of(repo)


@pytest.mark.parametrize("origin", ["human", ["human"], 1, None])
def test_an_origin_of_another_shape_does_not_count_and_stops_nothing(repo, origin):
    settings(repo, test_command=PASSES)
    transcript(repo, {"type": "user", "promptId": "p1", "origin": origin})
    fire(prompt_event(repo, "tested ok"))

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "tested-ok") == {}
    assert gate_core.read_waiting(repo) == []
    assert "FLAG tested-ok not counted, the transcript doesn't mark it as typed by a person" in log_of(repo)
    assert "NOTED tests green" in log_of(repo)


def test_a_message_with_no_id_never_matches_a_row_with_no_id(repo):
    settings(repo, test_command=PASSES)
    transcript(repo, {"type": "user", "origin": {"kind": "human"}})
    fire({**prompt_event(repo, "tested ok"), "prompt_id": None})

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "tested-ok") == {}


def test_a_human_mark_on_another_message_does_not_count(repo):
    settings(repo, test_command=PASSES)
    transcript(repo, human_row("other"), {"type": "user", "promptId": "p1"})
    fire(prompt_event(repo, "tested ok"))

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "tested-ok") == {}


def test_a_message_not_in_the_transcript_yet_is_tried_again_at_the_next_stop(repo):
    settings(repo, test_command=PASSES)
    transcript(repo)
    fire(prompt_event(repo, "tested ok"))

    fire(stop_event(repo))
    assert "FLAG tested-ok not counted yet" in log_of(repo)
    assert gate_core.read_proof(repo, "tested-ok") == {}

    transcript(repo, human_row())
    fire(stop_event(repo))
    assert gate_core.read_proof(repo, "tested-ok") != {}


def test_a_missing_transcript_does_not_count_and_says_so(repo):
    settings(repo, test_command=PASSES)
    fire(prompt_event(repo, "tested ok"))

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "tested-ok") == {}
    assert "FLAG tested-ok not counted yet" in log_of(repo)


def test_a_transcript_that_cannot_be_read_says_why(repo):
    settings(repo, test_command=PASSES)
    transcript_file(repo).mkdir()
    fire(prompt_event(repo, "tested ok"))

    fire(stop_event(repo))

    assert re.search(r"transcript\.jsonl can't be read: \[Errno \d+\] \S", log_of(repo))   # the reason, in each system's words
    assert "FLAG tested-ok not counted yet" in log_of(repo)


def test_a_word_that_never_reaches_the_transcript_is_dropped_after_an_hour(repo):
    settings(repo, test_command=PASSES)
    fire(prompt_event(repo, "tested ok"))
    waiting = gate_core.read_waiting(repo)
    waiting[0]["when"] -= 2 * 60 * 60
    gate_core.save_waiting(repo, waiting)

    fire(stop_event(repo))

    assert gate_core.read_waiting(repo) == []
    assert "FLAG tested-ok dropped, its message never reached the transcript within an hour" in log_of(repo)


def test_a_waiting_word_saved_before_it_had_a_time_is_dropped(repo):
    settings(repo, test_command=PASSES)
    gate_core.save_waiting(repo, [{"word": "tested-ok", "prompt_id": "p1", "code": code_of(repo), "session": "s1",
                                   "transcript": str(transcript_file(repo))}])

    fire(stop_event(repo))

    assert gate_core.read_waiting(repo) == []


def test_bad_transcript_lines_are_skipped(repo):
    settings(repo, test_command=PASSES)
    transcript_file(repo).write_text('not json\n[1, 2]\n"text"\n' + json.dumps(human_row()) + "\n", encoding="utf-8")
    fire(prompt_event(repo, "tested ok"))

    fire(stop_event(repo))

    assert gate_core.read_proof(repo, "tested-ok") != {}


def test_a_word_is_checked_against_the_transcript_it_came_from(repo):
    settings(repo, test_command=PASSES)
    transcript(repo, human_row())
    fire(prompt_event(repo, "tested ok"))

    fire({**stop_event(repo), "transcript_path": str(repo / "another-session.jsonl")})

    assert gate_core.read_proof(repo, "tested-ok") != {}


def test_an_ordinary_message_saves_nothing(repo):
    fire(prompt_event(repo, "please add a button"))

    assert gate_core.read_waiting(repo) == []


# ---------- commit check ----------

def staged(repo, *names):
    git(repo, "add", *names)


def prove(repo, *names):
    code = code_of(repo)
    command = gate_core.load_config(repo)["test_command"]
    extras = {"tests": {"command": command, "result": "green"}, "review": {"verdict": "PASS"}}
    for name in names:
        gate_core.save_proof(repo, name, {"code": code, **extras.get(name, {})})


def commit_check(repo):
    gate_proof.commit_check(repo)
    return log_of(repo)


@pytest.fixture
def failing(repo):
    """A project whose tests fail, so a commit check that runs them can't prove them."""
    settings(repo, test_command=FAILS)
    return repo


def test_a_commit_with_every_proof_is_noted(repo):
    write(repo, "app.py", "VALUE = 2\n")
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "app.py", "tests/test_app.py")
    prove(repo, "tests", "review")

    assert "NOTED commit-check proofs complete" in commit_check(repo)
    assert "WOULD-BLOCK" not in log_of(repo)


def test_missing_proofs_are_listed(failing):
    write(failing, "tests/test_app.py", "def test_it(): pass\n")
    staged(failing, "tests/test_app.py")

    assert "WOULD-BLOCK commit-check missing: tests green, reviewer PASS" in commit_check(failing)


def test_only_the_missing_proof_is_listed(repo):
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    prove(repo, "tests")

    assert "WOULD-BLOCK commit-check missing: reviewer PASS" in commit_check(repo)


def test_a_later_edit_cancels_the_proofs(failing):
    write(failing, "tests/test_app.py", "def test_it(): pass\n")
    staged(failing, "tests/test_app.py")
    prove(failing, "tests", "review")
    write(failing, "tests/test_app.py", "def test_it(): assert True\n")
    staged(failing, "tests/test_app.py")

    assert "missing: tests green, reviewer PASS" in commit_check(failing)


def test_red_tests_and_a_fix_verdict_are_not_proof(repo):
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    code = code_of(repo)
    gate_core.save_proof(repo, "tests", {"code": code, "command": gate_core.load_config(repo)["test_command"],
                                         "result": "red"})
    gate_core.save_proof(repo, "review", {"code": code, "verdict": "FIX"})

    assert "missing: tests green, reviewer PASS" in commit_check(repo)


def test_green_from_an_old_test_command_does_not_count(failing):
    write(failing, "tests/test_app.py", "def test_it(): pass\n")
    staged(failing, "tests/test_app.py")
    gate_core.save_proof(failing, "tests", {"code": code_of(failing), "command": PASSES, "result": "green"})

    assert "missing: tests green" in commit_check(failing)


def test_a_commit_runs_the_tests_when_nothing_proves_them(repo):
    settings(repo, test_command=PASSES)
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    prove(repo, "review")

    assert "NOTED commit-check proofs complete" in commit_check(repo)
    assert f"NOTED tests green, code {code_of(repo)[:8]}" in log_of(repo)


def test_cache_files_the_tests_write_do_not_cancel_the_proofs(repo):
    settings(repo, test_command=WRITES_CACHE)
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    prove(repo, "review")

    assert "NOTED commit-check proofs complete" in commit_check(repo)


def test_a_test_run_that_changes_code_files_says_which(repo):
    settings(repo, test_command=WRITES_PAGE)

    fire(stop_event(repo))

    assert "FLAG tests the run changed report.html, so its proof can't match: add it to exempt in gates.json" \
        in log_of(repo)


def test_a_test_run_that_changes_nothing_says_nothing_about_it(repo):
    settings(repo, test_command=PASSES)

    fire(stop_event(repo))

    assert "the run changed" not in log_of(repo)


def test_no_code_id_means_no_tested_ok_matches(repo, monkeypatch):
    write(repo, "static/page.css", "p { margin: 0; }\n")
    staged(repo, "static/page.css")
    monkeypatch.setattr(gate_proof, "code_id", lambda root, config: None)

    assert "your tested ok" in commit_check(repo)


def test_a_git_failure_after_the_test_run_does_not_blame_every_file(repo, monkeypatch):
    settings(repo, test_command=PASSES)
    real_run = gate_proof.run_tests

    def run_then_break_git(*args):
        result = real_run(*args)
        monkeypatch.setattr(gate_proof, "code_files", lambda root, config: None)
        return result

    monkeypatch.setattr(gate_proof, "run_tests", run_then_break_git)

    fire(stop_event(repo))

    assert "the run changed" not in log_of(repo)


def test_tests_timing_out_at_claudes_commit_say_how_to_get_past(repo, monkeypatch, capsys):
    monkeypatch.setattr(gate_proof, "COMMIT_TEST_TIMEOUT", 0.2)
    settings(repo, mode="block", test_command=f'"{sys.executable}" -c "import time; time.sleep(5)"')
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    prove(repo, "review")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.chdir(repo)

    assert gates.main(args=["pre-commit"]) == 2
    assert "timed out at commit" in capsys.readouterr().err


def test_an_unreadable_transcript_is_logged_once_per_session(repo):
    settings(repo, test_command=PASSES)
    transcript_file(repo).mkdir()
    fire(prompt_event(repo, "tested ok"))

    fire(stop_event(repo))
    fire(stop_event(repo))

    assert log_of(repo).count("FLAG transcript transcript.jsonl can't be read") == 1


def test_a_commit_does_not_rerun_tests_that_already_passed(repo):
    settings(repo, test_command=COUNTS)
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    prove(repo, "tests", "review")

    commit_check(repo)

    assert not (repo / "ran.txt").exists()


def test_tests_at_a_commit_are_stopped_sooner(repo, monkeypatch):
    monkeypatch.setattr(gate_proof, "COMMIT_TEST_TIMEOUT", 0.2)
    settings(repo, test_command=f'"{sys.executable}" -c "import time; time.sleep(30)"')
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")

    assert "FLAG tests timed-out, stopped after 0.2s" in commit_check(repo)
    assert "missing: tests green" in log_of(repo)


def test_a_commit_counts_a_tested_ok_typed_in_the_same_turn(repo):
    write(repo, "static/page.css", "p { margin: 0; }\n")
    staged(repo, "static/page.css")
    prove(repo, "tests", "review")
    transcript(repo, human_row())
    fire(prompt_event(repo, "tested ok"))

    assert "NOTED commit-check proofs complete" in commit_check(repo)
    assert "NOTED tested-ok typed by you" in log_of(repo)


def test_a_word_settled_at_a_commit_is_not_settled_again_at_stop(repo):
    settings(repo, test_command=PASSES)
    write(repo, "static/page.css", "p { margin: 0; }\n")
    staged(repo, "static/page.css")
    transcript(repo, human_row())
    fire(prompt_event(repo, "tested ok"))

    commit_check(repo)
    fire(stop_event(repo))

    assert gate_core.read_waiting(repo) == []
    assert log_of(repo).count("tested-ok typed by you") == 1


def test_a_tested_ok_does_not_cover_an_edit_made_after_it(repo):
    write(repo, "static/page.css", "p { margin: 0; }\n")
    staged(repo, "static/page.css")
    transcript(repo, human_row())
    fire(prompt_event(repo, "tested ok"))
    write(repo, "static/page.css", "p { margin: 1px; }\n")
    staged(repo, "static/page.css")
    prove(repo, "tests", "review")

    assert "missing: your tested ok" in commit_check(repo)


def test_a_word_not_marked_human_does_not_count_at_a_commit(repo):
    write(repo, "static/page.css", "p { margin: 0; }\n")
    staged(repo, "static/page.css")
    prove(repo, "tests", "review")
    transcript(repo, {"type": "user", "promptId": "p1"})
    fire(prompt_event(repo, "tested ok"))

    assert "missing: your tested ok" in commit_check(repo)
    assert gate_core.read_proof(repo, "tested-ok") == {}


def test_source_change_with_no_test_change_is_logged(repo):
    write(repo, "app.py", "VALUE = 2\n")
    staged(repo, "app.py")
    prove(repo, "tests", "review")

    assert "WOULD-BLOCK commit-check source change with no test change" in commit_check(repo)


def test_deleting_a_test_is_not_a_test_change(repo):
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    commit_all(repo)
    write(repo, "app.py", "VALUE = 2\n")
    staged(repo, "app.py")
    git(repo, "rm", "-q", "tests/test_app.py")
    prove(repo, "tests", "review")

    assert "WOULD-BLOCK commit-check source change with no test change" in commit_check(repo)


def test_a_front_end_commit_needs_your_tested_ok(repo):
    write(repo, "static/page.css", "p { margin: 0; }\n")
    staged(repo, "static/page.css")
    prove(repo, "tests", "review")

    assert "missing: your tested ok" in commit_check(repo)


def test_a_front_end_commit_with_your_tested_ok_is_complete(repo):
    write(repo, "static/page.css", "p { margin: 0; }\n")
    staged(repo, "static/page.css")
    prove(repo, "tests", "review", "tested-ok")

    assert "NOTED commit-check proofs complete" in commit_check(repo)


def test_a_commit_with_no_code_is_skipped(repo):
    write(repo, "README.md", "hello\n")
    staged(repo, "README.md")

    assert commit_check(repo) == ""


def test_unstaged_code_is_flagged_because_the_proofs_cover_the_whole_folder(failing):
    write(failing, "tests/test_app.py", "def test_it(): pass\n")
    staged(failing, "tests/test_app.py")
    write(failing, "app.py", "VALUE = 2\n")

    assert "FLAG commit-check unstaged code changes" in commit_check(failing)


def test_new_untracked_code_is_flagged_too(failing):
    write(failing, "tests/test_app.py", "def test_it(): pass\n")
    staged(failing, "tests/test_app.py")
    write(failing, "helper.py", "HELP = 1\n")

    assert "FLAG commit-check unstaged code changes" in commit_check(failing)


def test_new_paperwork_is_not_flagged(failing):
    write(failing, "tests/test_app.py", "def test_it(): pass\n")
    staged(failing, "tests/test_app.py")
    write(failing, "README.md", "hello\n")

    assert "unstaged" not in commit_check(failing)


def test_every_commit_attempt_gets_its_own_line(failing):
    write(failing, "tests/test_app.py", "def test_it(): pass\n")
    staged(failing, "tests/test_app.py")

    commit_check(failing)
    commit_check(failing)

    assert log_of(failing).count("WOULD-BLOCK commit-check missing") == 2


def install_pre_commit(repo):
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text(f'#!/bin/sh\n"{sys.executable}" "{SCRIPT}" pre-commit\n', encoding="utf-8")
    hook.chmod(0o755)


def test_block_mode_refuses_claudes_commit(repo, monkeypatch, capsys):
    settings(repo, mode="block", test_command=PASSES)
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.chdir(repo)

    assert gates.main(args=["pre-commit"]) == 2
    assert "commit-check: missing: reviewer PASS" in capsys.readouterr().err
    assert "BLOCKED commit-check missing: reviewer PASS" in log_of(repo)


def test_block_mode_lets_your_own_commit_through_and_logs_it(repo, monkeypatch, capsys):
    settings(repo, mode="block", test_command=PASSES)
    write(repo, "app.py", "VALUE = 2\n")
    staged(repo, "app.py")
    monkeypatch.chdir(repo)

    assert gates.main(args=["pre-commit"]) == 0
    assert capsys.readouterr().err == ""
    assert "WOULD-BLOCK commit-check source change with no test change" in log_of(repo)


def test_block_mode_lets_claudes_commit_with_every_proof_through(repo, monkeypatch):
    settings(repo, mode="block", test_command=PASSES)
    write(repo, "app.py", "VALUE = 2\n")
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "app.py", "tests/test_app.py")
    prove(repo, "tests", "review")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.chdir(repo)

    assert gates.main(args=["pre-commit"]) == 0


def test_a_real_commit_by_claude_is_refused_in_block_mode(repo):
    settings(repo, mode="block", test_command=PASSES)
    install_pre_commit(repo)
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    before = git(repo, "rev-parse", "HEAD")

    done = subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "try"], capture_output=True, text=True,
                          env={**os.environ, "CLAUDECODE": "1"})

    assert done.returncode != 0
    assert "reviewer PASS" in done.stderr
    assert git(repo, "rev-parse", "HEAD") == before


@pytest.mark.parametrize("how", [[], ["-a"], ["tool/app.py", "tool/tests/test_app.py"]])
def test_a_real_commit_by_claude_in_a_subfolder_project_sees_the_staged_files(outer, how):
    tool = outer / "tool"
    write(tool, ".claude/gates.json", json.dumps({"test_command": PASSES, "mode": "block"}))
    write(outer, "tool/tests/test_app.py", "def test_it(): pass\n")
    commit_all(outer, "tests")
    install_pre_commit(outer)
    write(outer, "tool/app.py", "VALUE = 2\n")
    write(outer, "tool/tests/test_app.py", "def test_it(): assert True\n")
    if not how:
        staged(outer, "tool")
    prove(tool, "tests", "review")

    done = subprocess.run(["git", "-C", str(outer), "commit", "-q", "-m", "try", *how], capture_output=True,
                          text=True, env={**os.environ, "CLAUDECODE": "1"})

    assert done.returncode == 0, done.stderr
    assert "NOTED commit-check proofs complete" in log_of(tool)


def test_claudes_commit_in_watch_mode_goes_through_and_is_logged(repo, monkeypatch, capsys):
    settings(repo, test_command=PASSES)
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.chdir(repo)

    assert gates.main(args=["pre-commit"]) == 0
    assert capsys.readouterr().err == ""
    assert "WOULD-BLOCK commit-check missing: reviewer PASS" in log_of(repo)


def test_a_commit_with_its_proofs_reads_the_code_once(repo, monkeypatch):
    write(repo, "app.py", "VALUE = 2\n")
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "app.py", "tests/test_app.py")
    prove(repo, "tests", "review")
    calls, real = [], gate_proof.code_files
    monkeypatch.setattr(gate_proof, "code_files", lambda root, config: calls.append(1) or real(root, config))

    assert "NOTED commit-check proofs complete" in commit_check(repo)
    assert len(calls) == 1


def test_a_commit_that_runs_the_tests_hashes_the_code_as_the_run_left_it(repo):
    settings(repo, test_command=PASSES)
    write(repo, "app.py", "VALUE = 2\n")
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "app.py", "tests/test_app.py")
    prove(repo, "review")

    assert "NOTED commit-check proofs complete" in commit_check(repo)


def test_the_reviewer_diff_finds_where_the_branch_split_once(branch, monkeypatch):
    calls, real = [], gate_core.fork_point
    monkeypatch.setattr(gate_core, "fork_point", lambda root, config: calls.append(1) or real(root, config))

    fire(reviewer_event(branch, "SubagentStart"))

    assert len(calls) == 1


def test_a_real_commit_runs_the_check_and_still_goes_through(failing):
    install_pre_commit(failing)
    write(failing, "tests/test_app.py", "def test_it(): pass\n")
    staged(failing, "tests/test_app.py")

    done = subprocess.run(["git", "-C", str(failing), "commit", "-q", "-m", "try"], capture_output=True, text=True)

    assert done.returncode == 0
    assert done.stdout == "" and done.stderr == ""
    assert "WOULD-BLOCK commit-check missing" in log_of(failing)


def test_a_real_commit_with_all_files_flag_sees_the_changes(failing):
    install_pre_commit(failing)
    write(failing, "app.py", "VALUE = 2\n")

    subprocess.run(["git", "-C", str(failing), "commit", "-q", "-a", "-m", "try"], check=True)

    assert "WOULD-BLOCK commit-check source change with no test change" in log_of(failing)


def test_tests_run_by_a_real_commit_do_not_see_gits_variables(repo):
    settings(repo, test_command=NO_GIT_VARIABLES)
    install_pre_commit(repo)
    write(repo, "tests/test_app.py", "def test_it(): pass\n")
    staged(repo, "tests/test_app.py")

    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "try"], check=True)

    assert gate_core.read_proof(repo, "tests")["result"] == "green"


def test_a_real_commit_counts_a_tested_ok_typed_in_the_same_turn(repo):
    install_pre_commit(repo)
    write(repo, "static/page.css", "p { margin: 0; }\n")
    staged(repo, "static/page.css")
    prove(repo, "tests", "review")
    transcript(repo, human_row())
    fire(prompt_event(repo, "tested ok"))

    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "try"], check=True)

    assert "NOTED commit-check proofs complete" in log_of(repo)


def test_pre_commit_outside_a_project_does_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    assert gates.main(args=["pre-commit"]) == 0


@pytest.fixture
def outer(tmp_path):
    """A repo whose top folder isn't a project, with a project in its tool/ subfolder."""
    top = tmp_path / "outer"
    top.mkdir()
    git(top, "init", "-q", "-b", "main")
    git(top, "config", "user.email", "test@example.com")
    git(top, "config", "user.name", "Test")
    write(top, ".gitignore", ".claude/state/\n")
    write(top, "tool/.claude/gates.json", json.dumps({"test_command": PASSES}))
    write(top, "tool/app.py", "VALUE = 1\n")
    write(top, "notes.txt", "hello\n")
    commit_all(top, "first")
    return top


def test_pre_commit_finds_a_project_in_a_subfolder(outer, monkeypatch):
    write(outer, "tool/tests/test_app.py", "def test_it(): pass\n")
    staged(outer, "tool/tests/test_app.py")
    monkeypatch.chdir(outer)

    assert gates.main(args=["pre-commit"]) == 0
    assert "WOULD-BLOCK commit-check missing: reviewer PASS" in log_of(outer / "tool")


def test_pre_commit_ignores_staged_files_outside_any_project(outer, monkeypatch):
    write(outer, "notes.txt", "changed\n")
    staged(outer, "notes.txt")
    monkeypatch.chdir(outer)

    assert gates.main(args=["pre-commit"]) == 0
    assert log_of(outer / "tool") == ""


def test_pre_commit_checks_each_project_in_the_commit_once(outer, monkeypatch):
    write(outer, "other/.claude/gates.json", json.dumps({"test_command": PASSES}))
    write(outer, "other/tests/test_b.py", "def test_it(): pass\n")
    write(outer, "tool/tests/test_app.py", "def test_it(): pass\n")
    write(outer, "tool/tests/test_more.py", "def test_it(): pass\n")
    staged(outer, "other", "tool")
    monkeypatch.chdir(outer)

    gates.main(args=["pre-commit"])

    assert log_of(outer / "tool").count("missing: reviewer PASS") == 1
    assert log_of(outer / "other").count("missing: reviewer PASS") == 1


def test_a_failing_commit_check_is_logged_and_never_stops_the_commit(repo, monkeypatch):
    monkeypatch.chdir(repo)
    monkeypatch.setattr(gate_proof, "commit_check", lambda root: 1 / 0)

    assert gates.main(args=["pre-commit"]) == 0
    assert "pre-commit failed" in log_of(repo)


def test_a_commit_in_a_copy_with_no_git_folder_says_why(tmp_path, monkeypatch):
    project = tmp_path / "copy"
    write(project, ".claude/gates.json", "{}")
    monkeypatch.chdir(project)

    assert gates.main(args=["pre-commit"]) == 0
    assert "pre-commit failed" in log_of(project)


# ---------- the test command on Windows (plugin 0.2.12, found on the personal Windows laptop) ----------

def test_a_windows_test_command_keeps_its_backslashes_and_spaces():
    """Mac-style splitting ate every backslash and cut "Jo Ann" in two: no test ever started on Windows."""
    line = gate_proof.command_for(r'"C:\Users\Jo Ann\py.exe" -m pytest -q', ["tests/test_a.py"], windows=True)

    assert line == r'"C:\Users\Jo Ann\py.exe" -m pytest -q tests/test_a.py'


def test_a_test_name_with_a_space_stays_one_word_on_windows():
    assert gate_proof.command_for("py -m pytest", ["tests/my test.py"], windows=True) == 'py -m pytest "tests/my test.py"'


def test_on_a_mac_the_test_command_is_split_into_words():
    assert gate_proof.command_for("python -m pytest -q", ["tests/test_a.py"], windows=False) == [
        "python", "-m", "pytest", "-q", "tests/test_a.py"]


def test_a_windows_test_command_with_an_unclosed_quote_cannot_start():
    """Windows itself would run it anyway (python gets 'unclosed' as code): the tests would look red, not broken."""
    with pytest.raises(ValueError):
        gate_proof.command_for('python -c "unclosed', [], windows=True)
