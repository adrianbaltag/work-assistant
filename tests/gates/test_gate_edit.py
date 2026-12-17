"""Tests for the edit checks: test first, ruff, raw colours, skipped skill."""

import shutil
import subprocess

import pytest
from gate_helpers import CONFIG, commit_all, git, write

import gate_core
import gate_edit

needs_ruff = pytest.mark.skipif(shutil.which("ruff") is None, reason="ruff isn't installed")
config = {**gate_core.DEFAULTS, **CONFIG}


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


# ---------- test first ----------

def test_source_edit_with_no_test_is_logged(repo):
    gate_edit.check_test_first(repo, config, "s1", "app.py")

    assert "WOULD-BLOCK test-first app.py: no test file in this branch yet" in log_of(repo)


def test_source_edit_with_a_new_test_file_is_fine(repo):
    write(repo, "tests/test_app.py", "def test_a():\n    assert True\n")

    gate_edit.check_test_first(repo, config, "s1", "app.py")

    assert log_of(repo) == ""


def test_test_committed_on_the_branch_counts(repo):
    git(repo, "switch", "-q", "-c", "feat/x")
    write(repo, "tests/test_app.py", "def test_a():\n    assert True\n")
    commit_all(repo)

    gate_edit.check_test_first(repo, config, "s1", "app.py")

    assert log_of(repo) == ""


def test_editing_a_test_file_is_not_source(repo):
    gate_edit.check_test_first(repo, config, "s1", "tests/test_app.py")

    assert log_of(repo) == ""


def test_exempt_file_is_skipped(repo):
    gate_edit.check_test_first(repo, config, "s1", "scripts/tool.py")

    assert log_of(repo) == ""


def test_non_source_file_is_skipped(repo):
    gate_edit.check_test_first(repo, config, "s1", "notes.md")

    assert log_of(repo) == ""


def test_test_first_says_so_when_git_cannot_answer(tmp_path):
    gate_edit.check_test_first(tmp_path, config, "s1", "app.py")

    assert "FLAG test-first app.py: can't list this branch's files" in log_of(tmp_path)
    assert "not a git repository" in log_of(tmp_path)


def test_test_first_names_a_missing_base_branch(repo):
    git(repo, "branch", "-m", "main", "develop")

    gate_edit.check_test_first(repo, config, "s1", "app.py")

    assert "set base_branch in gates.json" in log_of(repo)


def test_test_first_keeps_git_s_words_for_a_mistyped_base_branch(repo):
    gate_edit.check_test_first(repo, {**config, "base_branch": "trnk"}, "s1", "app.py")

    assert "trnk" in log_of(repo)
    assert "merge-base" in log_of(repo)


def test_deleting_a_test_is_not_a_test_in_the_branch(repo):
    write(repo, "tests/test_old.py", "def test_a():\n    assert True\n")
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/x")
    git(repo, "rm", "-q", "tests/test_old.py")
    commit_all(repo)

    gate_edit.check_test_first(repo, config, "s1", "app.py")

    assert "no test file in this branch yet" in log_of(repo)


def test_committed_test_counts_for_a_project_in_a_subfolder(repo):
    write(repo, "sub/.claude/gates.json", "{}")
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/x")
    write(repo, "sub/tests/test_a.py", "def test_a():\n    assert True\n")
    commit_all(repo)
    sub = repo / "sub"

    gate_edit.check_test_first(sub, config, "s1", "app.py")

    assert log_of(sub) == ""


# ---------- skipped skill ----------

@pytest.mark.parametrize("name", ["static/app.css", "templates/index.html", "static/page.js", "page.jinja"])
def test_front_end_edit_without_the_skill_is_logged(repo, name):
    gate_edit.check_skill(repo, config, "s1", name)

    assert f"WOULD-BLOCK skipped-skill {name}: ui-standards hasn't run this session" in log_of(repo)


def test_front_end_edit_after_the_skill_is_fine(repo):
    gate_edit.note_skill("s1", "ui-standards")

    gate_edit.check_skill(repo, config, "s1", "static/app.css")

    assert log_of(repo) == ""


def test_other_skills_do_not_count(repo):
    gate_edit.note_skill("s1", "grill-me")

    gate_edit.check_skill(repo, config, "s1", "static/app.css")

    assert "skipped-skill" in log_of(repo)


def test_skill_in_another_session_does_not_count(repo):
    gate_edit.note_skill("s2", "ui-standards")

    gate_edit.check_skill(repo, config, "s1", "static/app.css")

    assert "skipped-skill" in log_of(repo)


def test_the_plugins_name_for_the_skill_counts_too(repo):
    """The plugin's skills reach this as "ticket-flow:<name>"."""
    gate_edit.note_skill("s1", "ticket-flow:ui-standards")

    gate_edit.check_skill(repo, config, "s1", "static/app.css")

    assert log_of(repo) == ""


def test_python_file_needs_no_skill(repo):
    gate_edit.check_skill(repo, config, "s1", "app.py")

    assert log_of(repo) == ""


def test_exempt_front_end_file_needs_no_skill(repo):
    gate_edit.check_skill(repo, config, "s1", "scripts/page.html")

    assert log_of(repo) == ""


# ---------- ruff ----------

@needs_ruff
def test_print_on_a_changed_line_is_logged(repo):
    write(repo, "app.py", "VALUE = 1\nprint(VALUE)\n")

    gate_edit.check_ruff(repo, config, "s1", "app.py")

    assert "FLAG ruff app.py:2 T201" in log_of(repo)
    assert "on a changed line" in log_of(repo)


@needs_ruff
def test_old_print_is_marked_as_old(repo):
    write(repo, "app.py", "print(1)\n")
    commit_all(repo)
    write(repo, "app.py", "print(1)\nVALUE = 2\n")

    gate_edit.check_ruff(repo, config, "s1", "app.py")

    assert "app.py:1 T201" in log_of(repo)
    assert "on an old line" in log_of(repo)


@needs_ruff
def test_clean_file_logs_nothing(repo):
    write(repo, "app.py", "VALUE = 2\n")

    gate_edit.check_ruff(repo, config, "s1", "app.py")

    assert log_of(repo) == ""


@needs_ruff
def test_print_inside_a_string_is_not_flagged(repo):
    write(repo, "app.py", 'VALUE = "print(1)"\n')

    gate_edit.check_ruff(repo, config, "s1", "app.py")

    assert log_of(repo) == ""


def test_ruff_skips_other_file_types(repo):
    write(repo, "notes.md", "print(1)\n")

    gate_edit.check_ruff(repo, config, "s1", "notes.md")

    assert log_of(repo) == ""


def test_ruff_skips_exempt_files(repo):
    write(repo, "scripts/tool.py", "print(1)\n")

    gate_edit.check_ruff(repo, config, "s1", "scripts/tool.py")

    assert log_of(repo) == ""


def test_missing_ruff_is_logged_once(repo, monkeypatch):
    monkeypatch.setattr(gate_edit, "RUFF", "no-such-ruff")

    gate_edit.check_ruff(repo, config, "s1", "app.py")
    gate_edit.check_ruff(repo, config, "s1", "app.py")

    assert log_of(repo).count("FLAG ruff not installed") == 1


def ruff_answers(monkeypatch, code, stderr="", stdout=""):
    """Ruff stands in with a set exit code, output and error text. A fake program would be Mac-only (a shell script)."""
    monkeypatch.setattr(gate_edit.subprocess, "run",
                        lambda command, **kwargs: subprocess.CompletedProcess(command, code, stdout, stderr))


def test_ruff_crash_is_logged_with_the_reason(repo, monkeypatch):
    """A normal exit code, but output that is not ruff's JSON."""
    ruff_answers(monkeypatch, 1, stdout="not json")

    gate_edit.check_ruff(repo, config, "s1", "app.py")

    assert "ruff failed on app.py" in log_of(repo)


def test_ruff_crash_logs_what_ruff_said(repo, monkeypatch):
    ruff_answers(monkeypatch, 2, "broken ruff config\n")

    gate_edit.check_ruff(repo, config, "s1", "app.py")

    assert "broken ruff config" in log_of(repo)


def test_ruff_that_hangs_is_logged_and_the_check_carries_on(repo, monkeypatch):
    def explode(*args, **kwargs):
        raise subprocess.TimeoutExpired("ruff", 20)
    monkeypatch.setattr(gate_edit.subprocess, "run", explode)

    gate_edit.check_ruff(repo, config, "s1", "app.py")

    assert "ruff failed on app.py" in log_of(repo)


# ---------- raw colours ----------

@pytest.fixture
def tokens(repo):
    """A project with a tokens file, committed."""
    write(repo, "static/app.css", ":root {\n  --bg: #101010;\n  --fill: rgba(0, 0, 0, 0.5);\n}\nbody { margin: 0; }\n")
    commit_all(repo)
    return repo


@pytest.mark.parametrize("value", ["rgb(1, 2, 3)", "rgba(1, 2, 3, 0.5)", "hsl(10 20% 30%)", "oklch(50% 0.1 20)"])
def test_new_non_hex_colour_is_flagged(tokens, value):
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + f"p {{ color: {value}; }}\n")

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert "FLAG raw-colour static/app.css:6 not hex" in log_of(tokens)


def test_new_non_hex_colour_inside_root_is_flagged_too(tokens):
    text = ":root {\n  --bg: #101010;\n  --fill: rgba(0, 0, 0, 0.5);\n  --new: rgb(1, 2, 3);\n}\nbody { margin: 0; }\n"
    write(tokens, "static/app.css", text)

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert "static/app.css:4 not hex" in log_of(tokens)


def test_old_rgba_inside_root_is_left_alone(tokens):
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + "p { margin: 1px; }\n")

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert log_of(tokens) == ""


def test_hex_outside_root_is_flagged(tokens):
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + "p { color: #ff0000; }\n")

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert "FLAG raw-colour static/app.css:6 #ff0000 outside :root" in log_of(tokens)


def test_hex_inside_root_is_fine(tokens):
    text = ":root {\n  --bg: #101010;\n  --fill: rgba(0, 0, 0, 0.5);\n  --new: #222222;\n}\nbody { margin: 0; }\n"
    write(tokens, "static/app.css", text)

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert log_of(tokens) == ""


def test_hex_in_a_dark_root_block_inside_a_media_query_is_fine(tokens):
    extra = '@media (prefers-color-scheme: dark) {\n  :root:not([data-theme="light"]) {\n    --bg: #000000;\n  }\n}\n'
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + extra)

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert log_of(tokens) == ""


@pytest.mark.parametrize("selector", [
    ":root",
    ":root ",
    ':root[data-theme="dark"]',
    ':root:not([data-theme="light"])',
    ":root.dark",
    ':root,\n:root[data-theme="light"]',
])
def test_hex_in_a_real_root_selector_is_fine(tokens, selector):
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + f"{selector} {{\n  --bg: #000000;\n}}\n")

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert log_of(tokens) == ""


@pytest.mark.parametrize("selector", [
    ":root .card",
    ':root[data-theme="dark"] .card',
    ":root > main",
    ":root::before",
    ":root, .card",
])
def test_hex_in_a_rule_that_only_starts_with_root_is_flagged(tokens, selector):
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + f"{selector} {{ color: #ff0000; }}\n")

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert "#ff0000 outside :root" in log_of(tokens)


@pytest.mark.parametrize("selector", [
    ".card, :root",
    ".dark :root",
    "main > :root",
])
def test_hex_in_a_rule_that_only_ends_with_root_is_flagged(tokens, selector):
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + f"{selector} {{ color: #ff0000; }}\n")

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert "#ff0000 outside :root" in log_of(tokens)


def test_an_open_root_brace_in_a_comment_does_not_hide_the_rest(tokens):
    extra = "/* tokens go in :root { here */\n.card { color: #ff0000; }\n"
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + extra)

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert "static/app.css:7 #ff0000 outside :root" in log_of(tokens)


def test_an_open_root_brace_in_page_text_does_not_hide_a_style_block(tokens):
    write(tokens, "templates/page.html", "<p>Write :root { first</p>\n<style>p { color: #123456; }</style>\n")

    gate_edit.check_colours(tokens, config, "s1", "templates/page.html")

    assert "templates/page.html:2 #123456 outside :root" in log_of(tokens)


def test_a_root_block_in_a_page_style_block_still_counts(tokens):
    write(tokens, "templates/page.html", "<style>\n:root {\n  --bg: #123456;\n}\n</style>\n")

    gate_edit.check_colours(tokens, config, "s1", "templates/page.html")

    assert log_of(tokens) == ""


def test_a_root_block_after_a_comment_still_counts(tokens):
    extra = "/* dark tokens */ :root[data-theme=\"dark\"] {\n  --bg: #000000;\n}\n"
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + extra)

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert log_of(tokens) == ""


def test_a_root_block_in_a_second_style_block_still_counts(tokens):
    text = '<style>@import url(base.css)</style>\n<style>\n:root {\n  --bg: #123456;\n}\n</style>\n'
    write(tokens, "templates/page.html", text)

    gate_edit.check_colours(tokens, config, "s1", "templates/page.html")

    assert log_of(tokens) == ""


def test_a_comment_about_root_does_not_hide_the_next_rule(tokens):
    extra = "/* Tokens live in :root, not here */\n.card { color: #ff0000; }\n"
    write(tokens, "static/app.css", tokens.joinpath("static/app.css").read_text() + extra)

    gate_edit.check_colours(tokens, config, "s1", "static/app.css")

    assert "static/app.css:7 #ff0000 outside :root" in log_of(tokens)


def test_page_text_about_root_does_not_hide_a_style_block(tokens):
    write(tokens, "templates/page.html", "<p>Set colours in :root first</p>\n<style>p { color: #123456; }</style>\n")

    gate_edit.check_colours(tokens, config, "s1", "templates/page.html")

    assert "templates/page.html:2 #123456 outside :root" in log_of(tokens)


def test_colour_in_a_page_style_block_is_flagged(tokens):
    write(tokens, "templates/page.html", "<style>\np { color: #123456; }\n</style>\n")

    gate_edit.check_colours(tokens, config, "s1", "templates/page.html")

    assert "templates/page.html:2 #123456 outside :root" in log_of(tokens)


def test_inline_style_is_flagged(tokens):
    write(tokens, "templates/page.html", '<p style="color:#123456">x</p>\n')

    gate_edit.check_colours(tokens, config, "s1", "templates/page.html")

    assert "#123456 outside :root" in log_of(tokens)


def test_chart_colours_in_a_script_block_are_left_alone(tokens):
    write(tokens, "templates/page.html", '<script>\nconst bar = "#123456";\nconst line = "rgb(1, 2, 3)";\n</script>\n')

    gate_edit.check_colours(tokens, config, "s1", "templates/page.html")

    assert log_of(tokens) == ""


@pytest.mark.parametrize("name, text, colour", [
    ("page.html", '<p style="color:#123456">{{ title }}</p>\n', "#123456"),
    ("page.css", "p { color: #123456; } a { color: #654321; }\n", "#123456"),
    ("page.css", "p { color: #123456; } a { color: #654321; }\n", "#654321"),
    ("page.html", '<rect fill="#123456"/>\n', "#123456"),
    ("page.html", '<td bgcolor="#fff">x</td>\n', "#fff"),
    ("page.html", "<td bgcolor=#fff>{{ x }}</td>\n", "#fff"),
    ("page.css", "p {\n  background: linear-gradient(\n    #123456,\n    #654321\n  );\n}\n", "#123456"),
    ("page.css", "p {\n  background: linear-gradient(\n    #123456,\n    #654321\n  );\n}\n", "#654321"),
])
def test_real_hex_in_every_shape_is_flagged(tokens, name, text, colour):
    write(tokens, name, text)

    gate_edit.check_colours(tokens, config, "s1", name)

    assert f"{colour} outside :root" in log_of(tokens)


@pytest.mark.parametrize("line", [
    '#header { margin: 0; }',
    'a:hover #bad { margin: 0; }',
    '#bad,\n#fed { margin: 0; }',
    '#bad > p { margin: 0; }',
    '<a href="#abc">x</a>',
    '<a href="https://example.com/#abc">x</a>',
    '<button data-target="#abc">x</button>',
    '<p>&#123;</p>',
    '<p>Ticket #123 is open</p>',
    '{# abc #}{#abc#}',
])
def test_things_that_only_look_like_hex_are_left_alone(tokens, line):
    write(tokens, "templates/page.html", f"<style>{line}</style>\n" if "{ margin" in line else f"{line}\n")

    gate_edit.check_colours(tokens, config, "s1", "templates/page.html")

    assert log_of(tokens) == ""


def test_url_reference_is_not_a_colour(tokens):
    write(tokens, "page.css", "rect { fill: url(#abc); }\n")

    gate_edit.check_colours(tokens, config, "s1", "page.css")

    assert log_of(tokens) == ""


def test_project_with_no_tokens_file_setting_is_skipped(repo):
    write(repo, "style.css", "p { color: rgb(1, 2, 3); }\n")

    gate_edit.check_colours(repo, {**config, "tokens_file": ""}, "s1", "style.css")

    assert log_of(repo) == ""


def test_missing_tokens_file_skips_the_check_and_says_so_once(repo):
    write(repo, "style.css", "p { color: rgb(1, 2, 3); }\n")

    gate_edit.check_colours(repo, config, "s1", "style.css")
    gate_edit.check_colours(repo, config, "s1", "style.css")

    assert log_of(repo).count("FLAG raw-colour tokens file static/app.css not found, colour check skipped") == 1
    assert "not hex" not in log_of(repo)


def test_missing_tokens_file_is_not_mentioned_for_other_file_types(repo):
    gate_edit.check_colours(repo, config, "s1", "app.py")

    assert log_of(repo) == ""


def test_other_file_types_are_skipped_for_colours(tokens):
    write(tokens, "notes.md", "p { color: rgb(1, 2, 3); }\n")

    gate_edit.check_colours(tokens, config, "s1", "notes.md")

    assert log_of(tokens) == ""


def test_exempt_file_is_skipped_for_colours(tokens):
    write(tokens, "scripts/page.css", "p { color: rgb(1, 2, 3); }\n")

    gate_edit.check_colours(tokens, config, "s1", "scripts/page.css")

    assert log_of(tokens) == ""


# ---------- files Claude reads: writing-for-agents first (milestone 3) ----------

@pytest.mark.parametrize("name", ["SKILL.md", "skills/report/SKILL.md", "CLAUDE.md", "docs/CLAUDE.md",
                                  "rules/code-work.md", ".claude/rules/style.md", "skills/report/MECHANICS.md",
                                  "skills/report/refs/more.md", "agents/reviewer.md", ".claude/agents/helper.md"])
def test_text_claude_reads_without_the_writing_skill_is_logged(repo, name):
    gate_edit.check_agent_text(repo, config, "s1", name)

    assert f"WOULD-BLOCK writing-for-agents {name}: writing-for-agents hasn't run this session" in log_of(repo)


@pytest.mark.parametrize("name", ["README.md", "docs/notes.md", "rules/check.py", "agents/run.py",
                                  "skills/report/run.py", "tracking_log.md", "myskills/a.md"])
def test_other_files_need_no_writing_skill(repo, name):
    gate_edit.check_agent_text(repo, config, "s1", name)

    assert log_of(repo) == ""


@pytest.mark.parametrize("skill", ["writing-for-agents", "ticket-flow:writing-for-agents"])
def test_text_claude_reads_after_the_writing_skill_is_fine(repo, skill):
    gate_edit.note_skill("s1", skill)

    gate_edit.check_agent_text(repo, config, "s1", "skills/report/SKILL.md")

    assert log_of(repo) == ""


def test_the_writing_skill_in_another_session_does_not_count(repo):
    gate_edit.note_skill("s2", "writing-for-agents")

    gate_edit.check_agent_text(repo, config, "s1", "CLAUDE.md")

    assert "WOULD-BLOCK writing-for-agents" in log_of(repo)


def test_each_skill_counts_only_for_its_own_check(repo):
    gate_edit.note_skill("s1", "ui-standards")
    gate_edit.check_agent_text(repo, config, "s1", "CLAUDE.md")
    gate_edit.note_skill("s2", "writing-for-agents")
    gate_edit.check_skill(repo, config, "s2", "static/app.css")

    assert "WOULD-BLOCK writing-for-agents CLAUDE.md" in log_of(repo)
    assert "WOULD-BLOCK skipped-skill static/app.css" in log_of(repo)


def test_a_skill_file_in_an_exempt_folder_is_still_watched(repo):
    """Agreed 2026-12-13: no skip list for this guard."""
    gate_edit.check_agent_text(repo, config, "s1", "scripts/skills/a/SKILL.md")

    assert "WOULD-BLOCK writing-for-agents scripts/skills/a/SKILL.md" in log_of(repo)


# ---------- the gates.json guard: no git yet (final review must-fix 2), capitals (note 12) ----------

def fire_write(cwd, file):
    import io
    import json

    import gates
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(cwd), "tool_name": "Write",
             "tool_input": {"file_path": str(file), "content": json.dumps({"new_guards": "off"})}}
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def test_a_gates_json_write_in_a_folder_with_no_git_is_refused(tmp_path, capsys):
    """A ticket folder with a .claude/ folder (settings, dashboard messages) but no gates.json and no git yet."""
    ticket = tmp_path / "T-1"
    write(ticket, ".claude/settings.local.json", "{}")

    assert fire_write(ticket, ticket / ".claude" / "gates.json") == 2
    assert "gates-file" in capsys.readouterr().err
    assert not (ticket / ".claude" / "gates.json").exists()


@pytest.mark.parametrize("name", [".Claude/Gates.json", ".CLAUDE/GATES.JSON"])
def test_a_gates_json_write_with_other_capitals_is_refused(repo, name, capsys):
    assert fire_write(repo, repo / name) == 2
    assert "gates-file" in capsys.readouterr().err


def test_the_gates_file_guard_ignores_capitals(repo):
    gate_edit.check_gates_file(repo, "s1", ".Claude/Gates.JSON")

    assert "gates-file .Claude/Gates.JSON" in log_of(repo)
