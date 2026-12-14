# Before you write a page file

Run the `ticket-flow:ui-standards` skill first, even for a one-line edit or a style copied from elsewhere in
the file. Flowchart pages in `docs/diagrams/` follow `ticket-flow:flowchart`.

House rules (these beat the catalog):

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
