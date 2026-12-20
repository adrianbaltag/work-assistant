"""The dashboard's paging maths (static/paging.js), run in Node.

These skip when Node is not installed (normal on the work laptop); they run on the Mac.
The browser runs the same file, so what passes here works in Edge/Chrome too.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).parent.parent / "static"
PAGING_JS = STATIC / "paging.js"


@pytest.fixture
def js():
    """js("pageList", 12, 6) = call that function from paging.js in Node and get its answer back."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed (normal on the work laptop)")

    def run(name, *args):
        call = f"{name}({', '.join(json.dumps(a) for a in args)})"
        script = f"const p = require({json.dumps(str(PAGING_JS))}); console.log(JSON.stringify(p.{call}));"
        done = subprocess.run([node, "-e", script], capture_output=True, encoding="utf-8", timeout=30)
        # encoding: Node prints UTF-8 ("…", "·"); Windows would read it as cp1252 without this.
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)
    return run


def test_the_page_loads_paging_js_before_app_js():
    page = (STATIC.parent / "templates" / "index.html").read_text(encoding="utf-8")
    assert "filename='paging.js'" in page
    assert page.index("filename='paging.js'") < page.index("filename='app.js'")


# ---------- page buttons ----------

@pytest.mark.parametrize("pages, current, buttons", [
    (1, 1, [1]),
    (7, 4, [1, 2, 3, 4, 5, 6, 7]),                        # up to 7 pages: all of them
    (12, 1, [1, 2, 3, 4, 5, "…", 12]),
    (12, 6, [1, "…", 5, 6, 7, "…", 12]),
    (12, 12, [1, "…", 8, 9, 10, 11, 12]),
    (8, 5, [1, "…", 4, 5, 6, 7, 8]),                       # no "…" standing for just one page
])
def test_page_buttons(js, pages, current, buttons):
    assert js("pageList", pages, current) == buttons


# ---------- how many rows fit ----------

@pytest.mark.parametrize("room, row_h, rows", [
    (460, 46, 10),
    (459, 46, 9),        # a row that does not fully fit is left out
    (50, 46, 3),         # very short window: still 3 rows (the page scrolls a little)
    (-20, 46, 3),
    (460, None, 3),      # the row height could not be read from app.css: 3 rows, not a broken page
])
def test_rows_that_fit(js, room, row_h, rows):
    assert js("rowsThatFit", room, row_h) == rows


@pytest.mark.parametrize("first, per_page, page", [
    (0, 5, 1),
    (8, 4, 3),     # rows 9-12 shown, then the window grows to 5 rows: page 2 = rows 6-10 holds row 9
    (8, 5, 2),
    (8, 9, 1),
])
def test_resize_keeps_the_top_row_on_screen(js, first, per_page, page):
    assert js("pageHolding", first, per_page) == page


# ---------- footer ----------

def test_footer_counts_projects(js):
    assert js("footerText", 0, 4, 20, 20, False) == "Showing 1–4 of 20"       # the mock-up's words (redesign M8)
    assert js("footerText", 4, 1, 5, 5, False) == "Showing 5 of 5"
    assert js("footerText", 0, 1, 1, 1, False) == "Showing 1 of 1"


def test_footer_says_filtered_only_when_filters_are_set(js):
    assert js("footerText", 0, 4, 6, 20, True) == "Showing 1–4 of 6 · filtered from 20"


# ---------- search box + dropdowns ----------

PROJECTS = [
    {"id": "A", "title": "Radio upgrade", "jira": "DEMO-1", "status": "active", "priority": "critical",
     "working_on": "M2 of 5 · test plan", "next": None, "blocked_by": ""},
    {"id": "B", "title": "Report tool", "jira": "", "status": "pending", "priority": "normal",
     "working_on": "", "next": "write README", "blocked_by": "waiting on Lab team"},
    {"id": "C", "title": "Alarm cleanup", "jira": "DEMO-3", "status": "active", "priority": "high",
     "working_on": "", "next": "", "blocked_by": ""},
]
NONE = {"q": "", "status": "", "prio": ""}
ids = lambda found: [p["id"] for p in found]


def test_no_filters_keeps_everything(js):
    assert ids(js("filterProjects", PROJECTS, NONE)) == ["A", "B", "C"]


@pytest.mark.parametrize("q, found", [
    ("radio", ["A"]),          # title, any case
    ("demo-3", ["C"]),         # Jira key
    ("TEST PLAN", ["A"]),      # working on
    ("readme", ["B"]),         # next step
    ("lab team", ["B"]),       # blocked by
    ("  alarm ", ["C"]),       # spaces around the words are ignored
    ("nothing like it", []),
])
def test_search_box(js, q, found):
    assert ids(js("filterProjects", PROJECTS, {**NONE, "q": q})) == found


def test_dropdowns_and_search_must_all_match(js):
    assert ids(js("filterProjects", PROJECTS, {**NONE, "status": "active"})) == ["A", "C"]
    assert ids(js("filterProjects", PROJECTS, {**NONE, "status": "active", "prio": "high"})) == ["C"]
    assert ids(js("filterProjects", PROJECTS, {"q": "radio", "status": "active", "prio": "high"})) == []


def test_filters_on(js):
    assert js("filtersOn", NONE) is False
    assert js("filtersOn", {**NONE, "q": "   "}) is False      # only spaces typed = no search
    assert js("filtersOn", {**NONE, "prio": "high"}) is True


# ---------- which message an empty list shows ----------

@pytest.mark.parametrize("passed, in_tile, filters_on, message", [
    (5, 2, True, None),           # rows to show: no message
    (0, 0, True, "nomatch"),      # the filters hide everything: "No projects match" + Clear filters
    (3, 0, True, "empty"),        # the filters leave projects, the chosen tile has none of them: "Nothing here."
    (0, 0, False, "empty"),       # no open projects at all
    (4, 0, False, "empty"),
])
def test_empty_list_message(js, passed, in_tile, filters_on, message):
    assert js("emptyMessage", passed, in_tile, filters_on) == message


# ---------- a long History line on the card: cut, with a "Read more" button ----------

@pytest.mark.parametrize("text, limit, short", [
    ("M2 ticked", 200, None),                         # it fits: nothing to cut, no button
    ("abcde", 5, None),                               # exactly the limit still fits
    ("aaa bbb ccc ddd", 9, "aaa bbb…"),               # cut at a word, never in the middle of one
    ("aaa bbb   ccc ddd", 10, "aaa bbb…"),            # no spaces left before the "…"
    ("abcdefghij", 5, "abcde…"),                      # one long word: cut where the limit is
    ("a bcdefghijklmnop", 10, "a bcdefghi…"),         # a space only at the very start: not cut down to "a…"
])
def test_short_text_cuts_a_long_line_at_a_word(js, text, limit, short):
    assert js("shortText", text, limit) == short


def test_the_card_cuts_history_lines_and_offers_read_more():
    card = (STATIC / "card.js").read_text(encoding="utf-8")
    assert "shortText(" in card and "Read more" in card and "Show less" in card
    assert 'aria-expanded="false"' in card            # a screen reader hears whether the line is open


# ---------- the card's long text boxes grow with their text (no click needed to read them) ----------

def test_the_two_long_card_fields_are_boxes_that_grow():
    card = (STATIC / "card.js").read_text(encoding="utf-8")
    assert 'const GROWS = ["working_on", "next"];' in card
    assert '<textarea class="grow"' in card           # a textarea wraps its text; an <input> shows one line only
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert "textarea.grow{" in css


def test_the_growing_boxes_are_fitted_once_the_card_can_be_seen():
    """A hidden box has no height to measure, so the fit must come after the card is shown."""
    card = (STATIC / "card.js").read_text(encoding="utf-8")
    shown = card.index('$("ov").hidden = false;')
    assert "fitFields();" in card[shown:shown + 80]


# ---------- pasted line breaks in a growing box: one line of text, and the cursor stays where you were ----------

@pytest.mark.parametrize("text, cursor, answer", [
    ("ab", 1, ["ab", 1]),                             # no line break: nothing changes
    ("abXY\nZcd", 6, ["abXY Zcd", 6]),                # pasted "XY\nZ" into "abcd": the cursor stays right after the Z
    ("abXY \n  Zcd", 9, ["abXY Zcd", 6]),             # the spaces around a line break go with it
    ("a\r\nb", 3, ["a b", 2]),                        # a Windows line break
    ("one\ntwo\nthree", 13, ["one two three", 13]),   # at the end: still at the end
])
def test_one_line_at_removes_line_breaks_and_keeps_the_cursor_in_place(js, text, cursor, answer):
    assert js("oneLineAt", text, cursor) == answer


def test_the_growing_boxes_keep_the_cursor_and_undo_when_line_breaks_are_pasted():
    card = (STATIC / "card.js").read_text(encoding="utf-8")
    assert "oneLineAt(" in card and "setSelectionRange(" in card     # the cursor is put back, not left at the end
    assert 'execCommand("insertText"' in card                         # a paste goes in like typing: Ctrl+Z undoes it


# ---------- the milestone bar, the next step, the day (redesign M8) ----------

@pytest.mark.parametrize("done, total, share", [
    (9, 11, 82),            # a plan with split milestones (M3a, M3b, M6b are lines of their own): 9 of 11 ticked
    (0, 3, 0),
    (5, 5, 100),
    (199, 200, 99),         # never a full bar while one milestone is open
    (0, 0, None),           # no checklist: no bar
])
def test_the_bar_shows_the_share_of_ticked_milestones(js, done, total, share):
    assert js("milestoneShare", {"milestones_done": done, "milestones_total": total}) == share


def test_a_row_without_the_counts_gets_no_bar(js):
    assert js("milestoneShare", {"working_on": "M8 of 11 · the new page"}) is None


@pytest.mark.parametrize("row, words", [
    ({"next": "M4 · email the report", "milestones_done": 2, "milestones_total": 5}, "M4 of 5 · email the report"),
    ({"next": "M3b · schedule it", "milestones_done": 2, "milestones_total": 5}, "M3b of 5 · schedule it"),
    ({"next": "M2", "milestones_done": 0, "milestones_total": 2}, "M2 of 2"),
    # on the last open milestone, and when all are ticked, the next step is the handoff's own text: left as written
    ({"next": "M10 · the next ticket", "milestones_done": 8, "milestones_total": 9}, "M10 · the next ticket"),
    ({"next": "M3 — email the report", "milestones_done": 2, "milestones_total": 2}, "M3 — email the report"),
    ({"next": "Ask the NOC lead", "milestones_done": 0, "milestones_total": 0}, "Ask the NOC lead"),      # no checklist
    ({"next": "Mail Dana · today", "milestones_done": 1, "milestones_total": 5}, "Mail Dana · today"),    # no milestone
    ({}, ""),
])
def test_the_next_step_gets_of_n_only_as_a_milestone_of_the_checklist(js, row, words):
    assert js("nextStepWords", row) == words


@pytest.mark.parametrize("text, words", [
    ("All 5 milestones done", "5 of 5 done"),
    ("M3 of 5 · the hourly job", "M3 of 5 · the hourly job"),
    (None, ""),
])
def test_all_done_is_written_as_n_of_n_done(js, text, words):
    assert js("workingOnWords", text) == words


def test_search_finds_the_words_the_row_shows(js):
    rows = [{"title": "Port audit", "working_on": "All 6 milestones done", "next": "",
             "milestones_done": 6, "milestones_total": 6},
            {"title": "Late orders", "working_on": "M3 of 5 · the hourly job", "next": "M4 · email the report",
             "milestones_done": 2, "milestones_total": 5}]

    def found(q):
        return [p["title"] for p in js("filterProjects", rows, {"q": q, "status": "", "prio": ""})]
    assert found("6 of 6") == ["Port audit"]              # the row says "6 of 6 done"
    assert found("milestones done") == ["Port audit"]     # the words in the note still work
    assert found("M4 of 5") == ["Late orders"]            # the row says "M4 of 5"
    assert found("M4 · email") == ["Late orders"]


@pytest.mark.parametrize("day, shown", [
    ("2026-12-14", "12/14/2026"), ("", ""), ("someday", "someday"), (None, ""),
])
def test_a_day_is_written_month_first(js, day, shown):
    assert js("usDate", day) == shown


def test_the_row_and_the_card_draw_with_these():
    app_js, card_js = [(STATIC / name).read_text(encoding="utf-8") for name in ("app.js", "card.js")]
    assert "stepCell(workingOnWords(p.working_on), milestoneShare(p))" in app_js
    assert "stepCell(nextStepWords(p))" in app_js and "nextStepWords(p)" in card_js
