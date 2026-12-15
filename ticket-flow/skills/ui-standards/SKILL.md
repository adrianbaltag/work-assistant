---
name: ui-standards
description: Design rules, a searchable design catalog (styles, colours, font pairs, UX rules, GSAP motion) and the mock-up flow for a new page, for dashboards, tools and web pages. Use before writing or changing HTML, CSS, templates or page JavaScript, and when reviewing how a page looks.
---
<!-- Engine, data and references: copied unchanged from github.com/nextlevelbuilder/ui-ux-pro-max-skill v2.15.0, commit 8b1c526 (2026-12-15, read 2026-12-14), MIT (LICENSE-ui-ux-pro-max.txt). -->
<!-- Mock-up flow lines borrowed from github.com/daymade/claude-code-skills `ui-designer`, commit 911825e, MIT (LICENSE-daymade-claude-code-skills.txt): study the reference pictures for colours, fonts, components and spacing, a helper for many pictures. -->
<!-- Mock-up flow lines borrowed from github.com/grasmash/drupal-claude-skills `mockup-parity`, commit 19514f4, MIT (LICENSE-grasmash-drupal-claude-skills.txt): the approved mock-up is the law for the look, read values from its CSS, element by element, never drop a working feature. -->
<!-- Mock-up flow lines borrowed from github.com/simota/agent-skills `pixel`, commit 80dade0, MIT (LICENSE-simota-agent-skills.txt): a font name from a picture is a guess, JPEG colours drift, screenshot compare with 3 fix rounds at most. -->
<!-- improvement: this file is our own, in plain English. Moved into the ticket-flow plugin 2026-12-05
     (0.2.3): colleagues call it ticket-flow:ui-standards. Our house rules sit on top of the catalog.
     Left out: the tests, validate_data.py, and the repo's other skills (brand, slides, logo, banner). -->
<!-- Added 2026-12-04: step 2 offers "3 samples" (samples.md). 2026-12-14 (setup rethink M23): the mock-up flow
     the engineer agreed 2026-12-12, laptop width only. -->

# UI standards

Every page in a project looks the same. The look is picked once from the catalog, saved in the
project, and reused.

## The search tool

`scripts/search.py` sits next to this file. It only reads the CSV files in `data/`. It needs
Python 3 and nothing else, and makes no network calls.

Run it by its full path, so the shell stays in the project:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/search.py" "<query>" <options>
```

Windows: `python "${CLAUDE_SKILL_DIR}\scripts\search.py"`. If `${CLAUDE_SKILL_DIR}` is not filled in
with a real folder, use the "Base directory for this skill" that Claude Code shows when the skill loads.

Queries: one intent, 2 to 5 words (`"keyboard focus modal"`). Off-topic or empty result: retry once
with a narrower query or an explicit `--domain`. Still nothing: say so, and say that what follows is
general advice, not a catalog match. Results are suggestions. They never beat the engineer or a project file.

## Steps

1. **Find the project's look.** Check in this order and stop at the first hit:
   - The project's own CLAUDE.md sets the look or stack: follow it. Done.
   - `design-system/<project>/MASTER.md` exists: read it. A file in `pages/<page>.md` beats it for
     that page.
   - A `:root` token block exists in the main stylesheet: those tokens are the look. Use and add.
     Keep the project's fonts and its way of animating too. Add no new library (GSAP included) and
     don't restyle or re-token existing code unless the engineer asks.
     The engineer asks to change the palette: read `samples.md` and follow it.
   - None of these: go to step 2.
2. **Ask: "Default look, or see 3 samples?"** (new project only). The team look is in
   `default-look.css` next to this file: shades of black, Poppins, white accent, colour for status only.
   - Default: copy its `:root` block into the main stylesheet and go to step 4.
   - 3 samples: read `samples.md` next to this file and follow it. Then go to step 4.
   - A whole new look, fonts and style too (only when the engineer asks for that): carry on below.

   **Pick a whole new look with the engineer.** Find the stack from the project files; ask if
   unclear. Then run:
   ```bash
   python3 <search.py> "<product type> <industry> <mood words>" --design-system -f markdown \
     --motion <1-10> --density <1-10> -p "<Project name>"
   ```
   Dashboards and tools: `--density 8`. Motion: `6` unless the engineer says otherwise.
   Dashboards and tools: skip the "Pattern" part of the output. It describes a marketing page
   (hero, call-to-action) and does not fit. Use the style, colours, fonts and motion only.
   The output gives light colours only: work out the dark set before showing it.
   Show the engineer the style, colours and font pair in a few plain lines. Wait for their yes or changes.
3. **Save it.** After their yes, run the same command with
   `--persist --tokens css --output-dir "<absolute project folder>"`. It writes
   `design-system/<project>/MASTER.md` and `tokens.css`. It skips files that exist. Never add
   `--force` unless the engineer says so. Put the tokens into the one `:root` block (house rules below).
4. **Build.** Look things up only when needed, with `-n 3`:
   | Need | Option |
   |---|---|
   | UX or accessibility rule | `--domain ux` |
   | Animation snippet (GSAP) | `--domain gsap` |
   | Font pair / single font | `--domain typography` / `--domain google-fonts` |
   | Colour palette, style | `--domain color`, `--domain style` |
   | Chart type | `--domain chart` |
   | Icons | `--domain icons` |
   | How to do it in the stack | `--stack html-tailwind` (also `react`, `react-native`, `vue`, `nextjs`, ...) |
5. **Check before the engineer tests.**
   - Laptop width only, unless the project's CLAUDE.md asks for phone. Look in a real browser, if this
     session has one. Say so if it doesn't.
   - Run `design:accessibility-review`, if it's installed.
   - Mobile app UI: read `references/pro-rules.md` and go through its checklist.

## A new page: the mock-up flow

A new page file is built from a mock-up the engineer approved. A change to an existing page skips this.
The engineer typed "no mock-up for this one": skip steps 4 to 6 for that page. The project checks refuse a
new `.html` page without one of the two.

1. **Pictures.** When this skill loads, the hook hands the names of the pictures in the second brain's
   `ui_references/`. None there: tell the engineer the hook's line word for word, and wait until they add
   pictures or say go on without.
2. **Open them.** Read each picture with the Read tool. More than 4: one helper agent reads them and hands
   back step 3's notes, so this chat stays small.
3. **Write what you see:** colours (hex), fonts, text sizes, spacing, corners, shadows, how cards and
   tables look. The pictures are a reference for colours, fonts and spacing, never a copy: the page is a
   new design for this project. A font name read from a picture is a guess: say so. A JPEG's colours drift:
   write "about #1E2A3A".
4. **One mock-up.** One HTML file of the whole page: `design-system/mockup-<page>.html` (`<page>` = the
   page file's name without `.html`). Made-up data, the house rules below, colours as hex in `:root`.
   Laptop width (1440 px).
5. **Ask.** Run `python3 "${CLAUDE_SKILL_DIR}/scripts/mockup_yes.py" ask design-system/mockup-<page>.html`
   (Windows: `python`). Give the engineer the command to open it (`open <file>`; Windows `start <file>`)
   and ask: "Is this the look? Type yes, or say what to change."
6. **A change or a yes.** A change: edit the mock-up, then step 5 again. A yes: the mock-up is approved and
   is now the reference. It is the law for the look, not a reason to drop a working feature it does not
   show: ask about those.
7. **The real page.** Exactly like the mock-up: same layout, colours, fonts, sizes and spacing;
   only the data differs. Copy the exact values from the mock-up's CSS; never guess them from how it looks.
8. **Compare.** Run `python3 "${CLAUDE_SKILL_DIR}/scripts/compare_mockup.py" <mock-up> <page file or
   address>`. It saves both side by side and a difference picture (red = differs) next to the mock-up,
   and prints the share of pixels that differ. Read both pictures.
9. **Fix.** Go element by element, top to bottom: there or missing, size, colour, position, spacing. Fix,
   then step 8 again. 3 rounds at most: then tell the engineer what is still different. No Playwright: the
   script says so; the engineer compares by eye and says what to change.
10. **The final look.** The engineer opens the page and says done, or what to change.

## House rules (these beat the catalog)

In `at-page-file.md`, next to this file. Read it before any page edit (the hook hands it at the first one).

## Side files

- Full review or audit of a page: read `references/quick-reference.md` (all 141 rules, long).
  On the work machine search it for the one section needed instead of reading it whole.
- Mobile app UI before delivery: `references/pro-rules.md`.
