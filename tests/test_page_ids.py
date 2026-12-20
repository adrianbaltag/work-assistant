"""One id = one element. The page (index.html) and the HTML the scripts build must never share an id:
$("f-status") returns the FIRST element with that id, so a clash makes one script read the other's box.
"""
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
ID = re.compile(r'(?<![\w-])id="([\w-]+)"')     # id="…", not data-id="…"


def page_ids():
    return ID.findall((ROOT / "templates" / "index.html").read_text(encoding="utf-8"))


def card_field_ids():
    """card.js builds one box per field: id="f-${key}" for each key in FIELDS."""
    card = (ROOT / "static" / "card.js").read_text(encoding="utf-8")
    fields = re.search(r"const FIELDS = \[(.*?)\];", card).group(1)
    return {"f-" + key for key in re.findall(r'"(\w+)"', fields)}


def script_ids():
    found = set(card_field_ids())
    for script in (ROOT / "static").glob("*.js"):
        found |= set(ID.findall(script.read_text(encoding="utf-8")))
    return found


def test_the_page_has_no_id_twice():
    ids = page_ids()
    assert len(ids) == len(set(ids)), sorted(i for i in set(ids) if ids.count(i) > 1)


def test_scripts_never_build_an_id_the_page_already_has():
    assert set(page_ids()) & script_ids() == set()


def test_the_card_fields_are_found():
    assert {"f-priority", "f-title", "f-working_on", "f-next"} <= card_field_ids()
    assert not {"f-status", "f-blocked_by", "f-folder"} & card_field_ids()     # gone with the cards (M3b)


# ---------- redesign M8: every action of today has its control on the new page ----------

MOCKUP = ROOT / "design-system" / "mockup-index.html"

# The 13 lines of "What you can do on the dashboard today" (plan.md), and for each line the controls the approved
# mock-up shows for it. A control is a piece of HTML that names it: an id, a class, a data- name, or a button's
# words. (what it is, the piece in the page, the piece in the mock-up when it is written another way there;
# None = the mock-up cannot show it, it is behaviour).
CONTROLS = {
    "1 the list, the filters, Clear": [
        ("the list", 'id="list"'), ("the tiles", 'id="tabs"'), ("one tile", "data-tab="),
        ("search", 'id="dash-q"'), ("status filter", 'id="dash-status"'), ("priority filter", 'id="dash-prio"'),
        ("Clear filters", 'id="dash-clear"'), ("page buttons", 'class="pager"'),
        ("the git line", 'class="pgit'), ("notes are behind", 'class="behind"'),
    ],
    "2 open a card: fields, goal, history, files": [
        ("a row opens its card", 'class="prow" data-open='), ("the card's title", 'id="m-title"'),
        ("the fields", 'id="f-title"'), ("the goal", "<h4>Goal</h4>"), ("the history", 'id="v-log"'),
        ("Read more", "Read more"), ("the files", 'id="m-tree"'), ("one file", "data-sel="),
    ],
    "3 change the fields, Save, the warning": [
        ("title", 'id="f-title"'), ("priority", 'id="f-priority"'), ("tags", 'id="f-tags"'),
        ("Jira key", 'id="f-jira"'), ("Save changes", 'id="v-save"'),
        ("Load the new version", 'id="v-reload"'), ("Save mine anyway", 'id="v-force"'),
    ],
    "4 Open in Jira, open the folder": [("Open in Jira", 'id="v-jira"'), ("Open notes folder", 'id="v-openfolder"')],
    "5 Note, Blocker, Unblock": [
        ("the text box", 'id="msg-text"'), ("Note", 'id="msg-note"'), ("Blocker", 'id="msg-blocker"'),
        ("Unblock", 'id="msg-unblock"'),
    ],
    "6 files": [
        ("New file", 'id="t-new"'), ("its folder", 'id="nf-dir"'), ("its name", 'id="nf-name"'),
        ("the edit box", 'id="v-text"'), ("Save", 'id="v-savefile"'), ("Undo changes", 'id="v-undo"'),
        ("Rename", 'id="v-renamebtn"'), ("the new name", 'id="v-rename"'), ("Save name", 'id="v-rename-ok"'),
        ("Delete", 'id="v-del"'), ("Yes, move to archive", 'id="v-del-yes"'), ("Upload", "Upload"),
        ("drop or paste", 'id="drop"'), ("a picture shown", 'class="imgprev"'),
    ],
    "7 Ask Claude, on a card and over all projects": [
        ("on a card", 'id="m-claude"'), ("over all projects", 'id="ask-chat"'), ("its page", 'data-page="ask"'),
        ("a ready question", 'class="chip"'), ("the question box", 'class="c-ask"'),
        ("Approve", ">Approve<"), ("Reject", ">Reject<"),
    ],
    "8 New project": [
        ("the button", 'id="new-project"'), ("ID", 'id="np-id"'), ("name", 'id="np-title"'),
        ("Work project", 'id="np-work"'), ("Created by", 'id="np-by"'), ("the pasted ticket", 'id="np-desc"'),
        ("Create", 'id="np-create"'),
    ],
    "9 Complete, the Completed tab, Restore": [
        ("Complete on a row", '<button type="button" class="pend"'), ("it asks first", 'id="cp-yes"'),
        ("where PROD_SCRIPTS is", 'id="cp-folder"'), ("Cancel", 'id="cp-cancel"'),
        ("the Completed tab", 'completed: ', 'data-tab="completed"'), ("Restore", 'aria-label="Restore '),
    ],
    "10 To do": [
        ("the page", 'data-page="todo"'), ("add", 'id="todo-add"'), ("the new todo", 'id="todo-new"'),
        ("done", 'class="tcheck"'), ("high flag", "ticon tflag"), ("change the text", 'class="tedit"'),
        ("its box", 'id="todo-edit"'), ("delete", "ticon tdel"), ("Clear done", "Clear done"),
        ("it asks first", "Yes, delete"), ("the count in the side bar", 'id="todo-n"'),
    ],
    "11 Ideas": [
        ("the page", 'data-page="ideas"'), ("add", 'id="idea-add"'), ("the new idea", 'id="idea-new"'),
        ("delete", "Delete idea: "), ("Start as project", "Start as project"), ("how to change one", 'id="idea-info"'),
    ],
    "12 the Slack button": [("the button", 'id="nav-slack"'), ("its list", 'id="slack-dd"'), ("one message", 'class="dd-item"')],
    "13 rows and buttons work from the keyboard": [
        ("a row is a real button", '<button type="button" class="prow"'),
        ("the row end is a real button", '<button type="button" class="pend"'),
        ("the focus ring", ":focus-visible{outline:"),
        ("the focus moves into an open card", '$("m-close").focus()', None),
    ],
}


def new_page_text():
    """Everything the new page is made of: the template, the scripts, the styles, and the ids card.js builds."""
    files = [ROOT / "templates" / "index.html", *sorted((ROOT / "static").glob("*.js")), ROOT / "static" / "app.css"]
    built = " ".join(f'id="{field}"' for field in sorted(card_field_ids()))
    return "\n".join(f.read_text(encoding="utf-8") for f in files) + "\n" + built


def test_every_action_of_today_has_its_control_on_the_new_page():
    page, mockup = new_page_text(), MOCKUP.read_text(encoding="utf-8")
    assert len(CONTROLS) == 13                                    # one entry per line of the list in plan.md
    not_on_mockup, not_on_page = [], []
    for line, controls in CONTROLS.items():
        for what, piece, *other in controls:
            in_mockup = other[0] if other else piece
            if in_mockup is not None and in_mockup not in mockup:
                not_on_mockup.append(f"{line}: {what} ({in_mockup})")
            if piece not in page:
                not_on_page.append(f"{line}: {what} ({piece})")
    assert not not_on_mockup, f"the test names a control the mock-up does not have: {not_on_mockup}"
    assert not not_on_page, f"the mock-up has these controls and the new page does not: {not_on_page}"


# Drawn is not enough: a script must also use each control (review note 6, M8). How the check finds that:
# - a control named by an id: a script names that id somewhere else than where it draws it ($("v-save"), "#v-save");
# - a control named by a data- name: a click handler looks for it (e.target.closest("[data-tab]"));
# - any other control: the piece of script that handles it is written here by hand. None = something you see,
#   nothing to press. The browser tests (tests/e2e) prove what each control then does.
USED_BY = {
    'class="pager"': 'e.target.closest("[data-go]")',
    'class="pgit': None, 'class="behind"': None, 'id="m-title"': None, "<h4>Goal</h4>": None,
    'class="imgprev"': None, ":focus-visible{outline:": None,
    'id="f-title"': '$("f-" + k).value', 'id="f-priority"': '$("f-" + k).value', 'id="f-tags"': '$("f-" + k).value',
    "Read more": 'e.target.closest("[data-more]")',
    "Upload": 'e.target.id === "t-upload"',
    'class="chip"': 'e.target.closest(".chip")',
    'class="c-ask"': 'box.querySelector("form").addEventListener("submit"',
    ">Approve<": 'yes.addEventListener("click"', ">Reject<": 'no.addEventListener("click"',
    '<button type="button" class="pend"': 'e.target.closest("[data-complete]")',
    "completed: ": 'e.target.closest("[data-tab]")',
    'aria-label="Restore ': 'e.target.closest("[data-restore]")',
    'class="tcheck"': 'act === "done"', "ticon tflag": 'act === "high"', 'class="tedit"': 'act === "edit"',
    "ticon tdel": 'act === "delete"', "Clear done": 'act === "clear"', "Yes, delete": 'act === "clear-yes"',
    "Delete idea: ": 'act === "delete"', "Start as project": 'act === "start"',
    'class="dd-item"': 'e.target.closest("[data-ts]")',
    '<button type="button" class="prow"': "openCard(row.dataset.open)",
    '$("m-close").focus()': '$("m-close").focus()',
}


def scripts_text():
    return "\n".join(f.read_text(encoding="utf-8") for f in sorted((ROOT / "static").glob("*.js")))


def not_used(scripts):
    """The controls of CONTROLS that no script uses, as "line: what (piece)"."""
    missing = []
    for line, controls in CONTROLS.items():
        for what, piece, *_ in controls:
            by_id, by_data = re.fullmatch(r'id="([\w-]+)"', piece), re.search(r"data-([\w-]+)=", piece)
            if piece in USED_BY:
                used = USED_BY[piece] is None or USED_BY[piece] in scripts
            elif by_id:
                elsewhere = scripts.replace(piece, "")              # without the place that draws it
                used = f'"{by_id[1]}"' in elsewhere or re.search(rf"#{re.escape(by_id[1])}\b", elsewhere) is not None
            elif by_data:
                used = f'e.target.closest("[data-{by_data[1]}]")' in scripts      # a click handler looks for it
            else:
                used = False                                         # no id, no data- name: say in USED_BY what uses it
            if not used:
                missing.append(f"{line}: {what} ({piece})")
    return missing


def test_a_script_uses_every_control_of_the_new_page():
    assert not_used(scripts_text()) == []


def test_the_check_names_a_control_that_is_drawn_and_never_used():
    scripts = scripts_text()
    for handler in ('"v-save": saveFields', 'act === "done"', 'e.target.closest("[data-tab]")'):
        assert handler in scripts                                   # the three handlers this test takes out
    broken = (scripts.replace('"v-save": saveFields, ', "").replace('act === "done"', "false")
              .replace('e.target.closest("[data-tab]")', "null"))
    assert 'id="v-save"' in broken and 'class="tcheck"' in broken   # all three are still drawn
    assert not_used(broken) == ['1 the list, the filters, Clear: one tile (data-tab=)',
                                '3 change the fields, Save, the warning: Save changes (id="v-save")',
                                '9 Complete, the Completed tab, Restore: the Completed tab (completed: )',
                                '10 To do: done (class="tcheck")']
