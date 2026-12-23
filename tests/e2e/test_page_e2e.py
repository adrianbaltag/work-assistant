"""The page in a real browser (Playwright): it opens, the main data shows, the main buttons work.

Skipped when Playwright is not installed (normal on the work laptop); it runs on the Mac.
Everything is made up: see conftest.py in this folder. The pages are the second brain's:
projects/NAME/overview.md, handoff.md, requirements.md (see brain_projects.py).
"""
import pytest

pytest.importorskip("pytest_playwright", reason="Playwright is not installed (normal on the work laptop)")

import os                                    # noqa: E402  (after the skip above, on purpose)
from datetime import date                    # noqa: E402

from playwright.sync_api import expect      # noqa: E402

import brain_projects                        # noqa: E402
from conftest import LONG_AGO, LONG_ENTRY, LONG_NEXT, git, project   # noqa: E402

TODAY = f"{date.today():%Y-%m-%d}"
WIDE = {"width": 1440, "height": 900}        # wide enough for the dashboard's "Blocked by" column
SECRET = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"      # a GitHub token shape, made up


def row(page, project_id):
    return page.locator(f'button.prow[data-open="{project_id}"]')


def open_card(page, project_id):
    row(page, project_id).click()
    expect(page.locator("#ov")).to_be_visible()
    expect(page.locator("#f-title")).to_be_visible()


def complete_button(page, project_id):
    return page.locator(f'button.pend[data-complete="{project_id}"]')


def close_card(page):
    page.locator("#m-close").click()
    expect(page.locator("#ov")).to_be_hidden()


def page_of(folders, project_id, name):
    """The path of one page of a project in the brain."""
    return folders[0] / "projects" / project_id / name


def read(path):
    return path.read_text(encoding="utf-8")


def overview_of(folders, project_id):
    return brain_projects.read_overview(folders[0] / "projects" / project_id)


# ---------- the dashboard ----------

def test_the_dashboard_opens_and_shows_every_project(dash):
    expect(dash).to_have_title("Work Assistant")
    expect(row(dash, "DEMO-1")).to_contain_text("Demo one")
    # A step like "M8 of 9 · Email alerts" is drawn in two parts (number, name); the whole text is the hover title.
    expect(row(dash, "DEMO-1")).to_contain_text("M8 of 9")
    expect(row(dash, "DEMO-1")).to_contain_text("Email alerts")
    expect(row(dash, "DEMO-1").locator('[title="M8 of 9 · Email alerts"]')).to_be_visible()
    expect(row(dash, "DEMO-42")).to_contain_text("M2 — parse the alarm file")
    expect(dash.locator("#summary")).to_contain_text("3 open")


def test_an_overview_in_the_wrong_encoding_is_its_own_row_and_the_others_still_show(dash):
    expect(row(dash, "BAD-1")).to_contain_text("UTF-8")          # the row says how to fix that page
    expect(row(dash, "DEMO-1")).to_be_visible()
    expect(row(dash, "DEMO-42")).to_be_visible()


def test_search_and_the_filters_narrow_the_list_and_clear_filters_brings_it_back(dash, folders):
    brain_projects.set_overview(folders[0] / "projects" / "DEMO-1", {"priority": "critical"})
    dash.reload()
    expect(dash.locator("#list .prow-wrap").first.locator("button.prow")).to_have_attribute("data-open", "DEMO-1")   # critical first
    expect(dash.locator('[data-tab="critical"] .n')).to_have_text("1")

    dash.locator("#dash-q").fill("alarm")                        # a word of DEMO-42's Working on
    expect(row(dash, "DEMO-42")).to_be_visible()
    expect(row(dash, "DEMO-1")).to_have_count(0)
    expect(row(dash, "BAD-1")).to_have_count(0)
    dash.locator("#dash-clear").click()
    expect(dash.locator("#dash-q")).to_have_value("")
    expect(dash.locator("#dash-q")).to_be_focused()
    expect(row(dash, "DEMO-1")).to_be_visible()
    expect(row(dash, "DEMO-42")).to_be_visible()

    dash.locator("#dash-prio").select_option("critical")
    expect(row(dash, "DEMO-1")).to_be_visible()
    expect(row(dash, "DEMO-42")).to_have_count(0)
    dash.locator("#dash-status").select_option("pending")        # nobody is blocked: nothing matches both
    expect(dash.locator(".nomatch")).to_be_visible()
    dash.locator(".nomatch [data-clear]").click()
    expect(row(dash, "DEMO-42")).to_be_visible()


def test_a_tab_opens_at_once_while_the_projects_are_still_being_read(dash, folders):
    """Reading the projects runs git in every repo: seconds on a slow laptop. A tab must not wait for it."""
    expect(row(dash, "DEMO-1")).to_be_visible()
    held = []
    dash.route("**/api/projects", lambda route: held.append(route))      # the next read gets no answer yet
    dash.locator('[data-tab="completed"]').click()
    expect(dash.locator('[data-tab="completed"]')).to_have_attribute("aria-selected", "true", timeout=1000)
    expect(row(dash, "DEMO-1")).to_have_count(0, timeout=1000)
    dash.locator('[data-tab="all"]').click()
    expect(row(dash, "DEMO-1")).to_be_visible(timeout=1000)
    # The read still runs behind it: its answer lands on the tab you are on.
    brain_projects.set_overview(folders[0] / "projects" / "DEMO-1", {"title": "New name"})
    assert len(held) == 2
    for route in held:
        route.continue_()
    expect(row(dash, "DEMO-1")).to_contain_text("New name")


def test_a_row_follows_a_hand_change_of_its_handoff_after_a_reload(dash, folders):
    """No Claude session, no copy step: the handoff is changed by hand and the next read of the page shows it."""
    handoff = page_of(folders, "DEMO-42", "handoff.md")
    handoff.write_text(read(handoff).replace("M2 — parse the alarm file", "M3 — email the report")
                       .replace("- 2025-11-17 — M1 ticked", "- 2025-11-18 — M2 ticked"), encoding="utf-8")
    dash.reload()
    expect(row(dash, "DEMO-42")).to_contain_text("M3 — email the report")
    open_card(dash, "DEMO-42")
    expect(dash.locator("#v-log li").first).to_contain_text("M2 ticked")


def test_a_handoff_with_tick_boxes_shows_only_its_open_boxes_and_its_last_update(dash, folders):
    dash.set_viewport_size(WIDE)
    project(folders[0], "DEMO-7", "Weekly report", now="M2 — the weekly report",
            next_up="- [x] Parse the report file\n- [ ] Email the report\n- [ ] Schedule it at 6:00",
            last=["- 2025-11-17 — M1 ticked, 6 tests green."])
    dash.reload()
    expect(row(dash, "DEMO-7")).to_contain_text("M2 — the weekly report")
    expect(row(dash, "DEMO-7")).to_contain_text("Email the report; Schedule it at 6:00")       # open boxes only
    expect(row(dash, "DEMO-7")).not_to_contain_text("Parse the report file")      # a ticked box never shows
    open_card(dash, "DEMO-7")
    expect(dash.locator("#v-log li").first).to_contain_text("M1 ticked, 6 tests green.")


def test_a_row_shows_its_last_commit_and_the_notes_behind_flag(dash, folders):
    brain, work = folders
    repo, handoff = work / "DEMO-42", page_of(folders, "DEMO-42", "handoff.md")
    first = git(repo, "rev-parse", "--short", "HEAD")
    expect(row(dash, "DEMO-42")).to_contain_text(f"{first} · main · 0 unsaved")       # last commit · branch · not committed
    expect(row(dash, "DEMO-42")).not_to_contain_text("notes are behind")             # the handoff is newer than the commit
    expect(row(dash, "DEMO-1")).not_to_contain_text("unsaved")                       # no repo, no git line

    os.utime(handoff, (LONG_AGO, LONG_AGO))                      # the handoff is older than the newest commit now
    (repo / "two.py").write_text("print('two')\n", encoding="utf-8")
    dash.reload()
    expect(row(dash, "DEMO-42")).to_contain_text(f"{first} · main · 1 unsaved")      # one file not committed yet
    expect(row(dash, "DEMO-42")).to_contain_text("notes are behind")
    expect(row(dash, "DEMO-1")).not_to_contain_text("notes are behind")

    git(repo, "add", "two.py")                                   # a newer commit: its hash shows
    git(repo, "commit", "-q", "-m", "second")
    second = git(repo, "rev-parse", "--short", "HEAD")
    dash.reload()
    expect(row(dash, "DEMO-42")).to_contain_text(f"{second} · main · 0 unsaved")
    open_card(dash, "DEMO-42")                                   # the card's head says the same
    expect(dash.locator("#m-head")).to_contain_text(f"{second} · main · 0 unsaved")
    expect(dash.locator("#m-head")).to_contain_text("notes are behind")


# ---------- the card ----------

def test_the_box_sends_a_note_and_the_history_shows_it(dash, folders):
    """The Note button of the box at the top of the card."""
    open_card(dash, "DEMO-1")
    dash.locator("#msg-text").fill("Senior said: Northeast markets only")
    dash.locator("#msg-note").click()
    first = dash.locator("#v-log li").first
    expect(first).to_contain_text("Senior said: Northeast markets only")
    expect(first).to_contain_text(TODAY)
    expect(dash.locator("#msg-text")).to_have_value("")          # sent: the box is empty again
    expect(dash.locator("#msg-sent")).to_have_count(0)           # nothing goes to Claude any more: no "waiting" list
    handoff = read(page_of(folders, "DEMO-1", "handoff.md"))
    assert f"- {TODAY} — Dashboard note: Senior said: Northeast markets only" in handoff
    assert "## Last update\n- " + TODAY in handoff               # the newest line is the first under its heading
    folder = page_of(folders, "DEMO-1", "")
    assert [p.name for p in folder.iterdir() if p.name.endswith(".tmp")] == []    # the save left nothing behind


def test_a_note_with_no_words_is_not_sent_and_says_so(dash, folders):
    open_card(dash, "DEMO-1")
    handoff = page_of(folders, "DEMO-1", "handoff.md")
    before = handoff.read_bytes()
    dash.locator("#msg-note").click()
    expect(dash.locator("#msg-alert")).to_contain_text("Type a few words first")
    assert handoff.read_bytes() == before


def test_a_note_with_a_secret_is_not_saved_and_keeps_your_words(dash, folders):
    open_card(dash, "DEMO-1")
    handoff = page_of(folders, "DEMO-1", "handoff.md")
    before = handoff.read_bytes()
    dash.locator("#msg-text").fill(f"the token is {SECRET}")
    dash.locator("#msg-note").click()
    expect(dash.locator("#msg-alert")).to_contain_text("Not saved")
    expect(dash.locator("#msg-text")).to_have_value(f"the token is {SECRET}")      # your words are still there
    assert handoff.read_bytes() == before


def test_a_note_on_a_project_with_no_handoff_yet_makes_the_handoff(dash, folders):
    project(folders[0], "DEMO-8", "Fresh one")
    dash.reload()
    handoff = page_of(folders, "DEMO-8", "handoff.md")
    assert not handoff.exists()
    open_card(dash, "DEMO-8")
    dash.locator("#msg-text").fill("First words")
    dash.locator("#msg-note").click()
    expect(dash.locator("#v-log li").first).to_contain_text("First words")
    assert f"- {TODAY} — Dashboard note: First words" in read(handoff)


def test_a_sent_note_leaves_what_you_typed_in_the_fields(dash):
    open_card(dash, "DEMO-1")
    dash.locator("#f-jira").fill("TEST-7")                       # typed, not saved yet
    dash.locator("#msg-text").fill("Dana called")
    dash.locator("#msg-note").click()
    expect(dash.locator("#v-log li").first).to_contain_text("Dana called")
    expect(dash.locator("#f-jira")).to_have_value("TEST-7")


def test_a_changed_field_is_saved_with_save_changes(dash, folders):
    open_card(dash, "DEMO-1")
    dash.locator("#f-jira").fill("TEST-7")
    dash.locator("#f-tags").fill("lab, report")
    dash.locator("#f-priority").select_option("high")
    with dash.expect_request("**/fields") as sent:
        dash.locator("#v-save").click()
    assert sent.value.post_data_json["fields"] == {"jira": "TEST-7", "tags": "lab, report", "priority": "high"}   # only the boxes that changed
    expect(dash.locator("#toast")).to_be_visible()
    overview = overview_of(folders, "DEMO-1")
    assert (overview["jira"], overview["tags"], overview["priority"]) == ("TEST-7", "lab, report", "high")
    assert overview["goal"] == "A made-up goal."                 # the goal was not touched
    handoff = brain_projects.read_handoff(read(page_of(folders, "DEMO-1", "handoff.md")))
    assert handoff["next"] == LONG_NEXT                          # the long value went through the growing box unchanged
    close_card(dash)                                         # the dashboard behind re-reads the pages
    expect(row(dash, "DEMO-1")).to_contain_text("TEST-7")


def test_working_on_and_next_of_a_project_with_no_repo_are_saved_into_its_handoff(dash, folders):
    open_card(dash, "DEMO-1")
    dash.locator("#f-working_on").fill("M9 · Ship it")
    dash.locator("#f-next").fill("Tell Dana")
    with dash.expect_request("**/fields") as sent:
        dash.locator("#v-save").click()
    assert sent.value.post_data_json["fields"] == {"working_on": "M9 · Ship it", "next": "Tell Dana"}
    expect(dash.locator("#toast")).to_have_text("Saved")
    text = read(page_of(folders, "DEMO-1", "handoff.md"))
    handoff = brain_projects.read_handoff(text)
    assert (handoff["now"], handoff["next"]) == ("M9 · Ship it", "Tell Dana")
    assert LONG_ENTRY in text and "M1 ticked" in text           # the Last update lines stayed
    expect(dash.locator("#f-working_on")).to_have_value("M9 · Ship it")


def test_save_with_nothing_changed_sends_nothing_and_says_so(dash, folders):
    open_card(dash, "DEMO-1")
    pages = [page_of(folders, "DEMO-1", name) for name in ("overview.md", "handoff.md")]
    before = [p.read_bytes() for p in pages]
    dash.locator("#v-save").click()
    expect(dash.locator("#toast")).to_contain_text("Nothing to save")
    assert [p.read_bytes() for p in pages] == before


def test_the_save_button_is_in_view_without_scrolling(dash):
    dash.set_viewport_size({"width": 1366, "height": 620})       # a short laptop window: the card is taller than it
    open_card(dash, "DEMO-1")
    view = dash.locator("#m-view")
    sizes = view.evaluate("v => ({scroll: v.scrollHeight, client: v.clientHeight})")
    assert sizes["scroll"] > sizes["client"] + 50                # there IS more card than fits: the column scrolls
    expect(dash.locator("#v-save")).to_be_in_viewport(ratio=1)   # at the top of the card
    view.evaluate("v => { v.scrollTop = v.scrollHeight / 2; }")
    expect(dash.locator("#v-save")).to_be_in_viewport(ratio=1)   # half way down
    view.evaluate("v => { v.scrollTop = v.scrollHeight; }")
    expect(dash.locator("#v-save")).to_be_in_viewport(ratio=1)   # at the end
    box, column = dash.locator("#v-save").bounding_box(), view.bounding_box()
    assert box["y"] + box["height"] <= column["y"] + column["height"] + 1      # and inside the column, not under it


def test_a_long_history_line_is_cut_and_read_more_shows_all_of_it(dash):
    open_card(dash, "DEMO-1")
    line = dash.locator("#v-log li").first                   # the newest line is the long one
    more = line.locator("[data-more]")
    text = more.locator("xpath=preceding-sibling::span[1]")
    expect(more).to_have_text("Read more")
    expect(more).to_have_attribute("aria-expanded", "false")
    cut = text.inner_text()
    assert cut.endswith("…") and len(cut) <= 201 and LONG_ENTRY.startswith(cut[:-1])
    more.click()
    expect(text).to_have_text(LONG_ENTRY)
    expect(more).to_have_text("Show less")
    expect(more).to_have_attribute("aria-expanded", "true")
    more.click()
    expect(text).to_have_text(cut)
    expect(dash.locator("#v-log li").nth(1).locator("[data-more]")).to_have_count(0)     # a short line has no button


def test_a_long_next_step_shows_whole_in_a_box_that_grows(dash):
    open_card(dash, "DEMO-1")
    box, short = dash.locator("#f-next"), dash.locator("#f-working_on")
    sizes = box.evaluate("b => ({scroll: b.scrollHeight, client: b.clientHeight})")
    assert sizes["scroll"] <= sizes["client"] + 1            # nothing is hidden: all the text is on screen
    assert box.bounding_box()["height"] > short.bounding_box()["height"] * 1.5      # it wraps: taller than a one-line box
    assert abs(short.bounding_box()["height"] - dash.locator("#f-jira").bounding_box()["height"]) <= 0.5    # one line looks exactly like a plain box


def test_a_growing_box_stays_one_line_of_text(dash):
    open_card(dash, "DEMO-1")
    box = dash.locator("#f-working_on")
    box.fill("waiting for Dana")
    box.press("Enter")                                       # Enter adds no line break
    assert box.input_value() == "waiting for Dana"
    # Paste two lines into the middle, right after "waiting ": the text goes in as one line, the cursor right after it.
    box.evaluate("""b => {
        b.focus(); b.setSelectionRange(8, 8);
        const data = new DataTransfer(); data.setData("text", "one\\ntwo ");
        b.dispatchEvent(new ClipboardEvent("paste", {clipboardData: data, bubbles: true, cancelable: true}));
    }""")
    assert box.input_value() == "waiting one two for Dana"
    assert box.evaluate("b => b.selectionStart") == len("waiting one two ")


# ---------- the pages and the files of a card ----------

def test_a_page_of_the_project_opens_read_only(dash, folders):
    open_card(dash, "DEMO-1")
    dash.locator('[data-sel="page:handoff.md"]').click()
    pane = dash.locator("#m-view textarea.editor")
    expect(pane).to_have_attribute("readonly", "")
    expect(pane).to_contain_text("## Now working on")
    expect(dash.locator("#m-view .meta")).to_contain_text("read only")
    expect(dash.locator("#v-save")).to_have_count(0)             # the dashboard never edits a page of the brain


def test_a_file_is_made_edited_renamed_deleted_and_a_file_is_uploaded(dash, folders):
    folder = folders[0] / "projects" / "DEMO-1"
    open_card(dash, "DEMO-1")
    dash.locator("#t-new").click()                               # new file
    dash.locator("#nf-dir").select_option("meetings")
    dash.locator("#nf-name").fill("call-notes.md")
    dash.locator("#nf-ok").click()
    expect(dash.locator("#toast")).to_contain_text("Created meetings")
    assert (folder / "meetings" / "call-notes.md").is_file()
    dash.locator("#v-text").fill("Dana wants the csv by Friday")      # edit + save
    dash.locator("#v-savefile").click()
    expect(dash.locator("#toast")).to_have_text("Saved call-notes.md")
    assert "csv by Friday" in read(folder / "meetings" / "call-notes.md")

    dash.locator("#v-renamebtn").click()                         # rename
    dash.locator("#v-rename").fill("call-dana.md")
    dash.locator("#v-rename-ok").click()
    expect(dash.locator("#toast")).to_have_text("Renamed to call-dana.md")
    assert (folder / "meetings" / "call-dana.md").is_file() and not (folder / "meetings" / "call-notes.md").exists()
    expect(dash.locator('[data-sel="file:meetings/call-dana.md"]')).to_be_visible()

    dash.locator("#t-upload").set_input_files({"name": "shot.txt", "mimeType": "text/plain", "buffer": b"made up"})
    expect(dash.locator("#toast")).to_contain_text("Added to raw")     # upload: always into raw/
    assert (folder / "raw" / "shot.txt").read_bytes() == b"made up"
    expect(dash.locator('[data-sel="file:raw/shot.txt"]')).to_be_visible()

    dash.locator("#v-del").click()                               # delete asks first, then moves it to archive/
    expect(dash.locator("#v-confirm")).to_contain_text("Delete call-dana.md?")
    dash.locator("#v-del-yes").click()
    expect(dash.locator("#toast")).to_contain_text("call-dana.md moved to archive")
    assert not (folder / "meetings" / "call-dana.md").exists()
    assert (folder / "archive" / "meetings" / "call-dana.md").is_file()
    expect(dash.locator('[data-sel="file:meetings/call-dana.md"]')).to_have_count(0)
    expect(dash.locator("#f-title")).to_be_visible()             # back on the overview


# ---------- Note / Blocker / Unblock ----------

def test_a_blocker_blocks_the_card_and_the_row_by_you_and_unblock_clears_it(dash, folders):
    dash.set_viewport_size(WIDE)
    expect(row(dash, "DEMO-1").locator(".pill").first).to_have_text("idea")      # no repo, no requirements.md
    open_card(dash, "DEMO-1")
    expect(dash.locator("#msg-unblock")).to_be_hidden()          # Unblock shows only while your blocker is on
    dash.locator("#msg-text").fill("waiting for Dana")
    dash.locator("#msg-blocker").click()

    expect(dash.locator("#m-status")).to_have_text("pending")    # the card: blocked, by you
    expect(dash.locator("#msg-blocked")).to_contain_text("you")
    expect(dash.locator("#msg-blocked")).to_contain_text("waiting for Dana")
    expect(dash.locator("#msg-unblock")).to_be_visible()
    expect(dash.locator("#v-log li").first).to_contain_text("Dashboard blocker: waiting for Dana")
    assert overview_of(folders, "DEMO-1")["my_blocker"] == "waiting for Dana"
    assert f"- {TODAY} — Dashboard blocker: waiting for Dana" in read(page_of(folders, "DEMO-1", "handoff.md"))

    close_card(dash)
    line = row(dash, "DEMO-1")                                   # the dashboard row: pending, "you" + the reason
    expect(line.locator(".pill").first).to_have_text("pending")
    expect(line.locator(".by")).to_have_text("you")
    expect(line).to_contain_text("waiting for Dana")

    open_card(dash, "DEMO-1")
    dash.locator("#msg-unblock").click()                         # no words needed
    expect(dash.locator("#m-status")).to_have_text("idea")
    expect(dash.locator("#msg-unblock")).to_be_hidden()
    expect(dash.locator("#msg-text")).to_be_focused()            # the button is gone: the keyboard focus is not lost
    expect(dash.locator("#msg-blocked")).to_have_count(0)
    expect(dash.locator("#v-log li").first).to_contain_text("Dashboard unblock")
    close_card(dash)
    expect(row(dash, "DEMO-1").locator(".pill").first).to_have_text("idea")
    expect(row(dash, "DEMO-1").locator(".by")).to_have_count(0)
    assert overview_of(folders, "DEMO-1")["my_blocker"] == ""
    assert f"- {TODAY} — Dashboard unblock" in read(page_of(folders, "DEMO-1", "handoff.md"))


def test_your_blocker_and_the_handoffs_blocker_both_show_with_their_labels(dash, folders):
    dash.set_viewport_size(WIDE)
    handoff = page_of(folders, "DEMO-42", "handoff.md")
    handoff.write_text(read(handoff).replace(
        "M2 — parse the alarm file", "PENDING (Dana, 2025-11-17): waiting for the lab key. M2 — parse the alarm file"),
        encoding="utf-8")
    dash.reload()
    expect(row(dash, "DEMO-42").locator(".by")).to_have_text(["log"])
    open_card(dash, "DEMO-42")
    dash.locator("#msg-text").fill("waiting for Dana")
    dash.locator("#msg-blocker").click()
    expect(dash.locator("#msg-blocked .by")).to_have_text(["you", "log"])
    expect(dash.locator("#s-status")).to_have_text("pending")    # what the handoff says, as plain text
    close_card(dash)
    line = row(dash, "DEMO-42")
    expect(line.locator(".by")).to_have_text(["you", "log"])
    expect(line).to_contain_text("waiting for Dana")
    expect(line).to_contain_text("waiting for the lab key.")
    open_card(dash, "DEMO-42")
    dash.locator("#msg-unblock").click()                         # yours is gone, the handoff's is not: still pending
    expect(dash.locator("#msg-blocked .by")).to_have_text(["log"])
    expect(dash.locator("#m-status")).to_have_text("pending")


def test_a_card_with_a_repo_shows_the_handoff_values_as_text(dash, folders):
    open_card(dash, "DEMO-42")
    for key in ["working_on", "next", "status", "blocked_by"]:
        expect(dash.locator(f"#f-{key}")).to_have_count(0)       # not boxes
    expect(dash.locator("#v-synced")).to_contain_text("From the handoff and the milestones")
    expect(dash.locator("#s-status")).to_have_text("active")
    expect(dash.locator("#s-working_on")).to_have_text("M2 — parse the alarm file")
    expect(dash.locator("#s-next")).to_have_text("M3 — email the report")
    expect(dash.locator("#f-title")).to_be_visible()             # the name is still yours to change


def test_a_note_shows_in_the_history_at_once(dash, folders):
    """On a card with a repo too: nothing is handed to Claude, the note is a line in the handoff's Last update."""
    open_card(dash, "DEMO-42")
    dash.locator("#msg-text").fill("Dana wants the csv by Friday")
    dash.locator("#msg-note").click()
    first = dash.locator("#v-log li").first
    expect(first).to_contain_text("Dana wants the csv by Friday")
    expect(first).to_contain_text(TODAY)
    expect(dash.locator("#msg-sent")).to_have_count(0)           # no "waiting for Claude" list any more
    expect(dash.locator("#v-log li").nth(1)).to_contain_text("M1 ticked")      # the old line is still there
    handoff = read(page_of(folders, "DEMO-42", "handoff.md"))
    assert f"- {TODAY} — Dashboard note: Dana wants the csv by Friday" in handoff and "M1 ticked" in handoff
    close_card(dash)
    open_card(dash, "DEMO-42")                                   # read again from the page: still there
    expect(dash.locator("#v-log li").first).to_contain_text("Dana wants the csv by Friday")


def test_a_card_opens_at_its_top_not_where_the_last_card_was_left(dash):
    dash.set_viewport_size({"width": 1366, "height": 620})
    open_card(dash, "DEMO-1")
    dash.locator("#m-view").evaluate("v => { v.scrollTop = v.scrollHeight; }")
    close_card(dash)
    open_card(dash, "DEMO-42")
    expect(dash.locator("#msg-text")).to_be_in_viewport()
    assert dash.locator("#m-view").evaluate("v => v.scrollTop") == 0


def test_after_a_note_save_changes_still_works_without_a_false_warning(dash, folders):
    open_card(dash, "DEMO-1")
    dash.locator("#msg-text").fill("Dana called")
    dash.locator("#msg-note").click()
    expect(dash.locator("#v-log li").first).to_contain_text("Dana called")
    dash.locator("#f-jira").fill("TEST-7")
    dash.locator("#v-save").click()
    expect(dash.locator("#toast")).to_have_text("Saved")
    expect(dash.locator("#v-reload")).to_have_count(0)           # no "this project changed" warning: the note was ours
    assert "jira: TEST-7" in read(page_of(folders, "DEMO-1", "overview.md"))
    assert "Dashboard note: Dana called" in read(page_of(folders, "DEMO-1", "handoff.md"))


def test_a_note_does_not_hide_that_someone_else_changed_the_card(dash, folders):
    """The note goes in without a warning, but Save changes must still say that a page changed under you."""
    open_card(dash, "DEMO-1")
    overview = page_of(folders, "DEMO-1", "overview.md")
    overview.write_text(read(overview).replace("## Goal", "## Goal\nwritten by someone else"), encoding="utf-8")
    dash.locator("#msg-text").fill("Dana called")
    dash.locator("#msg-note").click()
    expect(dash.locator("#v-log li").first).to_contain_text("Dana called")     # no warning for the note itself
    expect(dash.locator("#msg-alert")).to_be_empty()
    dash.locator("#f-jira").fill("TEST-7")
    dash.locator("#v-save").click()
    expect(dash.locator("#v-reload")).to_be_visible()            # the usual choice: load theirs, or save mine anyway
    text = read(overview)
    assert "written by someone else" in text and "TEST-7" not in text
    assert "Dashboard note: Dana called" in read(page_of(folders, "DEMO-1", "handoff.md"))

    dash.locator("#v-force").click()                             # save mine anyway: both changes are in the page
    expect(dash.locator("#toast")).to_have_text("Saved")
    text = read(overview)
    assert "written by someone else" in text and "jira: TEST-7" in text


def test_an_unlinked_card_keeps_its_boxes(dash):
    open_card(dash, "DEMO-1")
    for key in ["working_on", "next"]:
        expect(dash.locator(f"#f-{key}")).to_be_visible()
    for key in ["status", "blocked_by"]:
        expect(dash.locator(f"#f-{key}")).to_have_count(0)       # these two are worked out, never typed
    expect(dash.locator("#v-synced")).to_have_count(0)


def test_save_on_a_card_with_a_repo_keeps_the_handoff_and_the_unsent_message(dash, folders):
    handoff = page_of(folders, "DEMO-42", "handoff.md")
    before = handoff.read_bytes()
    open_card(dash, "DEMO-42")
    dash.locator("#msg-text").fill("half typed, not sent")
    dash.locator("#f-title").fill("Alarm parser")
    with dash.expect_request("**/fields") as sent:
        dash.locator("#v-save").click()
    assert sent.value.post_data_json["fields"] == {"title": "Alarm parser"}
    expect(dash.locator("#m-title")).to_have_text("Alarm parser")
    expect(dash.locator("#msg-text")).to_have_value("half typed, not sent")      # Save did not throw it away
    assert overview_of(folders, "DEMO-42")["title"] == "Alarm parser"
    assert handoff.read_bytes() == before                        # Claude's handoff was not touched
    expect(dash.locator("#s-working_on")).to_have_text("M2 — parse the alarm file")


def test_the_hint_under_the_box_says_when_claude_gets_the_message(dash):
    open_card(dash, "DEMO-42")                                   # a repo: Claude works there
    expect(dash.locator("#msg .hint")).to_have_text(
        "Goes into the handoff's Last update: Claude reads it in its next session there.")
    close_card(dash)
    open_card(dash, "DEMO-1")                                    # no repo: nobody to read it
    expect(dash.locator("#msg .hint")).to_have_text("Goes into the handoff's Last update.")


# ---------- ✓ Complete, Completed, Restore ----------

CLOSED = "**Status:** CONFIRMED BY CREATOR (2025-11-01)\n\n## Closed\n\nDone, creator said yes.\n"
OPEN = "**Status:** CONFIRMED BY CREATOR (2025-11-01)\n\n## Milestones\n\n- [ ] M1: build it\n"


def test_complete_asks_first_moves_the_project_to_completed_and_restore_brings_it_back(dash, folders):
    brain = folders[0]
    complete_button(dash, "DEMO-1").click()
    expect(dash.locator("#cp")).to_be_visible()
    expect(dash.locator("#cp-text")).to_contain_text("Demo one")
    expect(dash.locator("#cp-yes")).to_be_focused()
    dash.locator("#cp-cancel").click()                           # Cancel changes nothing
    expect(dash.locator("#cp")).to_be_hidden()
    expect(complete_button(dash, "DEMO-1")).to_be_focused()
    assert (brain / "projects" / "DEMO-1").is_dir()

    complete_button(dash, "DEMO-1").click()
    dash.locator("#cp-yes").click()
    expect(dash.locator("#cp")).to_be_hidden()
    expect(dash.locator("#toast")).to_contain_text("Demo one moved to Completed")
    expect(row(dash, "DEMO-1")).to_have_count(0)
    assert (brain / "completed_projects" / "DEMO-1" / "overview.md").is_file()
    assert not (brain / "projects" / "DEMO-1").exists()
    assert "(completed_projects/DEMO-1/overview.md)" in read(brain / "index.md")

    dash.locator('[data-tab="completed"]').click()
    expect(dash.locator('[data-tab="completed"] .n')).to_have_text("1")
    done = dash.locator(".prow.cdone")
    expect(done).to_have_count(1)
    expect(done).to_contain_text("Demo one")
    expect(done).to_contain_text("Completed")                    # how it ended: its line under Last update
    expect(dash.locator("#dash-status")).to_be_hidden()          # nothing to filter on but the search
    expect(dash.locator("#dash-prio")).to_be_hidden()
    dash.locator("#dash-q").fill("no such words")
    expect(dash.locator(".nomatch")).to_be_visible()
    dash.locator("#dash-q").fill("demo")
    expect(done).to_have_count(1)

    dash.locator('[data-restore="DEMO-1"]').click()
    expect(dash.locator("#toast")).to_contain_text("Demo one is back on the dashboard")
    expect(dash.locator(".prow.cdone")).to_have_count(0)
    assert (brain / "projects" / "DEMO-1" / "overview.md").is_file()
    assert not (brain / "completed_projects" / "DEMO-1").exists()
    dash.locator('[data-tab="all"]').click()
    expect(dash.locator("#dash-status")).to_be_visible()
    expect(row(dash, "DEMO-1")).to_be_visible()


def test_an_open_ticket_says_in_progress_and_a_closed_one_turns_into_complete(dash, folders):
    requirements = page_of(folders, "DEMO-42", "requirements.md")
    requirements.write_text(OPEN, encoding="utf-8")
    dash.reload()
    wait = dash.locator('.prow-wrap:has([data-open="DEMO-42"]) .pend .wait')
    expect(wait).to_have_text("In progress")
    expect(complete_button(dash, "DEMO-42")).to_have_count(0)
    expect(dash.locator("#summary")).not_to_contain_text("ready to complete")

    requirements.write_text(CLOSED, encoding="utf-8")
    dash.reload()
    expect(complete_button(dash, "DEMO-42")).to_have_text("Complete")       # the tick is a drawn icon now (the mock-up), not a character
    expect(dash.locator("#summary")).to_contain_text("1 ready to complete")
    complete_button(dash, "DEMO-42").click()
    expect(dash.locator("#cp-text")).to_contain_text("its ticket is closed")
    dash.locator("#cp-yes").click()
    dash.locator('[data-tab="completed"]').click()
    expect(dash.locator(".prow.cdone")).to_contain_text("Completed: ticket closed")
    assert (folders[0].parent / "Documents" / "PROD_SCRIPTS" / "DEMO-42").is_dir()     # the repo moved too
    assert (folders[0] / "completed_projects" / "DEMO-42" / "requirements.md").is_file()   # and the brain folder
    assert overview_of_completed(folders, "DEMO-42")["repo"].endswith("PROD_SCRIPTS" + os.sep + "DEMO-42")


def overview_of_completed(folders, project_id):
    return brain_projects.read_overview(folders[0] / "completed_projects" / project_id)


def test_the_first_complete_asks_where_once_and_restore_brings_the_repo_back(dash, folders):
    brain, work = folders
    prod = brain.parent / "Documents" / "PROD_SCRIPTS"
    page_of(folders, "DEMO-42", "requirements.md").write_text(CLOSED, encoding="utf-8")
    dash.reload()

    complete_button(dash, "DEMO-42").click()                     # no PROD_SCRIPTS yet: the one-time box
    expect(dash.locator("#cp-text")).to_contain_text("moves from work_repos to the folder below")
    expect(dash.locator("#cp-where")).to_be_visible()
    expect(dash.locator("#cp-folder")).to_have_value(str(prod))
    dash.locator("#cp-folder").fill("PROD_SCRIPTS")              # not a whole path: refused, nothing moves
    dash.locator("#cp-yes").click()
    expect(dash.locator("#cp-alert")).to_contain_text("whole path")
    assert (work / "DEMO-42").is_dir() and (brain / "projects" / "DEMO-42").is_dir()
    dash.locator("#cp-folder").fill(str(prod))
    dash.locator("#cp-yes").click()
    expect(dash.locator("#toast")).to_contain_text("moved to Completed")
    assert (prod / "DEMO-42" / "job.py").is_file() and not (work / "DEMO-42").exists()
    assert (brain / "completed_projects" / "DEMO-42" / "requirements.md").is_file()

    dash.locator('[data-tab="completed"]').click()
    dash.locator('[data-restore="DEMO-42"]').click()             # back: the repo too, and the ticket is still closed
    note = dash.locator("#dash-alert .alert.has-x")
    expect(note).to_contain_text("still closed")
    expect(note).to_contain_text("reopen: what broke")
    assert (work / "DEMO-42" / "job.py").is_file() and not (prod / "DEMO-42").exists()
    assert (brain / "projects" / "DEMO-42" / "overview.md").is_file()
    assert overview_of(folders, "DEMO-42")["repo"] == ""         # the repo: line is empty again = work_repos/NAME
    dash.locator('[data-tab="all"]').click()
    expect(note).to_be_visible()                                 # stays when the tab changes ...
    note.locator("[data-close-note]").click()
    expect(note).to_have_count(0)                                # ... until its X

    complete_button(dash, "DEMO-42").click()                     # second time: no box, the found folder is named
    expect(dash.locator("#cp-where")).to_be_hidden()
    expect(dash.locator("#cp-text")).to_contain_text(str(prod))


def test_complete_of_a_closed_project_with_no_repo_does_not_ask_for_a_folder(dash, folders):
    """No repo = nothing moves to PROD_SCRIPTS: the pop-up must not talk about a folder or ask where it goes."""
    brain, work = folders
    project(brain, "DEMO-9", "Paper only")
    (brain / "projects" / "DEMO-9" / "requirements.md").write_text(CLOSED, encoding="utf-8")
    dash.reload()
    complete_button(dash, "DEMO-9").click()
    expect(dash.locator("#cp")).to_be_visible()
    expect(dash.locator("#cp-text")).to_contain_text("its ticket is closed")
    expect(dash.locator("#cp-text")).not_to_contain_text("work_repos")
    expect(dash.locator("#cp-where")).to_be_hidden()
    dash.locator("#cp-yes").click()
    expect(dash.locator("#toast")).to_contain_text("Paper only moved to Completed")
    assert (brain / "completed_projects" / "DEMO-9" / "overview.md").is_file()
    assert not (brain.parent / "Documents").exists()             # no PROD_SCRIPTS was made for it


def test_an_old_ticket_gets_complete_and_the_question_says_you_decide(dash, folders):
    page_of(folders, "DEMO-42", "requirements.md").write_text("# DEMO-42\n\n- [ ] M1: build it\n", encoding="utf-8")
    dash.reload()
    complete_button(dash, "DEMO-42").click()
    expect(dash.locator("#cp-text")).to_contain_text("started before ticket-flow")
    expect(dash.locator("#cp-text")).to_contain_text("You decide")


def test_the_row_and_its_complete_button_both_work_from_the_keyboard(dash):
    assert dash.locator("button button").count() == 0            # never a button inside a button
    expect(complete_button(dash, "BAD-1")).to_have_count(0)      # a page that can't be read: nothing to complete
    row(dash, "DEMO-1").focus()
    dash.keyboard.press("Tab")                                   # Tab goes from the row to its "✓ Complete"
    expect(complete_button(dash, "DEMO-1")).to_be_focused()
    dash.keyboard.press("Enter")
    expect(dash.locator("#cp-yes")).to_be_focused()
    dash.keyboard.press("Escape")
    expect(dash.locator("#cp")).to_be_hidden()
    expect(complete_button(dash, "DEMO-1")).to_be_focused()
    row(dash, "DEMO-1").focus()
    dash.keyboard.press("Enter")                                 # Enter on the row still opens the card, as before
    expect(dash.locator("#ov")).to_be_visible()
    expect(dash.locator("#m-close")).to_be_focused()


def test_a_slow_folder_answer_never_puts_the_wrong_project_in_the_pop_up(dash, folders):
    page_of(folders, "DEMO-42", "requirements.md").write_text(CLOSED, encoding="utf-8")
    dash.reload()
    held = []
    dash.route("**/api/prod-folder", lambda route: held.append(route))     # hold the answer back

    complete_button(dash, "DEMO-42").click()                     # waits for where its repo goes ...
    dash.wait_for_timeout(200)
    complete_button(dash, "DEMO-1").click()                      # ... meanwhile a plain project's pop-up opens
    expect(dash.locator("#cp-text")).to_contain_text("Demo one")
    assert held
    held[0].fulfill(json={"folder": None, "suggest": "x"})       # the late answer for DEMO-42 arrives
    dash.wait_for_timeout(300)

    expect(dash.locator("#cp-text")).to_contain_text("Demo one")
    expect(dash.locator("#cp-where")).to_be_hidden()


# ---------- + New project ----------

def test_in_a_short_window_new_project_keeps_its_title_and_create_in_view(dash):
    dash.set_viewport_size({"width": 1280, "height": 560})          # a laptop window, browser bars taken off
    dash.locator("#new-project").click()
    expect(dash.locator("#np")).to_be_visible()
    dash.wait_for_timeout(400)                                       # the pop-in animation ends
    title = dash.locator("#np-title-h").bounding_box()
    create = dash.locator("#np-create").bounding_box()
    assert title["y"] >= 0, "the form's title is cut off at the top"
    assert create["y"] + create["height"] <= 560, "Create is below the bottom of the window"
    dash.locator("#np-desc").scroll_into_view_if_needed()            # the fields in between scroll
    expect(dash.locator("#np-desc")).to_be_in_viewport()


def test_no_archive_page_no_mark_done_button_and_no_status_box_in_new_project(dash):
    expect(dash.locator('[data-page="archive"]')).to_have_count(0)
    expect(dash.locator("#dash-status option")).to_have_text(["Any status", "Active", "Pending"])
    dash.locator("#new-project").click()
    expect(dash.locator("#np")).to_be_visible()
    expect(dash.locator("#np-status")).to_have_count(0)          # the status is worked out, never typed
    dash.locator("#np-cancel").click()
    open_card(dash, "DEMO-1")
    expect(dash.locator("#v-arch")).to_have_count(0)


def test_new_personal_project_makes_its_brain_folder_and_opens_its_card(dash, folders):
    brain, work = folders
    dash.locator("#new-project").click()
    dash.locator("#np-work").uncheck()
    expect(dash.locator("#np-work-fields")).to_be_hidden()
    dash.locator("#np-id").fill("late report")
    dash.locator("#np-title").fill("Late report")
    dash.locator("#np-create").click()
    expect(dash.locator("#ov")).to_be_visible()                  # the new card opens
    expect(dash.locator("#f-title")).to_have_value("Late report")
    assert (brain / "projects" / "late_report" / "overview.md").is_file()          # spaces became _
    assert "(projects/late_report/overview.md)" in read(brain / "index.md")
    assert not (work / "late_report").exists()                   # a personal project has no repo folder
    close_card(dash)
    expect(row(dash, "late_report")).to_contain_text("Late report")


def test_new_work_project_also_makes_the_repo_folder_and_the_pasted_ticket_page(dash, folders):
    brain, work = folders
    dash.locator("#new-project").click()
    expect(dash.locator("#np-work")).to_be_checked()
    dash.locator("#np-id").fill("abc-9")
    dash.locator("#np-by").fill("Dana")
    dash.locator("#np-desc").fill("Email the late orders.")
    dash.locator("#np-create").click()
    expect(dash.locator("#ov")).to_be_visible()
    expect(dash.locator("#f-jira")).to_have_value("ABC-9")       # a Jira key: capitals, and it is the Jira field too
    assert "Email the late orders." in read(brain / "projects" / "ABC-9" / "requirements.md")
    assert "Created by: Dana" in read(brain / "projects" / "ABC-9" / "requirements.md")
    assert "second brain, projects/ABC-9/" in read(work / "ABC-9" / "CLAUDE.md")
    expect(dash.locator("#v-synced")).to_be_visible()            # its repo is there: the handoff gives its values


def test_a_new_project_with_a_taken_name_says_so_and_keeps_the_form(dash):
    dash.locator("#new-project").click()
    dash.locator("#np-work").uncheck()
    dash.locator("#np-id").fill("DEMO-1")
    dash.locator("#np-create").click()
    expect(dash.locator("#np-alert")).to_contain_text("already exists")
    expect(dash.locator("#np")).to_be_visible()
    expect(dash.locator("#np-id")).to_have_value("DEMO-1")
