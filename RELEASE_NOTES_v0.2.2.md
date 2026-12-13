# v0.2.2 — Professional visual design

This release updates the public portfolio for the E-Commerce AI Platform. It introduces a product banner, eight bilingual navigation cards and localized covers for all eight project READMEs. The platform and project pages retain their runtime screenshots, setup guidance, evidence and source acknowledgements.

- Redesigned 44 technical SVGs for flowcharts, sequence diagrams, state machines and data models. Each SVG links back to a reviewed Mermaid source through the figure ledger and records its source SHA-256.
- Added visual explanations of the 01 Agent tool loop, sequential dense and sparse retrieval, explicit SKU scope during query rewriting, and reciprocal rank fusion. The reranking display reports the existing 120-case synthetic retrieval experiment, including the lower top-three hit rate of the local overlap reranker.
- Added a design system, a pinned offline SVG renderer and an integrity check for figures, asset links and language variants.

[Design system](docs/design/DESIGN_SYSTEM.md) · [Figure ledger](docs/public/DIAGRAM_REVIEW.md) · [Browser evidence](docs/design/VISUAL_QA.md) · [Rebuild instructions](docs/design/DIAGRAM_GUIDELINES.md)

The browser review covers the English and Chinese platform and project READMEs in both color schemes at desktop and phone widths. Dense figures provide full-size SVG links and expandable Mermaid. Runtime code and Mermaid source files remain at the same revisions as v0.2.1. No external model calls were made for this release.
