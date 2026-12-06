# Three sample looks

<!-- Added 2026-12-04. Choices: colours only, ask the mood first, dark only, same on both machines. -->

The engineer picks a palette by looking at it, not by reading hex codes.

1. **Ask first:** "Do you have colours, palette pictures or a site you like? Send them all, then I
   build." Wait for the answer. They have some: build one look per picture or code they sent, skip the
   catalog, and go to step 3. They have none: ask "What feeling should it have?" (calm, sharp, warm, ...).
   <!-- Retro 2026-12-04: 3 rounds of catalog palettes were rejected before the engineer's own pictures came. -->
2. **Pick 3 palettes** (only when they sent nothing). Search the catalog with their words and the product
   type: `--domain color -n 6`. Choose 3 that are clearly different from each other.
   - Dark only. The catalog gives light colours: work out the dark set for each.
   - Each palette fills the colour tokens of `default-look.css`, same names: background, surfaces,
     borders, text, focus, and the four status colours with their soft versions.
   - Status colours stay easy to tell apart. Contrast: 4.5:1 for text, 3:1 for controls.
   - Only colours change. Fonts, sizes, spacing and motion stay as in `default-look.css`
     (in a project that has its own look: as in that project).
3. **Build one preview page:** `design-system/preview-looks.html` in the project. One file, no
   libraries.
   - The same small sample three times, side by side, stacked on a narrow screen: a header, three
     number cards, a table with status pills, one button.
   - Each sample has a label: its number, a two-word name, and its background, surface, text and
     accent hex values.
   - Each sample sits in its own wrapper (`.look-1`, `.look-2`, `.look-3`) that sets the tokens.
     Those three wrappers are the only place raw hex values go.
4. **Hand it over.** Give the command to open it (`open design-system/preview-looks.html`; on
   Windows `start design-system\preview-looks.html`). Ask: "Which number, or what should change?"
   A change ("2, but a darker background") means: update the page, ask again.
5. **After their pick:** put that look's colour tokens into the one `:root` block of the main
   stylesheet. Ask if the preview page should be deleted. Then carry on with the build step.
