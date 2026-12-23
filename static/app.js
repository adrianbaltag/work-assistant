// Dashboard: fetch projects from Flask, draw tiles + filters + one page of the list.
// Python does the logic (sorting, days_ago, quiet, the milestone counts); paging.js does the paging maths and
// the words of the two milestone cells; this file draws.

const $ = id => document.getElementById(id);
// Shown when fetch() gets no answer at all (the app was stopped). Used by chat.js and todo.js.
const REACH_ERROR = "Could not reach the app. Is it still running in the terminal?";
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;"}[c]));
const ago = n => n === 0 ? "today" : n === 1 ? "1 day ago" : `${n} days ago`;
// A small line drawing by its name (the drawings are at the top of index.html). aria-hidden: screen readers
// skip it, the words or the label next to it say what it is.
const icon = name => `<svg class="ico" aria-hidden="true"><use href="#i-${name}"/></svg>`;
// A table cell's text: one line (app.css .clip), cut with "…"; hover shows all of it. Empty = a grey dash.
const clip = s => s ? `<span class="clip" title="${esc(s)}">${esc(s)}</span>` : '<span class="none">—</span>';
// The thin bar next to "M3 of 5". share = how full, 0 to 100 (milestoneShare in paging.js: the ticked
// milestones Python counted). A full bar is green.
const milestoneBar = share =>
  `<span class="mbar${share === 100 ? " full" : ""}" style="--p:${share}%" aria-hidden="true"><i></i></span>`;
// A milestone cell, e.g. "M8 of 12 · hourly job runs": the number on its own line (never cut), the name under it.
// share = with the thin bar next to the number (Working on, a project with a checklist); null = no bar.
// Text without " · " and without a bar = a plain clip. The whole text is the cell's hover title.
const stepCell = (s, share = null) => {
  const text = String(s ?? "");
  const [num, ...name] = text.split(" · ");
  if (!name.length && share === null) return `<span class="c next">${clip(text)}</span>`;
  const number = `<span class="mnum">${esc(num)}</span>`;
  return `<span class="c next" title="${esc(text)}">`
    + (share === null ? number : `<span class="mline">${number}${milestoneBar(share)}</span>`)
    + (name.length ? `<span class="clip">${esc(name.join(" · "))}</span>` : "") + `</span>`;
};
// Priority: three small bars and the word (the bars alone would be colour and shape only).
const prio = level => `<span class="prio pr-${esc(level)}"><span class="bars" aria-hidden="true"><i></i><i></i><i></i></span>${esc(level)}</span>`;
// The "Blocked by" cell of a row: one line per blocker, with who set it in front:
// "you" (the Blocker button on the card) or "log" (Claude's tracking log says PENDING).
// A project with no Claude folder shows the Blocked by text typed on its card, with no label.
// One blocker may take two lines of the row; two blockers get one line each (app.css .blk).
const blockedBy = p => {
  const plain = !p.linked && p.blocked_by ? 1 : 0;
  const cls = p.blockers.length + plain > 1 ? "blk clip" : "blk";
  const lines = p.blockers.map(b => `<span class="${cls}" title="${esc(b.by)}: ${esc(b.text)}">`
    + `<span class="by">${esc(b.by)}</span>${esc(b.text || "pending")}</span>`);
  if (plain) lines.push(`<span class="${cls}" title="${esc(p.blocked_by)}">${esc(p.blocked_by)}</span>`);
  return lines.join("") || '<span class="none">—</span>';
};

// The 5 tiles. The first four pick from the open projects; Completed shows the finished ones (completed.js).
const TABS = {
  all:       {label: "All open",   c: "var(--text)",    keep: p => true},
  critical:  {label: "Critical",   c: "var(--critical)",  keep: p => p.priority === "critical"},
  pending:   {label: "Pending",    c: "var(--pending)",  keep: p => p.shown_status === "pending"},
  quiet:     {label: "Gone quiet", c: "var(--quiet)", keep: p => p.quiet},
  completed: {label: "Completed",  c: "var(--active)", keep: p => true},
};
let tab = "all";
let projects = [];
let completed = [];     // finished projects (projects\_archive\), newest first
// Search box + the two dropdowns. Kept while you move between sidebar pages; F5 starts clean.
const filters = {q: "", status: "", prio: ""};
let page = 1;
let perPage = 3;        // rows per page: fitRows() sets it from the window height
let readOk = false;     // false = the last read failed: the error stays on screen until a read works
let asked = 0;          // counts reads; an answer older than the one on screen is dropped
let onScreen = 0;
let focusAfter = null;  // the row to focus once a read lands: {id, from = the read that asked for it}.
                        // Kept until that read (or a newer one) lands: an older refresh must not use it up.

// Re-read the notes from disk on page load, on every tab switch, every 30 seconds and when you come
// back to this browser tab (so a card Claude just updated shows without pressing F5).
// animate = rows slide in (only for a tile click; a refresh must not flicker).
// focusId = put the keyboard focus on that project's row (the card you just closed).
async function load(animate = false, focusId = null) {
  const number = ++asked;
  if (focusId) focusAfter = {id: focusId, from: number};
  try {
    const response = await fetch("/api/projects");
    if (!response.ok) {
      // The app sends its own plain words when it can (e.g. "Can't open the projects folder ...").
      const problem = await response.json().catch(() => ({}));
      throw Object.assign(new Error(problem.error || `server said ${response.status}`), {plain: Boolean(problem.error)});
    }
    const data = await response.json();
    if (number < onScreen) return;       // a newer read already drew (e.g. the card you just saved)
    onScreen = number;
    projects = data.projects;
    completed = data.completed;
    readOk = true;
    drawHeader(data.today);
    draw(animate, focusAfter && focusAfter.id);
    if (focusAfter && number >= focusAfter.from) focusAfter = null;
  } catch (err) {
    if (number < onScreen) return;
    onScreen = number;
    readOk = false;
    if (focusAfter && number >= focusAfter.from) focusAfter = null;
    const advice = err.plain ? "" : ". Check the terminal where the app runs.";    // the app's words already say what to do
    put($("list"), `<div class="empty bad"><b>Could not read your projects.</b>${esc(err.message)}${advice}</div>`);
  }
}

// A date as "Friday · 30 October 2026" (CSS shows it in capitals). The To do page uses it too.
const longDate = day => day.toLocaleDateString("en-GB", {weekday: "long"}) + " · "
  + day.toLocaleDateString("en-GB", {day: "numeric", month: "long", year: "numeric"});

// The line under the title: totals for ALL open projects, the filters never change it.
function drawHeader(today) {
  $("date").textContent = longDate(new Date(today + "T12:00:00"));
  const n = k => projects.filter(TABS[k].keep).length;
  // "ready to complete" = tickets Claude has closed: their row ends in a green Complete button waiting for you.
  const ready = projects.filter(p => p.ready === "closed" && !p.problem).length;
  $("summary").innerHTML = `${projects.length} open · <b class="s-critical">${n("critical")} critical</b>`
    + ` · <b class="s-pending">${n("pending")} pending</b> · <b class="s-quiet">${n("quiet")} gone quiet</b>`
    + (ready ? ` · <b class="s-active">${ready} ready to complete</b>` : "");
}

// How many rows fit between the top of the list and the bottom of the window, so the page never
// scrolls up/down. The row, header and footer heights are read from app.css (:root --row-h etc.),
// so changing them there is enough. They never change, so they are read once (the first time).
let sizes = null;
function fitRows() {
  if ($("page-dash").hidden) return;      // hidden = nothing to measure; keep the last count
  let s = sizes;
  if (!s) {
    const css = getComputedStyle(document.documentElement);
    const px = name => parseFloat(css.getPropertyValue(name));
    s = {row: px("--row-h"), head: px("--head-h"), foot: px("--foot-h"),
         below: parseFloat(getComputedStyle($("page-dash")).paddingBottom) + 2};   // + the list's top and bottom border
    if (Object.values(s).every(Number.isFinite)) sizes = s;    // kept only if app.css had loaded (real numbers)
  }
  const top = $("list").getBoundingClientRect().top + window.scrollY;
  const room = window.innerHeight - top - s.below - s.head - s.foot;
  const first = (page - 1) * perPage;     // the top row you are looking at...
  perPage = rowsThatFit(room, s.row);
  page = pageHolding(first, perPage);     // ...stays on screen when the count changes
}

// Put new HTML in a box, but only when it differs from what is there: the 30 s refresh mostly finds
// nothing new, and a redraw would drop the keyboard focus, a hover tooltip or a half-done click.
// force = draw anyway (the slide-in on a page/tile change). Returns true when it redrew.
function put(box, html, force = false) {
  if (!force && box.drawn === html) return false;
  box.innerHTML = html;
  box.drawn = html;
  return true;
}

// The tile or list button that has the keyboard focus, as a CSS selector, so a redraw can give it back.
// A page number is found by its number, Prev/Next by data-arrow (their number changes).
function focusedInList() {
  const el = document.activeElement;
  if (!el || !($("list").contains(el) || $("tabs").contains(el))) return null;
  if (el.dataset.tab) return `[data-tab="${el.dataset.tab}"]`;
  if (el.dataset.open) return `[data-open="${CSS.escape(el.dataset.open)}"]`;
  if (el.dataset.complete) return `[data-complete="${CSS.escape(el.dataset.complete)}"]`;
  if (el.dataset.restore) return `[data-restore="${CSS.escape(el.dataset.restore)}"]`;
  if (el.dataset.arrow) return `[data-arrow="${el.dataset.arrow}"]`;
  if (el.dataset.go) return `[data-go="${el.dataset.go}"]:not([data-arrow])`;
  return null;
}

// Put the focus back after a redraw, so it never falls off the page. If that button is gone (Prev/Next
// went grey, the row moved to another page or was archived), the next best one that is there:
// the first row, the current page number, "Clear filters", the chosen tile.
function refocus(selector) {
  const tries = [`#tabs ${selector}`, `#list ${selector}`, "#list [data-open]", '#list [aria-current="page"]',
                 "#list [data-clear]", '#tabs [aria-selected="true"]'];
  // One look-up per try, in this order (one querySelectorAll would return them in page order instead).
  // offsetParent = null: hidden (a narrow window hides most page numbers), so it can't take the focus.
  tries.map(t => document.querySelector(t)).find(b => b && !b.disabled && b.offsetParent)?.focus();
}

function draw(animate = false, focusId = null) {
  const keep = focusId ? `[data-open="${CSS.escape(focusId)}"]` : focusedInList();
  const done = tab === "completed";
  // Completed has no status or priority to filter on: only the search box counts there.
  const shownFilters = done ? {q: filters.q, status: "", prio: ""} : filters;
  const filtering = filtersOn(shownFilters);
  const passed = filterProjects(projects, filters);
  const passedDone = filterProjects(completed, {q: filters.q, status: "", prio: ""});
  const tilesDrew = put($("tabs"), Object.entries(TABS).map(([k, t]) => {
    const n = k === "completed" ? passedDone.length : passed.filter(t.keep).length;
    return `<button role="tab" data-tab="${k}" aria-selected="${k === tab}" class="${n ? "" : "zero"}" style="--c:${t.c}">`
      + `<span class="tl">${k === "all" ? "" : '<span class="dot"></span>'}${t.label}</span><span class="n">${n}</span></button>`;
  }).join(""));
  $("dash-clear").hidden = !filtering;
  $("dash-status").hidden = $("dash-prio").hidden = done;
  $("dash-q").classList.toggle("on", Boolean(filters.q.trim()));
  $("dash-status").classList.toggle("on", Boolean(filters.status));
  $("dash-prio").classList.toggle("on", Boolean(filters.prio));

  const rows = done ? passedDone : passed.filter(TABS[tab].keep);
  const labels = done ? ["Project", "Finished", "How it ended"]
    : ["Project", "Status", "Priority", "Working on", "Next step", "Blocked by", "Updated"];
  const head = `<div class="prow head${done ? " done" : ""}">${labels.map(h => `<span class="lbl">${h}</span>`).join("")}</div>`;
  const empty = emptyMessage(done ? passedDone.length : passed.length, rows.length, filtering);
  const nothing = done ? "<b>Nothing here.</b>Projects you complete land here. Restore brings one back."
    : "<b>Nothing here.</b>No open project matches this tab.";
  const html = empty === "nomatch"
    ? `<div class="plist">${head}<div class="nomatch"><b>No projects match these filters.</b>`
      + `<button class="btn primary" data-clear>Clear filters</button></div></div>`
    : empty ? `<div class="empty">${nothing}</div>`
    : listHtml(rows, head, filtering, focusId, done);
  const slide = animate && !empty;
  const drew = put($("list"), html, slide);
  // The slide-in class is added after, so the next refresh compares the same HTML and leaves it alone.
  if (drew && slide) $("list").firstElementChild.classList.add("anim");
  if (keep && (drew || tilesDrew || focusId)) refocus(keep);   // focusId: the card just closed, its focus is gone
}

// One page of rows + the footer (count and page buttons). focusId = the card you just closed:
// its project may have moved (saving puts it at the top), so show the page that holds it.
function listHtml(rows, head, filtering, focusId, done = false) {
  fitRows();
  const at = focusId ? rows.findIndex(p => p.id === focusId) : -1;
  if (at >= 0) page = pageHolding(at, perPage);
  const pages = Math.ceil(rows.length / perPage);
  page = Math.min(Math.max(page, 1), pages);    // the list shrank (refresh, card closed): last page
  const from = (page - 1) * perPage;
  const shown = rows.slice(from, from + perPage);
  const count = footerText(from, shown.length, rows.length, done ? completed.length : projects.length, filtering);
  const pager = pages < 2 ? "" : `<nav class="pager" aria-label="Pages">`
    + `<button data-go="${page - 1}" data-arrow="prev" ${page === 1 ? "disabled" : ""}>‹ Prev</button>`
    + pageList(pages, page).map(n => n === "…" ? '<span class="gap">…</span>'
      : `<button data-go="${n}" ${n === page ? 'aria-current="page"' : ""}>${n}</button>`).join("")
    + `<button data-go="${page + 1}" data-arrow="next" ${page === pages ? "disabled" : ""}>Next ›</button></nav>`;

  // One list line = the row button (click or Enter opens that project's card) and, after it, the row end:
  // a grey "In progress" label or a green Complete button (rowEnd). Two buttons side by side,
  // because a button can't sit inside a button. Tab reaches both. Completed rows: completed.js.
  if (done) return `<div class="plist">${head}${shown.map(doneRow).join("")}<div class="pfoot"><span>${count}</span>${pager}</div></div>`;
  return `<div class="plist">${head}${shown.map((p, i) => `
    <div class="prow-wrap" style="animation-delay:${i * 40}ms">
    <button type="button" class="prow" data-open="${esc(p.id)}">
      <span class="c"><span class="pline"><span class="pname clip" title="${esc(p.title)}">${esc(p.title)}</span>${behindLabel(p)}</span>
        <span class="pline pjira"><span>${p.jira ? esc(p.jira) : "no Jira"}</span>${gitLine(p)}</span></span>
      <span class="c"><span class="pill st-${esc(p.shown_status)}">${esc(p.shown_status)}</span></span>
      <span class="c">${prio(p.priority)}</span>
      ${stepCell(workingOnWords(p.working_on), milestoneShare(p))}
      ${stepCell(nextStepWords(p))}
      <span class="c">${blockedBy(p)}</span>
      <span class="c">${updated(p)}</span>
    </button>${rowEnd(p)}
    </div>`).join("")}<div class="pfoot"><span>${count}</span>${pager}</div></div>`;
}

// The git line of a row or the card, from Python (p.git_text, e.g. "355ae38 · main · 2 unsaved"). No repo =
// nothing shown. inRow = on a list row, where a long line is cut with "…"; the card's head shows all of it.
function gitLine(p, inRow = true) {
  if (!p.git_text) return "";
  const title = 'title="last commit · branch · files not committed"';
  return inRow ? `<span class="pgit clip" ${title}>${icon("git")}<span class="clip">${esc(p.git_text)}</span></span>`
    : `<span class="pjira pgit" ${title}>${icon("git")}${esc(p.git_text)}</span>`;
}

// The red "notes are behind" label: handoff.md is older than the repo's newest commit. An icon and words, not
// only the colour.
const behindLabel = p => !p.notes_behind ? ""
  : `<span class="behind" title="handoff.md is older than the newest commit">${icon("warn")}notes are behind</span>`;

// The Updated cell: "3 days ago". A project gone quiet gets the moon icon and its own colour.
const updated = p => p.quiet
  ? `<span class="ago q" title="Gone quiet: nothing new for a while">${icon("quiet")}${ago(p.days_ago)}</span>`
  : `<span class="ago">${ago(p.days_ago)}</span>`;

// Filters, resize, fonts: draw again from the projects already read. Not after a failed read:
// the "Could not read your projects" message must stay until the app answers again.
const redraw = () => { if (readOk) draw(); };

$("tabs").addEventListener("click", e => {
  const button = e.target.closest("[data-tab]");
  if (!button) return;
  tab = button.dataset.tab;
  page = 1;
  // An old "Could not restore" belongs to the tab it came from. Notes with an X stay until you close them.
  $("dash-alert").querySelectorAll(".alert.bad").forEach(a => a.remove());
  // Show the tab at once from what was read last, then read again behind it: a read runs git in every
  // repo and takes seconds on a slow laptop. After a failed read there is nothing to show yet: read first.
  if (readOk) draw(true);
  load(!readOk);
});

// Filters: any change goes back to page 1. The search waits until you stop typing for 150 ms.
let typing;
$("dash-q").addEventListener("input", () => {
  clearTimeout(typing);
  typing = setTimeout(() => { filters.q = $("dash-q").value; page = 1; redraw(); }, 150);
});
$("dash-status").addEventListener("change", () => { filters.status = $("dash-status").value; page = 1; redraw(); });
$("dash-prio").addEventListener("change", () => { filters.prio = $("dash-prio").value; page = 1; redraw(); });
// Clear filters empties the search and both dropdowns; the chosen tile stays. Both Clear buttons
// vanish when clicked, so the keyboard focus goes to the search box (not lost on the page).
function clearFilters() {
  clearTimeout(typing);
  filters.q = filters.status = filters.prio = "";
  $("dash-q").value = $("dash-status").value = $("dash-prio").value = "";
  page = 1;
  redraw();
  $("dash-q").focus();
}
$("dash-clear").addEventListener("click", clearFilters);

// A new window size = a new number of rows per page (wait until the resizing stops).
let resizing;
window.addEventListener("resize", () => {
  clearTimeout(resizing);
  resizing = setTimeout(redraw, 150);
});
// Same when the web fonts (Google Fonts) arrive after the first draw: the text above the list
// changes height, so count the rows again.
document.fonts.addEventListener("loadingdone", redraw);

// Sidebar: Dashboard / To do / Ideas / Ask Claude (and the dashboard's Ask Claude button). Each switch re-reads from disk.
document.querySelector(".app").addEventListener("click", e => {
  const button = e.target.closest("[data-page]");
  if (button) showPage(button.dataset.page);
});

function showPage(page) {
  if (page === "ask" && !$("page-ask").hidden) return;     // already here: keep the chat
  document.querySelectorAll(".nav[data-page]").forEach(n =>
    n.dataset.page === page ? n.setAttribute("aria-current", "page") : n.removeAttribute("aria-current"));
  $("page-dash").hidden = page !== "dash";
  $("page-todo").hidden = page !== "todo";
  $("page-ideas").hidden = page !== "ideas";
  $("page-ask").hidden = page !== "ask";
  if (page === "dash") load();
  else if (page === "todo") loadTodos();      // todo.js
  else if (page === "ideas") loadIdeas();     // ideas.js
  else if (page === "ask") askAll();
}

// Global Ask Claude: answers only. Opening the page starts a fresh chat (decided): an old one
// may answer from notes that changed since.
function askAll() {
  makeChat($("ask-chat"), {
    sub: "about all your open projects",
    intro: "I can read the note of every open project. What do you need?",
    chips: ["What should I work on this morning?", "Which projects are blocked?",
            {label: "Quick summary", ask: "Give me a quick summary of all my open projects together: "
              + "a short paragraph or a few bullet points."},
            {label: "My next steps", ask: "For each open project, critical first, write a short paragraph "
              + "covering: the issue, where I stand, the next step(s), and the fix (planned or done). "
              + "Say so if the notes don't cover one of these."}],
    placeholder: "Ask about your projects…",
    url: "/api/ask",
    note: "Answers only. To change a project, ask in its card.",
  });
}

// Click a row = open that project's card (card.js). Complete and Restore: completed.js.
// Also the page buttons and "Clear filters".
$("list").addEventListener("click", e => {
  const complete = e.target.closest("[data-complete]");
  if (complete) return askComplete(complete.dataset.complete);
  const back = e.target.closest("[data-restore]");
  if (back) return restoreProject(back.dataset.restore);
  const row = e.target.closest("[data-open]");
  // You dragged over the text to copy it (mouse only: Enter has e.detail 0 and always opens).
  if (row && e.detail && String(window.getSelection())) return;
  if (row) return openCard(row.dataset.open);
  const go = e.target.closest("[data-go]");
  if (go && !go.disabled) { page = Number(go.dataset.go); draw(true); return; }
  if (e.target.closest("[data-clear]")) clearFilters();
});

// Auto refresh, only while the dashboard is the page shown and the browser tab is in front.
// It redraws only the table: an open project card (a pop-up over it) is not touched.
const REFRESH_SECONDS = 30;
const dashShown = () => !$("page-dash").hidden && document.visibilityState === "visible";
setInterval(() => { if (dashShown()) load(); }, REFRESH_SECONDS * 1000);
document.addEventListener("visibilitychange", () => { if (dashShown()) load(); });

load();
