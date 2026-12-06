# draw.io on request

<!-- Own short version, 2026-12-04. Based on github.com/jgraph/drawio-mcp (plugins/claude-code/skills/drawio
     and shared/), Apache-2.0, commit a4cc631. Local only: no website, no fetched rules, no scripts. -->

Only when the engineer asks for a draw.io file, so that someone can drag boxes by hand. Everything stays on this
machine: never open the draw.io website, never build a link that carries the diagram.

## Steps

1. **Find the draw.io app.** Use the first path that exists, always in quotes:
   - Mac: `ls /Applications/draw.io.app/Contents/MacOS/draw.io ~/Applications/draw.io.app/Contents/MacOS/draw.io 2>/dev/null | head -1`
   - Windows: `where.exe draw.io`, then `C:\Program Files\draw.io\draw.io.exe`, then
     `%LOCALAPPDATA%\Programs\draw.io\draw.io.exe`
2. **Draw.**
   - App found: write the chart as Mermaid to a `.mmd` file in the system temp folder, then
     `"<app>" -x -f xml -o docs/diagrams/<name>.drawio <temp>/<name>.mmd`.
     Done when the `.drawio` file exists and is not empty.
   - No app: write the draw.io XML yourself (last part of this file). Say once that the free draw.io
     desktop app gives a neater layout. Installing it is the engineer's call.
3. **Hand over.** Open the file (`open <file>` on Mac, `start "" <file>` on Windows) and tell the engineer the path.
4. **Changes later.** If the engineer may have moved boxes by hand in draw.io, drawing it again loses their layout:
   ask first. A changed label alone: edit that `value="..."` in the file, nothing else.
5. **Picture, only when the engineer asks:** needs the app.
   `"<app>" -x -f png -e -b 10 -o docs/diagrams/<name>.drawio.png docs/diagrams/<name>.drawio`
6. The app stops with `GPU process isn't usable`: run the same command again with `--disable-gpu`.

## With the app: Mermaid

The first line picks the chart type. A wrong keyword gives an empty chart.

```
flowchart TD
  start([Alarm comes in]):::ends --> crit{Critical?}:::decision
  crit -->|Yes| ticket[Open a ticket]:::step
  crit -->|No| log[Write to the log]:::step
  ticket --> done([Done]):::ends
  log --> done

  classDef step fill:#EEF4FF,stroke:#9DB8F2,color:#1B1F24
  classDef ends fill:#E7F6EC,stroke:#8BCB9F,color:#1B1F24
  classDef decision fill:#FFF6E0,stroke:#E8C36A,color:#1B1F24
  linkStyle default stroke:#8A94A6
```

- Direction: `TD` top to bottom, `LR` left to right.
- Shapes: `[step]`, `([start or end])`, `{decision}`, `[(database)]`, `[/input or output/]`,
  `[[other process]]`.
- Arrows: `-->` normal, `-.->` dotted, `-->|word|` with a label.
- Group: `subgraph Name` ... `end`.
- Node names are plain words (`ticket`, `step_2`). Never `end`, `class` or `subgraph` as a name.
  The shown text goes in the brackets. Text with `:`, `-`, `(` or `)` goes in double quotes:
  `a["Step 1: check"]`.
- Line break in a label: `<br>`. Colours are hex.

Colours by role, the same colour for the same kind of box, four roles at most:

| Role | Fill / line |
|---|---|
| Step | `#EEF4FF` / `#9DB8F2` |
| Start, end, success | `#E7F6EC` / `#8BCB9F` |
| Decision | `#FFF6E0` / `#E8C36A` |
| Retry, waiting | `#FFF0E5` / `#F0B48A` |
| Error, cancel | `#FDECEC` / `#EBA3A3` |
| Data, storage | `#F3EEFF` / `#B9A6F0` |
| Other system | `#F2F4F7` / `#B8C0CC` |

Text `#1B1F24`, arrows `#8A94A6`.

A chart with 20 or more boxes, 3 or more decisions, an arrow that goes back to an earlier box, or
3 or more ends gets cramped. Put this at the very top, above `flowchart`:

```
---
config:
  layout: elk
---
```

Other chart types go the same way, with their own first line: `sequenceDiagram`, `stateDiagram-v2`,
`erDiagram`, `classDiagram`, `gantt`, `mindmap`. Not sure of the syntax: say so before drawing.

## Without the app: draw.io XML

Write the file yourself. No comments inside it. Every id is used once.

```xml
<mxGraphModel adaptiveColors="auto">
  <root>
    <mxCell id="0"/>
    <mxCell id="1" parent="0"/>
    <mxCell id="start" value="Alarm comes in" style="rounded=1;arcSize=50;whiteSpace=wrap;html=1;fillColor=#E7F6EC;strokeColor=#8BCB9F;fontColor=#1B1F24;" vertex="1" parent="1">
      <mxGeometry x="40" y="40" width="140" height="60" as="geometry"/>
    </mxCell>
    <mxCell id="crit" value="Critical?" style="rhombus;whiteSpace=wrap;html=1;fillColor=#FFF6E0;strokeColor=#E8C36A;fontColor=#1B1F24;" vertex="1" parent="1">
      <mxGeometry x="40" y="160" width="140" height="80" as="geometry"/>
    </mxCell>
    <mxCell id="e1" style="edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;strokeColor=#8A94A6;" edge="1" source="start" target="crit" parent="1">
      <mxGeometry relative="1" as="geometry"/>
    </mxCell>
    <mxCell id="e2" value="Yes" style="edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;strokeColor=#8A94A6;" edge="1" source="crit" target="ticket" parent="1">
      <mxGeometry relative="1" as="geometry"/>
    </mxCell>
    <mxCell id="ticket" value="Open a ticket" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#EEF4FF;strokeColor=#9DB8F2;fontColor=#1B1F24;" vertex="1" parent="1">
      <mxGeometry x="40" y="280" width="140" height="60" as="geometry"/>
    </mxCell>
  </root>
</mxGraphModel>
```

- Place boxes on a grid, one box per cell: `x = column * 180 + 40`, `y = row * 120 + 40`.
  Boxes 140 by 60, decisions 140 by 80.
- Shapes: `rounded=1` step, `rounded=1;arcSize=50` start or end, `rhombus` decision,
  `shape=cylinder3` database.
- Every arrow has the inner `<mxGeometry relative="1" as="geometry"/>` line. An arrow written as one
  self-closing tag does not show. Give arrows `source` and `target` only, no fixed points.
- `html=1` in every style. In a label write `&amp;`, `&lt;`, `&gt;`, `&quot;` for those signs, and
  `&lt;br&gt;` for a line break.
