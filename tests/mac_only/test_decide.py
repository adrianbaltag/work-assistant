"""decide.py: the /decide script. Made-up folders only: the draft, the notes and the log all live under tmp_path."""
import pytest

import decide

ALL = {"options": "A: keep the old laptop. B: buy a new one.",
       "contrarian": "The old one still runs every tool you use.",
       "verdict": "Keep the old laptop one more year.",
       "choice": "Keep the old laptop",
       "why": "It still does the job and the money waits.",
       "turned-down": "B: buy a new one now."}


@pytest.fixture
def where(tmp_path):
    return decide.Places(state=tmp_path / "state" / "decide-draft.json", personal=tmp_path / "decisions",
                         log=tmp_path / "state" / "decide.log")


def fill(where, skip=()):
    for section in decide.SECTIONS:
        if section not in skip:
            decide.add(where, section, ALL[section])


def test_save_refuses_a_missing_section_and_names_it(where, tmp_path):
    decide.start(where, "Old laptop or new", project=None)
    fill(where, skip=("why",))
    with pytest.raises(decide.Refusal, match="why"):
        decide.save(where)
    assert not where.personal.exists() or not list(where.personal.glob("*.md"))


def test_no_verdict_before_the_contrarian(where):
    decide.start(where, "Old laptop or new", project=None)
    decide.add(where, "options", ALL["options"])
    with pytest.raises(decide.Refusal, match="contrarian"):
        decide.add(where, "verdict", ALL["verdict"])


def test_a_personal_note_lands_in_the_personal_folder(where):
    decide.start(where, "Old laptop or new", project=None)
    fill(where)
    note = decide.save(where, today="2026-12-14")
    assert note.parent == where.personal
    assert note.name == "2026-12-14-old-laptop-or-new.md"
    text = note.read_text(encoding="utf-8")
    for heading in ("## Why", "## Options turned down", "## Contrarian points", "## Verdict", "## Options"):
        assert heading in text
    assert "Choice: Keep the old laptop" in text
    assert not where.state.exists()                       # the draft is gone after the save


def test_a_project_note_lands_in_docs_decisions_with_the_next_number(where, tmp_path):
    repo = tmp_path / "made-up-repo"
    (repo / "docs" / "decisions").mkdir(parents=True)
    (repo / "docs" / "decisions" / "0001-csv-not-database.md").write_text("# CSV\n", encoding="utf-8")
    decide.start(where, "Flask or plain scripts", project=repo)
    fill(where)
    note = decide.save(where, today="2026-12-14")
    assert note == repo / "docs" / "decisions" / "0002-flask-or-plain-scripts.md"


def test_list_shows_date_and_choice(where, tmp_path):
    decide.start(where, "Old laptop or new", project=None)
    fill(where)
    decide.save(where, today="2026-12-14")
    assert decide.listing(where, project=None) == ["2026-12-14  Keep the old laptop  (Old laptop or new)"]


def test_add_before_start_is_refused(where):
    with pytest.raises(decide.Refusal, match="start"):
        decide.add(where, "options", "x")


def test_an_unknown_section_is_refused(where):
    decide.start(where, "Old laptop or new", project=None)
    with pytest.raises(decide.Refusal, match="section"):
        decide.add(where, "mood", "x")


def test_main_refusal_is_one_line_and_exit_1(where, capsys):
    assert decide.main(["save"], where=where) == 1
    assert "start" in capsys.readouterr().err


def git_repo(folder):
    import subprocess
    folder.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    return folder


def draft_project(where):
    import json
    return json.loads(where.state.read_text(encoding="utf-8"))["project"]


def test_start_inside_a_repo_picks_that_repo(where, tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "made-up-repo")
    (repo / "src").mkdir()
    monkeypatch.chdir(repo / "src")
    assert decide.main(["start", "CSV or SQLite"], where=where) == 0
    assert decide.Path(draft_project(where)).resolve() == repo.resolve()


def test_start_personal_inside_a_repo_is_personal(where, tmp_path, monkeypatch):
    monkeypatch.chdir(git_repo(tmp_path / "made-up-repo"))
    assert decide.main(["start", "Old laptop or new", "--personal"], where=where) == 0
    assert draft_project(where) is None


def test_start_outside_any_repo_is_personal(where, tmp_path, monkeypatch):
    (tmp_path / "plain").mkdir()
    monkeypatch.chdir(tmp_path / "plain")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert decide.main(["start", "Old laptop or new"], where=where) == 0
    assert draft_project(where) is None
