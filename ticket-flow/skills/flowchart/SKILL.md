---
name: flowchart
description: Draw or change a flowchart as one HTML file that opens in any browser. Use when the user asks to draw, chart or diagram a flow, a process or a structure, or to change a file in docs/diagrams/.
---
<!-- Built 2026-12-04, written by the rules of writing-for-agents. Moved into ticket-flow 2026-12-05 (0.2.3).
     Why HTML: the whole team has Claude, so Claude is the editor. One file, nothing to install, easy to send.
     The side file for a hand-edited diagram app was dropped 2026-12-05 (0.2.3): the team won't use it.
     Google Drawings was checked and dropped: programs cannot write to it.
     0.2.41 (setup rethink M24): the 7 checks are a script, check_chart.py; one question at a time. -->

A flowchart is one HTML file. People look at it in a browser. To change it, they ask Claude.

## Steps

1. **Understand it.** Steps, decisions or direction unclear: ask. One question at a time, each
   after the last answer. Otherwise draw. More than about 15 boxes: suggest one overview chart plus detail charts.
2. **New chart:** copy `template.html` from this skill's folder to
   `docs/diagrams/<lowercase-name-with-hyphens>.html` (make the folder if missing; a file with that
   name exists: ask before replacing). Then swap the sample chart for the new one: chart map, title, the
   line under it, the `aria-label` and `<desc>` of the drawing, boxes, arrows, legend. Remove the
   two sample cards under the legend unless the chart comes from a project's code.
   **Existing chart:** read its chart map first. Change the drawing and the chart map together.
   Keep the ids of boxes that stay.
3. **Check**, after every chart write, before the engineer sees the chart:
   `python3 "${CLAUDE_SKILL_DIR}/scripts/check_chart.py" <file> --picture` (Windows: `python`).
   It runs 7 checks and names the box or arrow that fails: (1) the chart map = the drawing,
   nothing extra; (2) no two boxes overlap; (3) no arrow through a box; (4) the legend shows only
   the roles used, 4 at most; (5) 1 to 5 words in a box, 1 to 3 on an arrow;
   (6) no link outside the file; (7) no secret. Fix each one and run it again. Done when it prints "all 7 checks passed".
   With the project checks on, a chart that fails is refused before it is written.
4. **Look.** The script took a picture (it prints the path): open it with the Read tool and check
   that no label sits on a line and the chart reads top to bottom. No picture (no Playwright, the
   script says so): the engineer looks; ask them to open the file and say what to change.
5. **Hand over.** Open the file (`open <file>` on Mac, `start "" <file>` on Windows). Tell the engineer the
   path and, in one line, what the chart shows. Remind them once per chart: to share it, send the file
   itself, the link in the address bar only works on this computer.

## Chart of an existing project

When the engineer asks for a chart of this project, or of a part of it:

- Read the code first: the entry point, then what it calls. Draw what the code does, not what
  the README says it does.
- One chart, one question. Not clear which one they mean (how a request travels, how the files fit
  together, what one script does step by step): ask.
- Start with the overview: 8 to 12 boxes. Offer detail charts for the parts that need them.
- Box text is plain words. Under the drawing, add a short "Where in the code" list: box name, then
  file and function. It goes in the template's first `notes` card.
- A part you could not read or are not sure about gets the `other` role and a "?" in its text.
  List those for the engineer when you hand over.
- Follow every way the flow can stop early or branch (an error raised, an early return, a
  special case). Each one is either a box, or a line in a "Not shown" list under the drawing (the second `notes` card).
  Never drop one silently, and never fold a special case into a box that says something else.
- The last box says what the user sees at the end, as the code does it.

## Layout

- Grid. Column centres x = 120, 360, 600. Row centres y = 58, then 140 more per row. The main path
  runs down the middle column. Each extra column adds 240 to the width of the `viewBox`.
  `viewBox` height = last row centre + 52.
- Box: 200 by 56, centred on its grid point. Step `rx="8"`, start and end `rx="28"`.
  Decision: a diamond 200 wide and 100 high, as a `polygon`.
- Role = class on the box group: `step`, `ends`, `decision`, `wait`, `error`, `data`, `other`.
  Four roles at most in one chart. Same role, same colour.
- Arrow: a `path` with only vertical and horizontal parts (`M360 86V144`, `M600 226V478H464`).
  It starts on the edge of its box and stops 4 before the next one. It carries `data-from` and
  `data-to` with the box names from the chart map.
- Arrow label: next to where the arrow starts, 12 away from the line, never on it.
- Text: about 22 letters fit in a box. Longer: shorten it, or use two `tspan` lines.
- `--i` is the order of appearing: the row number, for boxes and for the arrows into them.

## House rules

- One file. No link to a font, script, style or picture outside it. It must work with no internet.
- This page has its own look: the `:root` block of the template. Do not run `ticket-flow:ui-standards` for it.
  A new value gets a new token there first. Colours are hex. Light look; dark only when the engineer asks.
- Top to bottom. Left to right only when the engineer asks.
- Words: 1 to 5 in a box, 1 to 3 on an arrow. A decision is a question, and its arrows say Yes and No.
- No tokens, real host names, real IDs or company links in a chart.
