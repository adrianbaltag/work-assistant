---
name: ui-standards
description: Design rules and a searchable design catalog (styles, colours, font pairs, UX rules, GSAP motion) for dashboards, tools and web pages. Use before writing or changing HTML, CSS, templates or page JavaScript, and when reviewing how a page looks.
---
<!-- Engine, data and references: copied unchanged from github.com/nextlevelbuilder/ui-ux-pro-max-skill
     v2.15.0, commit eceaaca (2026-12-03), MIT (LICENSE-ui-ux-pro-max.txt). Recreated 2026-12-03. -->
<!-- improvement: this file is our own, in plain English. Moved into the ticket-flow plugin 2026-12-05
     (0.2.3): colleagues call it ticket-flow:ui-standards. Our house rules sit on top of the catalog.
     Left out: the tests, validate_data.py, and the repo's other skills (brand, slides, logo, banner). -->
<!-- Added 2026-12-04: step 2 offers "3 samples" (samples.md). -->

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
   - Phone and desktop widths in a real browser, if this session has one. Say so if it doesn't.
   - Run `design:accessibility-review`, if it's installed.
   - Mobile app UI: read `references/pro-rules.md` and go through its checklist.

## House rules (these beat the catalog)

- Every colour, font size, spacing step and duration is a token in one `:root` block in the main
  stylesheet. No raw values anywhere else. A new value gets a new token first.
- Colours are hex. Transparency is 8-digit hex (`#F25C5424`). Catalog snippets that use `rgba()`
  get changed to a token. Don't rewrite a project's existing colours unless the engineer asks.
- Token names say the meaning (`--critical`, `--text-muted`), not the look.
- Colour carries meaning, never alone: pair it with text or an icon.
- Light and dark: redefine the tokens under `prefers-color-scheme: dark`. The default look is dark only;
  add a light set only when the engineer asks.
- Contrast: 4.5:1 for text, 3:1 for large text and controls.
- Charts: the catalog picks the chart type. `dataviz` picks the chart colours, if it's installed.
- Fonts: two families at most, never the browser default. Fluid sizes with `clamp()`,
  `tabular-nums` in tables.
- Spacing: a 4px scale as tokens, `gap` instead of margins.
- Motion: smooth transition on every state change. Richer animation uses GSAP (or the stack's own
  best library). Animate `transform` and `opacity` only. One main moment per page.
  Always honour `prefers-reduced-motion`.
  Tables and dense data: plain easing (`power2.out`), no bounce or overshoot.
- SVG icons, never emoji as icons.

## Side files

- Full review or audit of a page: read `references/quick-reference.md` (all 141 rules, long).
  On the work machine search it for the one section needed instead of reading it whole.
- Mobile app UI before delivery: `references/pro-rules.md`.
