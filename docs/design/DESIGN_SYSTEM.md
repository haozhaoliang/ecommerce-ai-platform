# E-Commerce AI Platform · Visual design system

[Palette](COLOR_PALETTE.md) · [Diagram guidelines](DIAGRAM_GUIDELINES.md) · [Source review](../public/DIAGRAM_REVIEW.md) · [Visual acceptance](VISUAL_QA.md)

The portfolio uses a navy masthead, light technical canvas and one muted accent per role. The same masthead, rounded cards and arrow colors apply to platform topology, source-ledger diagrams and bilingual walk-throughs.

| Element | Visual rule |
| --- | --- |
| Product banner | A single brand mark, a product name and the operational focus. Project banners use the same structure with a project-specific line glyph. |
| Project card | Project number, both names, business value and three or four existing technical terms. Cards wrap individually at narrow widths. The bilingual text index provides linked names and technology stacks. |
| Diagram masthead | Project number and diagram family form the eyebrow. The source ledger uses an English technical title and Chinese subtitle. Editorial walk-throughs localize the explanatory text and retain technical identifiers. |
| Canvas | Source-ledger views preserve the drawing’s coordinate system. The walk-throughs use a separate single-column canvas on phones. |
| Type | Arial with installed Chinese system fallbacks. Use native SVG text with fit-checked titles and body labels. Technology responsibilities are also selectable HTML or Markdown. |
| Spacing | Tighten long node labels and rank spacing before increasing the viewport. Edge labels stay attached to the source-Mermaid arrows. |
| Corners and borders | Masthead frame 18 px, graph card 13 px, flow node 9 px and legend chips 7 px. Use subtle solid outlines and no shadows. |
| Process lines | Solid and dotted patterns stay as authored. Labels supply the meaning of an optional path, failure, read or callback. Direction markers retain their source semantics. |
| Examples and measurements | A separate panel carries algorithm examples or verified results. It has no edge into the runtime graph. |

Use [the product banner](assets/platform.svg), the [project card template](templates/PROJECT_CARD.md), and the [diagram template](templates/DIAGRAM_CARD.md) as entry points. Dashboard images are reviewed [runtime screenshots](../screenshots/README.md), separate from the illustrated brand glyphs.
