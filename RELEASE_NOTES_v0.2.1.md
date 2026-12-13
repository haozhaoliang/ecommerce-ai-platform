# v0.2.1 — Source-traced architecture diagrams

This documentation release replaces the generic project diagrams with implementation-specific architecture, protocol, algorithm and state diagrams. Both languages of every project README directly show the technical architecture, an execution path and a separate mechanism.

- The 01 diagrams distinguish deterministic tool restrictions, model-selected planning, scope-before-rewrite, FAISS/BM25Plus/RRF, separate relevance scoring and finish-time evidence checks.
- The 02–08 diagrams connect the actual workflow nodes, APIs, storage boundaries, governance, authorization or dataset algorithms. The platform diagrams show the shared 04/05/06 runtime and realistic cross-project calls.
- Figure captions link to the relevant source and state optional paths and validation boundaries. The README embeds the rendered SVG directly. Native Mermaid remains available in an expandable section, with standalone source files.

The published v0.2.0 application behavior and tests are unchanged. No model providers were called. See [the figure review](https://github.com/haozhaoliang/ecommerce-ai-platform/blob/v0.2.1/docs/public/DIAGRAM_REVIEW.md) for figure-by-figure evidence.
