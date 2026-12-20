// Dashboard paging maths: pure functions, no page or window in here, so tests/test_paging_js.py can
// run this file in Node. The browser loads it before app.js, which uses these functions (card.js,
// completed.js and ideas.js use some too).

const SEARCH_IN = ["title", "jira", "working_on", "next", "blocked_by", "my_blocker"];
const MIN_ROWS = 3;     // a very short window shows 3 rows and scrolls a little, not 1 row per page

const filtersOn = filters => Boolean(filters.q.trim() || filters.status || filters.prio);

// How full the thin bar next to "M3 of 5" is, 0 to 100: the share of milestones Python counted as ticked in
// requirements.md (a split milestone, M3a and M3b, is two lines there). 100 only when every one is ticked.
// null = no checklist, or a row without the counts: no bar.
function milestoneShare(p) {
  const done = Number(p.milestones_done), total = Number(p.milestones_total);
  if (!(total > 0) || !(done >= 0)) return null;
  return done >= total ? 100 : Math.min(99, Math.round(done / total * 100));
}

// The words of the Working on cell: Python's "All 5 milestones done" is written "5 of 5 done" there.
const workingOnWords = text => String(text ?? "").replace(/^All (\d+) milestones done$/, "$1 of $1 done");

// The words of the next step: "M4 · email the report" -> "M4 of 5 · email the report".
// Only while two or more milestones are open: then Python took the next step from the checklist. On the last
// one, and with no checklist, it is the handoff's own text, which stays as written (never "M10 of 9").
function nextStepWords(p) {
  const next = String(p.next ?? ""), total = Number(p.milestones_total);
  return total - Number(p.milestones_done) > 1 ? next.replace(/^(M\d+[a-z]?)(?= ·|$)/, `$1 of ${total}`) : next;
}

// A day, month first: "2026-12-14" -> "12/14/2026". Anything else is shown as it is.
const usDate = day => String(day ?? "").replace(/^(\d{4})-(\d{2})-(\d{2})$/, "$2/$3/$1");

// Where the search box looks: the fields as Python sent them, and the two cells as the row writes them
// ("5 of 5 done", "M4 of 5"), so the words on the screen can be searched for.
const searchWords = p => [...SEARCH_IN.map(field => p[field]), workingOnWords(p.working_on), nextStepWords(p)];

// The projects that pass the search box AND both dropdowns.
// The Status dropdown looks at the status the row shows (shown_status: "pending" while someone blocks
// the project), not at the one saved in the note.
function filterProjects(projects, filters) {
  const q = filters.q.trim().toLowerCase();
  return projects.filter(p =>
    (!q || searchWords(p).some(text => String(text ?? "").toLowerCase().includes(q)))
    && (!filters.status || (p.shown_status ?? p.status) === filters.status)
    && (!filters.prio || p.priority === filters.prio));
}

// The card's Save: only the boxes whose text is not what the card drew go to Flask.
// drawn = {field: text when the card was drawn}, now = {field: text in the box now}.
// A box you did not touch is never sent, so Save can't write an old value over a newer one in the note.
function changedFields(drawn, now) {
  return Object.fromEntries(Object.entries(now).filter(([field, text]) => text !== drawn[field]));
}

// Rows that fit in `room` pixels. A row height that could not be read (empty or 0) also gives MIN_ROWS.
function rowsThatFit(room, rowH) {
  const n = Math.floor(room / rowH);
  return Number.isFinite(n) && n > MIN_ROWS ? n : MIN_ROWS;
}

// The page that shows row number `first` (0 = the first row) at `perPage` rows a page.
const pageHolding = (first, perPage) => Math.floor(first / perPage) + 1;

// The page buttons: all of them up to 7 pages, else 7 slots like "1 … 4 5 6 … 12".
function pageList(pages, current) {
  if (pages <= 7) return Array.from({length: pages}, (_, i) => i + 1);
  const mid = Math.min(Math.max(current, 4), pages - 3);
  return [1, mid - 2 === 2 ? 2 : "…", mid - 1, mid, mid + 1, mid + 2 === pages - 1 ? pages - 1 : "…", pages];
}

// The footer's left side, e.g. "Showing 1–4 of 20" or "Showing 1–4 of 6 · filtered from 20".
// from = index of the first row shown, shown = rows on this page, total = rows in the tile, all = open projects.
function footerText(from, shown, total, all, filtered) {
  const range = shown === 1 ? `${from + 1}` : `${from + 1}–${from + shown}`;
  return `Showing ${range} of ${total}` + (filtered ? ` · filtered from ${all}` : "");
}

// What an empty list says. passed = projects the filters let through, inTile = those in the chosen tile.
// "nomatch" = "No projects match these filters." (the filters hid everything);
// "empty" = "Nothing here." (no projects, or the chosen tile has none of the ones passed); null = rows to show.
function emptyMessage(passed, inTile, filtered) {
  if (inTile) return null;
  return filtered && !passed ? "nomatch" : "empty";
}

// A long line (a History line on the card) cut to about `limit` characters, ending in "…".
// It is cut at a space so no word is split; one very long word is cut where the limit is.
// null = the text fits, so there is nothing to cut and no "Read more" button to show.
function shortText(text, limit) {
  if (text.length <= limit) return null;
  const cut = text.slice(0, limit);
  const space = cut.lastIndexOf(" ");
  // A space in the first half would throw away too much text: then cut at the limit instead.
  return (space > limit / 2 ? cut.slice(0, space) : cut).trimEnd() + "…";
}

// Text for a one-line field: every line break, with the spaces around it, becomes one space.
// Returns [the new text, where the text cursor belongs in it]: the cursor stays right after the same
// character as before, so typing goes on where you were (cursor = its place in the old text).
function oneLineAt(text, cursor) {
  const clean = part => part.replace(/\s*\n\s*/g, " ");
  return [clean(text), clean(text.slice(0, cursor)).length];
}

// Node (the tests) reads the functions from here; the browser has no `module` and just uses them.
if (typeof module !== "undefined") {
  module.exports = {filtersOn, filterProjects, rowsThatFit, pageHolding, pageList, footerText, emptyMessage, shortText,
                    oneLineAt, changedFields, milestoneShare, workingOnWords, nextStepWords, usDate};
}
