"""second_brain.py: one person's folder of lasting facts (plugin 0.2.4, plan 2026-12-06; its own place since M5).

    <brain_folder>/index.md      the list of every page, grouped by category
    <brain_folder>/servers/x.md  one page per thing, every fact dated

Folders are fake (tmp_path), all names and values are made up.
"""
import os
import stat
import sys

import pytest

import second_brain as sb

GOOD_INDEX = """# Second brain: index

Team words: see [GLOSSARY.md](../GLOSSARY.md), the word list for all of work_repos.

## servers
Holds: where things run and where files live.
- [Report server](servers/report-server.md): what is on it, folder by folder.

## people
Holds: who knows or owns what, and how to reach them.
"""


def brain(tmp_path, index=GOOD_INDEX, pages=("servers/report-server.md",)):
    """A fake _2nd_brain with this index.md and these pages (one line of text each)."""
    folder = tmp_path / "work_repos" / sb.BRAIN
    folder.mkdir(parents=True)
    (folder / "servers").mkdir()
    (folder / "people").mkdir()
    if index is not None:
        (folder / sb.INDEX).write_text(index, encoding="utf-8")
    for page in pages:
        (folder / page).parent.mkdir(parents=True, exist_ok=True)
        (folder / page).write_text("# A page\n- 2026-12-06: a fact.\n", encoding="utf-8")
    return folder


# ---------- make_starter: the hook makes the folder at the first session in work_repos ----------

def test_make_starter_makes_the_folder_the_index_and_ten_categories(tmp_path):
    folder = tmp_path / sb.BRAIN
    assert sb.make_starter(folder) is True
    for name in sb.CATEGORIES:
        assert (folder / name).is_dir()
    index = (folder / sb.INDEX).read_text(encoding="utf-8")
    for name, holds in sb.CATEGORIES.items():
        assert f"## {name}\nHolds: {holds}" in index
    assert "GLOSSARY" not in index                            # M5: new starters have no glossary line


def test_the_starter_brain_has_no_problems(tmp_path):
    sb.make_starter(tmp_path / sb.BRAIN)
    assert sb.check_index(tmp_path / sb.BRAIN) == []


def test_make_starter_leaves_an_existing_index_alone(tmp_path):
    folder = brain(tmp_path)
    assert sb.make_starter(folder) is False
    assert (folder / sb.INDEX).read_text(encoding="utf-8") == GOOD_INDEX
    assert not (folder / "apis").exists()                     # a category the person left out stays out


def test_make_starter_with_no_folder_above_says_what_to_fix(tmp_path):
    with pytest.raises(sb.BrainError) as err:
        sb.make_starter(tmp_path / "work_repos" / sb.BRAIN)
    assert "brain_folder=" in str(err.value) and "settings.ini" in str(err.value)
    assert not (tmp_path / "work_repos").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="chmod cannot lock a folder on Windows")
def test_make_starter_in_a_locked_folder_says_what_to_fix(tmp_path):
    folder = tmp_path / "work_repos" / sb.BRAIN
    folder.mkdir(parents=True)
    folder.chmod(stat.S_IRUSR | stat.S_IXUSR)                 # read-only: index.md cannot be made
    try:
        with pytest.raises(sb.BrainError) as err:
            sb.make_starter(folder)
    finally:
        folder.chmod(stat.S_IRWXU)
    assert "index.md" in str(err.value) and "close" in str(err.value)


# ---------- read_index ----------

def test_read_index_gives_each_category_its_holds_line_and_pages(tmp_path):
    index = sb.read_index(brain(tmp_path))
    servers = index["categories"]["servers"]
    assert servers["holds"] == "where things run and where files live."
    assert servers["pages"] == [{"title": "Report server", "link": "servers/report-server.md",
                                 "summary": "what is on it, folder by folder.", "line": 7}]
    assert index["categories"]["people"]["pages"] == []


def test_read_index_with_no_index_file_says_what_to_fix(tmp_path):
    with pytest.raises(sb.BrainError) as err:
        sb.read_index(brain(tmp_path, index=None))
    assert "index.md" in str(err.value)


# ---------- check_index: each problem is one plain sentence that says what to fix ----------

def problems(tmp_path, index=GOOD_INDEX, pages=("servers/report-server.md",), extra=()):
    folder = brain(tmp_path, index, pages)
    for name in extra:
        (folder / name).mkdir()
    return sb.check_index(folder)


def test_a_good_index_has_no_problems(tmp_path):
    assert problems(tmp_path) == []


def test_a_category_folder_with_no_heading(tmp_path):
    found = problems(tmp_path, extra=["queues"])
    assert found == ["Folder queues/ has no `## queues` heading in index.md: add the heading and a `Holds:` line."]


def test_a_heading_with_no_holds_line(tmp_path):
    index = GOOD_INDEX.replace("Holds: who knows or owns what, and how to reach them.\n", "")
    found = problems(tmp_path, index)
    assert found == ["`## people` in index.md has no `Holds:` line under it: add one line that says what the folder holds."]


def test_a_heading_with_no_folder(tmp_path):
    index = GOOD_INDEX + "\n## queues\nHolds: message queues.\n"
    assert problems(tmp_path, index) == ["`## queues` in index.md has no folder queues/: make the folder."]


def test_a_page_with_no_index_line(tmp_path):
    found = problems(tmp_path, pages=("servers/report-server.md", "people/team-lead.md"))
    assert found == ["people/team-lead.md has no line in index.md: add `- [<title>](people/team-lead.md): "
                     "<one line>` under `## people`."]


def test_an_index_line_whose_file_is_gone(tmp_path):
    found = problems(tmp_path, pages=())
    assert found == ["Line 7 of index.md points at servers/report-server.md, which is not there: "
                     "fix the link or take the line out."]


def test_a_page_loose_in_the_root(tmp_path):
    folder = brain(tmp_path)
    (folder / "notes.md").write_text("x", encoding="utf-8")
    assert sb.check_index(folder) == ["notes.md sits loose in _2nd_brain: move it into the category folder it "
                                      "belongs to and list it in index.md."]


def test_a_line_outside_any_category(tmp_path):
    index = GOOD_INDEX.replace("# Second brain: index\n", "# Second brain: index\nSome loose words.\n")
    found = problems(tmp_path, index)
    assert found == ["Line 2 of index.md is outside any category: only the title goes above the first `## ` "
                     "heading."]


def test_an_odd_line_inside_a_category(tmp_path):
    index = GOOD_INDEX.replace("- [Report server]", "* Report server, see [here]")
    found = problems(tmp_path, index)
    assert found[0].startswith("Line 7 of index.md is not a page line: write it as `- [<title>](servers/<page>.md): ")


def test_a_page_listed_under_the_wrong_category(tmp_path):
    index = GOOD_INDEX.replace("(servers/report-server.md)", "(people/report-server.md)")
    found = problems(tmp_path, index, pages=("servers/report-server.md", "people/report-server.md"))
    assert "Line 7 of index.md is under `## servers` but points into people/: move the line under `## people`." in found


def test_a_missing_index_is_one_problem(tmp_path):
    assert problems(tmp_path, index=None) == ["_2nd_brain has no index.md: make it, with one `## <category>` "
                                              "heading and a `Holds:` line per folder."]


def test_windows_line_endings_and_capitals_in_links_still_match(tmp_path):
    index = GOOD_INDEX.replace("\n", "\r\n").replace("servers/report-server.md", "servers/Report-Server.md")
    folder = brain(tmp_path, index, pages=("servers/Report-Server.md",))
    assert sb.check_index(folder) == []


# ---------- find_secret: the gate keeps logins out of the brain ----------

@pytest.mark.parametrize("text, kind", [
    ("token: xoxp-1234567890-0987654321-abcdefABCDEF", "a token"),
    ("use ghp_abcdefghijklmnopqrstuvwxyz0123456789 to pull", "a token"),
    ("key sk-ant-api03-abcdefghijklmnopqrstuvwxyz012345", "a token"),
    ("glpat-abcdefghij0123456789", "a token"),
    ("AKIAABCDEFGHIJKLMNOP", "a token"),
    ("Authorization: Bearer abcdefghijklmnop0123456789", "a token"),
    ("api_key = 'a1b2c3d4e5f6g7h8i9j0k1l2'", "a token"),
    ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop", "a token"),
    ("password: Summer2026!", "a password"),
    ("Server=db1;User Id=svc;Password=hunter22;", "a password"),
    ("pwd=letmein7", "a password"),
    ("https://svc:s3cret@example.test/api", "a password"),
    ("-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----", "a private key"),
    ("-----BEGIN RSA PRIVATE KEY-----", "a private key"),
])
def test_secret_shapes_are_found(text, kind):
    assert sb.find_secret(text) == kind


@pytest.mark.parametrize("text", [
    "The password is kept in the team vault; ask the team lead for access.",
    "Set the token in the SLACK_USER_TOKEN environment variable.",
    "token: SLACK_USER_TOKEN",
    "password: <ask the team lead>",
    "password: ***",
    "password: $DB_PASSWORD",
    "password: %DB_PASSWORD%",
    "Login with your own user and password.",
    "ssh-keygen -t ed25519, then paste the .pub file into the profile page.",
    "https://example.test/api/v2/reports",
])
def test_plain_words_about_logins_pass(text):
    assert sb.find_secret(text) == ""


# ---------- is_paste: the prompt hook reminds Claude to save a pasted fact ----------

def test_five_lines_or_500_characters_is_a_paste():
    assert sb.is_paste("a\nb\nc\nd\ne")
    assert sb.is_paste("x" * 500)
    assert not sb.is_paste("a\nb\nc\nd")
    assert not sb.is_paste("x" * 499)
    assert not sb.is_paste("")


# ---------- index_for_claude: what the session-start hook hands Claude ----------

def test_a_short_index_is_handed_over_whole(tmp_path):
    assert sb.index_for_claude(brain(tmp_path)) == GOOD_INDEX


def windows_brain(tmp_path):
    """A fake brain whose index.md was saved on Windows: every line ends in \\r\\n (written as bytes)."""
    folder = brain(tmp_path)
    (folder / sb.INDEX).write_bytes(GOOD_INDEX.replace("\n", "\r\n").encode("utf-8"))
    return folder


def test_read_text_gives_plain_line_ends_for_an_index_saved_on_windows(tmp_path):
    assert "\r" not in sb.read_text(windows_brain(tmp_path))


def test_index_for_claude_has_plain_line_ends_for_an_index_saved_on_windows(tmp_path):
    assert sb.index_for_claude(windows_brain(tmp_path)) == GOOD_INDEX


def test_a_long_index_is_cut_to_its_headings_and_holds_lines(tmp_path):
    many = "".join(f"- [Page {n}](servers/page-{n}.md): a long line about page number {n}, to fill it.\n"
                   for n in range(100))
    index = GOOD_INDEX.replace("## people", many + "\n## people")
    short = sb.index_for_claude(brain(tmp_path, index))
    assert len(short) <= sb.INDEX_BUDGET
    assert "- servers/ (101 pages; over 20: split it into subfolders): where things run and where files live." in short
    assert "- people/ (0 pages): who knows or owns what" in short
    assert "Page 1" not in short
    assert "read only its `## <folder>` block in index.md" in short


# ---------- subfolders: a folder may hold folders, up to MAX_DEPTH deep ----------

NESTED_INDEX = GOOD_INDEX + """
## servers/lab
Holds: lab boxes only.
- [Lab box](servers/lab/box-1.md): the first lab box.
"""


def test_a_subfolder_with_its_heading_and_pages_has_no_problems(tmp_path):
    folder = brain(tmp_path, NESTED_INDEX, pages=("servers/report-server.md", "servers/lab/box-1.md"))
    assert sb.check_index(folder) == []


def test_a_subfolder_without_a_heading_is_found(tmp_path):
    folder = brain(tmp_path, pages=("servers/report-server.md", "servers/lab/box-1.md"))
    assert sb.check_index(folder) == [
        "Folder servers/lab/ has no `## servers/lab` heading in index.md: add the heading and a `Holds:` line."]


def test_a_page_line_under_the_parent_heading_but_in_a_subfolder_is_found(tmp_path):
    index = GOOD_INDEX.replace("folder by folder.\n", "folder by folder.\n- [Box](servers/lab/box-1.md): a box.\n")
    index += "\n## servers/lab\nHolds: lab boxes only.\n"
    folder = brain(tmp_path, index, pages=("servers/report-server.md", "servers/lab/box-1.md"))
    assert sb.check_index(folder) == [
        "Line 8 of index.md is under `## servers` but points into servers/lab/: move the line under `## servers/lab`."]


def test_a_heading_too_deep_is_found(tmp_path):
    index = GOOD_INDEX + "\n## servers/a/b/c\nHolds: too deep.\n"
    folder = brain(tmp_path, index)
    for part in ("servers/a/b/c",):
        (folder / part).mkdir(parents=True)
    for part in ("servers/a", "servers/a/b"):
        index += f"\n## {part}\nHolds: a level.\n"
    (folder / sb.INDEX).write_text(index, encoding="utf-8")
    assert sb.check_index(folder) == [
        "`## servers/a/b/c` in index.md is more than 3 folders deep: move its pages one level up, a deep path is hard "
        "to find."]


def test_the_map_is_a_tree_with_holds_lines_and_counts(tmp_path):
    folder = brain(tmp_path, NESTED_INDEX + "\n## apis\nHolds: how to call each service.\n",
                   pages=("servers/report-server.md", "servers/lab/box-1.md"))
    (folder / "apis").mkdir()
    assert sb.brain_map(folder) == [
        "- apis/ (0 pages): how to call each service.",
        "- people/ (0 pages): who knows or owns what, and how to reach them.",
        "- servers/ (1 pages): where things run and where files live.",
        "  - servers/lab/ (1 pages): lab boxes only.",
    ]


def test_index_for_claude_with_no_index_says_what_to_fix(tmp_path):
    with pytest.raises(sb.BrainError):
        sb.index_for_claude(brain(tmp_path, index=None))


def test_problems_and_failures_are_logged(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="second_brain"):
        with pytest.raises(sb.BrainError):
            sb.make_starter(tmp_path / "missing" / sb.BRAIN)
    assert "missing" in caplog.text


def test_the_folder_name_starts_with_an_underscore_so_it_is_no_ticket_and_no_card():
    """project_note.is_project_folder and the gate's ticket_file skip folders that start with _."""
    assert sb.BRAIN == "_2nd_brain" and sb.BRAIN.startswith("_")
    assert os.sep not in sb.BRAIN


# ---------- review round 1 (2026-12-06) ----------

def no_access(monkeypatch, method):
    """Path.<method> raises PermissionError for anything in the brain, as a folder with no access does on Windows."""
    from pathlib import Path
    original = getattr(Path, method)

    def denied(self, *args, **kwargs):
        if sb.BRAIN in str(self):
            raise PermissionError(13, "Permission denied", str(self))
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Path, method, denied)


def test_a_brain_folder_with_no_access_is_a_brain_error_not_a_crash(tmp_path, monkeypatch):
    (tmp_path / "work_repos").mkdir()
    no_access(monkeypatch, "is_file")
    with pytest.raises(sb.BrainError) as err:
        sb.make_starter(tmp_path / "work_repos" / sb.BRAIN)
    assert "_2nd_brain" in str(err.value)


def test_check_index_on_a_folder_that_cannot_be_listed_gives_one_problem(tmp_path, monkeypatch):
    folder = brain(tmp_path)
    no_access(monkeypatch, "iterdir")
    found = sb.check_index(folder)
    assert len(found) == 1 and "Couldn't read the folder _2nd_brain" in found[0]


def test_the_same_page_listed_twice_in_the_index(tmp_path):
    index = GOOD_INDEX.replace("folder by folder.\n", "folder by folder.\n"
                               "- [Report server 2](servers/report-server.md): the same page again.\n")
    assert problems(tmp_path, index) == ["Line 8 of index.md lists servers/report-server.md again (first on line 7): "
                                         "keep one line and take the other out."]


@pytest.mark.parametrize("text", [
    "- Password: stored in the team vault",
    "password: ask the team lead",
    "pwd = /home/user",
    "https://svc:$TOKEN@example.test/api",
    "https://svc:%TOKEN%@example.test/api",
])
def test_plain_words_after_password_pass(text):
    assert sb.find_secret(text) == ""


# ---------- review round 2 (2026-12-06): a password is judged by its shape (user's pick A) ----------
# The first word after "password:" counts when it has a digit or a symbol, wherever it sits on the line.
# Accepted gap (user, 2026-12-06): a password of letters only passes; the skill's rule is the first guard.

@pytest.mark.parametrize("text", [
    "| db1 | svc | password: hunter22 |",
    "user: svc / password: hunter22 / port 1521",
    "password: Summer2026! expires in June",
    "Password=hunter22 for the svc account",
])
def test_a_password_with_words_after_it_or_in_a_table_is_found(text):
    assert sb.find_secret(text) == "a password"


@pytest.mark.parametrize("text", [
    r"pwd = C:\Users\me",
    r"pwd: Z:\prod\scripts",
    "pwd=letmein",                                   # letters only: the accepted gap
    "password: ask.",
])
def test_a_windows_path_or_a_letters_only_word_passes(text):
    assert sb.find_secret(text) == ""


# ---------- review round 3 (2026-12-06) ----------

@pytest.mark.parametrize("text", ["password: Welcome!", "pwd=Secret!!", "password: Really?"])
def test_letters_with_a_symbol_at_the_end_are_a_password(text):
    assert sb.find_secret(text) == "a password"


@pytest.mark.parametrize("text", [
    "- Password: (ask the team lead)",
    "- Password: [team vault](https://vault.example.test/db1)",
    "- Password: `ask the lead`",
    "password: n/a",
    "Password: None",
    "password: TBD",
])
def test_brackets_backticks_and_no_value_words_are_no_password(text):
    assert sb.find_secret(text) == ""


# ---------- 0.2.5 (2026-12-06): a wrapped password (TODO.md gap, user's pick A) ----------
# The opening mark comes off first, then the word inside is judged like any other.

@pytest.mark.parametrize("text", [
    "password: `Hunter22`",
    "password: `Summer2026!`.",
    "password: (Summer2026!)",
    "password: [Hunter22]",
    "pwd=`letmein7`",
])
def test_a_password_in_backticks_or_brackets_is_found(text):
    assert sb.find_secret(text) == "a password"


@pytest.mark.parametrize("text", [
    "password: `ask`",                              # one word in backticks: no closing mark counted
    "password: [vault](https://vault.example.test/db1)",  # a one-word link: only the link text counts
    "password: (ask).",
    "password: `$DB_PASSWORD`",                     # a placeholder stays a placeholder inside the marks
    "password: `<ask the lead>`",
    "password: `n/a`",
])
def test_a_wrapped_word_or_placeholder_still_passes(text):
    assert sb.find_secret(text) == ""


# Review round 1 of 0.2.5: markdown also wraps code in double or triple backticks.
@pytest.mark.parametrize("text", ["password: ``Hunter22``", "password: ```Summer2026!```", "password: `(Hunter22)`"])
def test_a_password_in_double_or_triple_backticks_is_found(text):
    assert sb.find_secret(text) == "a password"


def test_a_dot_folder_with_a_draft_in_it_is_no_problem(tmp_path):
    """0.2.6: the project-summary skill writes its draft in _2nd_brain/.drafts/ while its checks run."""
    folder = brain(tmp_path)
    (folder / ".drafts").mkdir()
    (folder / ".drafts" / "DEMO-12.md").write_text("# DEMO-12 report mover\n", encoding="utf-8")
    assert sb.check_index(folder) == []


# ---------- a project folder: one index line, not one per page (redesign M1) ----------

def project_brain(tmp_path, home, lines=""):
    """A fake brain with one project folder, <home>/late-orders/ (4 pages, 3 sub-folders), and these index lines
    under `## <home>`."""
    index = GOOD_INDEX + f"\n## {home}\nHolds: one folder per project.\n" + lines
    folder = brain(tmp_path, index=index, pages=(
        "servers/report-server.md", f"{home}/late-orders/overview.md", f"{home}/late-orders/handoff.md",
        f"{home}/late-orders/requirements.md", f"{home}/late-orders/meetings/2026-12-18.md",
        f"{home}/late-orders/raw/old/tracking_log.md"))
    (folder / home / "late-orders" / "drafts").mkdir()
    return folder


@pytest.mark.parametrize("home", ["projects", "completed_projects"])
def test_a_project_folder_needs_one_index_line_not_one_per_page(tmp_path, home):
    line = f"- [Late orders]({home}/late-orders/overview.md): the late orders report.\n"
    assert sb.check_index(project_brain(tmp_path, home, line)) == []


@pytest.mark.parametrize("home", ["projects", "completed_projects"])
def test_a_project_folder_with_no_index_line_is_named(tmp_path, home):
    problems = sb.check_index(project_brain(tmp_path, home))
    assert len(problems) == 1
    assert f"{home}/late-orders/overview.md has no line" in problems[0] and f"under `## {home}`" in problems[0]


def test_an_index_line_for_another_page_of_a_project_folder_is_named(tmp_path):
    lines = ("- [Late orders](projects/late-orders/overview.md): the late orders report.\n"
             "- [Late orders handoff](projects/late-orders/handoff.md): where it stands.\n"
             "- [A meeting](projects/late-orders/meetings/2026-12-18.md): what was said.\n")
    problems = sb.check_index(project_brain(tmp_path, "projects", lines))
    assert len(problems) == 2 and all("Take the line out" in said for said in problems)
    assert "projects/late-orders/handoff.md" in problems[0] and "meetings/2026-12-18.md" in problems[1]


def test_a_project_line_under_the_wrong_heading_is_named(tmp_path):
    folder = project_brain(tmp_path, "projects")
    index = (folder / sb.INDEX).read_text(encoding="utf-8").replace(
        "Holds: who knows or owns what, and how to reach them.\n",
        "Holds: who knows or owns what, and how to reach them.\n"
        "- [Late orders](projects/late-orders/overview.md): the late orders report.\n")
    (folder / sb.INDEX).write_text(index, encoding="utf-8")
    problems = sb.check_index(folder)
    assert len(problems) == 1 and "under `## people` but points into projects/" in problems[0]


def test_a_heading_for_a_project_folder_is_named(tmp_path):
    lines = ("- [Late orders](projects/late-orders/overview.md): the late orders report.\n"
             "\n## projects/late-orders\nHolds: the late orders project.\n")
    problems = sb.check_index(project_brain(tmp_path, "projects", lines))
    assert len(problems) == 1 and "`## projects/late-orders`" in problems[0] and "needs no heading" in problems[0]


def test_a_folder_in_projects_with_no_overview_keeps_the_old_rule(tmp_path):
    index = GOOD_INDEX + ("\n## projects\nHolds: one folder per project.\n"
                          "\n## projects/late-orders\nHolds: the late orders project.\n"
                          "- [Late orders plan](projects/late-orders/plan.md): the steps.\n")
    folder = brain(tmp_path, index=index, pages=("servers/report-server.md", "projects/late-orders/plan.md"))
    assert sb.check_index(folder) == []


def test_a_heading_for_a_folder_inside_a_project_folder_is_named(tmp_path):
    lines = ("- [Late orders](projects/late-orders/overview.md): the late orders report.\n"
             "\n## projects/late-orders/meetings\nHolds: what was said.\n")
    problems = sb.check_index(project_brain(tmp_path, "projects", lines))
    assert len(problems) == 1
    assert "`## projects/late-orders/meetings`" in problems[0] and "needs no heading" in problems[0]


# ---------- M3a: the To do list, the Ideas list and the team words sit at the top ----------

def test_todos_ideas_and_the_glossary_may_sit_at_the_top_of_the_brain(tmp_path):
    folder = brain(tmp_path)
    for name in ("todos.md", "ideas.md", "GLOSSARY.md"):
        (folder / name).write_text("x", encoding="utf-8")
    assert sb.check_index(folder) == []
    (folder / "notes.md").write_text("x", encoding="utf-8")
    assert sb.check_index(folder) == ["notes.md sits loose in _2nd_brain: move it into the category folder it "
                                      "belongs to and list it in index.md."]
