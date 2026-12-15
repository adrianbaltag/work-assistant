"""Milestone 18c: words and files. "I don't understand" or `?` hands the wait-what steps, the glossary guard, the
decisions guard. (The dashboard how-to is tested in tests/test_two_way_hooks.py.)

Each guard refuses where the project has "new_guards": "on", else it logs; each text is handed there, else
WOULD-HAND is logged (gate_hand). All folders are fake (tmp_path), every word made up.
"""

import io
import json
from pathlib import Path

import pytest

import gate_edit
import gate_hand
import gate_words
import gates

REPO = Path(__file__).resolve().parents[2]
STEPS = "Your last message did not land"


@pytest.fixture(autouse=True)
def home(monkeypatch):
    """The gates find second_brain.py (the secret shapes) in this repo, as on a laptop."""
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: REPO)


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def guards_on(repo):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def handed(capsys):
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""


def prompt(repo, words):
    return {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(repo), "prompt": words,
            "prompt_id": "p1", "transcript_path": str(repo.parent / "transcript.jsonl")}


def write(repo, name, content="x", when="PreToolUse", tool="Write"):
    return {"hook_event_name": when, "session_id": "s1", "cwd": str(repo), "tool_name": tool,
            "tool_input": {"file_path": str(repo / name), "content": content}}


# ---------- "I don't understand" or ? ----------

@pytest.mark.parametrize("words", ["I don't understand", "i dont understand", "I do not understand this part",
                                   "sorry, I don’t undertand", "dont undrestand", "Don't understnd.", "?", "??",
                                   " ? "])
def test_each_spelling_hands_the_wait_what_steps(repo, capsys, words):
    guards_on(repo)

    fire(prompt(repo, words))

    assert STEPS in handed(capsys)


def test_the_steps_come_every_time(repo, capsys):
    guards_on(repo)

    fire(prompt(repo, "?"))
    first = handed(capsys)
    fire(prompt(repo, "?"))

    assert STEPS in first and STEPS in handed(capsys)


@pytest.mark.parametrize("words", ["I understand", "why?", "what does ? mean", "???", "I don't understate it",
                                   "do not understanding"])
def test_other_words_hand_nothing(repo, capsys, words):
    guards_on(repo)

    fire(prompt(repo, words))

    assert STEPS not in handed(capsys)


def test_the_steps_are_only_logged_without_the_switch(repo, capsys):
    guards_off(repo)
    fire(prompt(repo, "?"))

    assert handed(capsys) == ""
    assert "WOULD-HAND rules-wait-what typed" in log_of(repo)


def test_the_steps_are_the_wait_what_skill_body_with_its_credit():
    skill = gate_words.WAIT_WHAT.read_text(encoding="utf-8")
    body = gate_hand.skill_body(skill)

    assert skill.startswith("---\nname: wait-what\n")
    assert "mattpocock/skills" in skill and "LICENSE-mattpocock-skills.txt" in skill
    assert body.startswith(STEPS) and "---" not in body and "mattpocock" not in body
    assert 0 < len(body) <= gate_hand.MAX_TEXT


def test_wait_what_steps_too_long_to_hand_hand_nothing_and_are_flagged(repo, capsys, monkeypatch, tmp_path):
    """The cap holds on the body that is handed, at run time: a longer skill must not ride on the event."""
    guards_on(repo)
    monkeypatch.setattr(gate_hand, "SKILLS", tmp_path / "skills")
    skill = tmp_path / "skills" / "wait-what" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: wait-what\n---\n" + STEPS + "x" * gate_hand.MAX_TEXT + "\n", encoding="utf-8")

    fire(prompt(repo, "?"))

    assert handed(capsys) == ""
    assert "FLAG rules-text" in log_of(repo) and "wait-what/SKILL.md" in log_of(repo)


# ---------- the glossary guard ----------

@pytest.mark.parametrize("line", ["Lab login: password: Hunter22!", "The wiki: https://wiki.example.test/team",
                                  "See www.example.test", "Old box: http://10.0.0.1/admin"])
def test_a_login_or_an_address_in_the_glossary_is_refused(repo, capsys, line):
    guards_on(repo)

    assert fire(write(repo, "GLOSSARY.md", f"# Glossary\n\n- **Lab**: the test bench. {line}\n")) == 2
    err = capsys.readouterr().err
    assert "glossary" in err and "brain" in err


def test_an_edit_that_adds_an_address_is_refused(repo):
    guards_on(repo)
    (repo / "GLOSSARY.md").write_text("# Glossary\n\n- **Lab**: the test bench.\n", encoding="utf-8")
    event = write(repo, "GLOSSARY.md", tool="Edit")
    event["tool_input"] = {"file_path": str(repo / "GLOSSARY.md"), "old_string": "the test bench.",
                           "new_string": "the test bench, https://lab.example.test"}

    assert fire(event) == 2


def test_plain_words_in_the_glossary_and_addresses_elsewhere_are_allowed(repo):
    guards_on(repo)

    assert fire(write(repo, "GLOSSARY.md", "# Glossary\n\n- **Lab**: the test bench.\n")) == 0
    assert fire(write(repo, "notes.md", "https://wiki.example.test\n")) == 0
    assert "glossary" not in log_of(repo)


def test_a_glossary_address_only_logs_without_the_switch(repo):
    guards_off(repo)
    assert fire(write(repo, "GLOSSARY.md", "https://wiki.example.test\n")) == 0
    assert "WOULD-BLOCK glossary" in log_of(repo)


def test_without_the_secret_shapes_the_address_check_still_runs(repo, monkeypatch):
    guards_on(repo)
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: None)

    assert fire(write(repo, "GLOSSARY.md", "https://wiki.example.test\n")) == 2
    assert "FLAG glossary" in log_of(repo)


def team_glossary(tmp_path, switch="on"):
    """The work folder's one GLOSSARY.md sits at its top, outside the ticket folders; a ticket folder below it."""
    top = tmp_path / "work_jira"
    ticket = top / "NEW-1"
    (ticket / ".claude").mkdir(parents=True)
    (ticket / ".claude" / "gates.json").write_text(json.dumps({"new_guards": switch}), encoding="utf-8")
    return top / "GLOSSARY.md", ticket


def test_the_team_glossary_outside_the_ticket_goes_by_the_ticket_session(tmp_path, capsys):
    glossary, ticket = team_glossary(tmp_path)
    event = write(ticket, "x", "https://wiki.example.test\n")
    event["tool_input"]["file_path"] = str(glossary)

    assert fire(event) == 2
    assert "glossary" in capsys.readouterr().err
    assert "BLOCKED glossary" in log_of(ticket)


def test_the_team_glossary_only_logs_without_the_switch_and_plain_words_pass(tmp_path):
    glossary, ticket = team_glossary(tmp_path, switch="off")
    event = write(ticket, "x", "https://wiki.example.test\n")
    event["tool_input"]["file_path"] = str(glossary)
    plain = write(ticket, "x", "# Glossary\n\n- **Lab**: the test bench.\n")
    plain["tool_input"]["file_path"] = str(glossary)

    assert fire(event) == 0
    assert "WOULD-BLOCK glossary" in log_of(ticket)
    guards_on(ticket)
    assert fire(plain) == 0


# ---------- the decisions guard ----------

def make_decision(repo, name="docs/decisions/0001-one-glossary.md"):
    """Claude writes a new decision record: the check before, the file lands, the check after."""
    fire(write(repo, name))
    file = repo / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("# One glossary\n", encoding="utf-8")
    fire(write(repo, name, when="PostToolUse"))


def test_a_new_decision_record_hands_the_brain_text_once(repo, capsys):
    guards_on(repo)

    make_decision(repo)
    first = handed(capsys)
    make_decision(repo)

    assert "decision record" in first and "second-brain" in first and "yes" in first
    assert handed(capsys) == ""


def test_each_new_decision_record_hands_it(repo, capsys):
    guards_on(repo)
    make_decision(repo)
    capsys.readouterr()

    make_decision(repo, "docs/decisions/0002-review-notes.md")

    assert "decision record" in handed(capsys)


def test_an_edit_of_a_decision_record_hands_nothing(repo, capsys):
    guards_on(repo)
    file = repo / "docs" / "decisions" / "0001-one-glossary.md"
    file.parent.mkdir(parents=True)
    file.write_text("# One glossary\n", encoding="utf-8")

    fire(write(repo, "docs/decisions/0001-one-glossary.md", tool="Edit"))
    fire(write(repo, "docs/decisions/0001-one-glossary.md", when="PostToolUse", tool="Edit"))

    assert handed(capsys) == ""


def test_a_new_file_outside_docs_decisions_hands_nothing(repo, capsys):
    guards_on(repo)

    make_decision(repo, "docs/notes/0001.md")

    assert handed(capsys) == ""
