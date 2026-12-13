# Diagram maintenance / 图表维护

## Source and presentation

- Change execution relationships in a `.mmd` file only after reviewing the linked implementation. Keep the Markdown Mermaid fallback identical to its standalone source.
- Read the [figure-by-figure review](../public/DIAGRAM_REVIEW.md) before changing a technical label. Add descriptive metadata to [figures.json](components/figures.json).
- Use a rendered SVG as the visible asset. The expandable Mermaid and source links preserve readability and provenance. The SVG stores its Mermaid SHA-256 in `data-source-sha256`. Use the full-size SVG link on narrow screens for dense figures.
- Use SVG-native text, system fonts, a viewBox and explicit image dimensions. GitHub serves the resulting image without scripts or external CSS.
- Tailor layout to the graph type. Workflow cards and role colors suit flowcharts. Sequence diagrams use emphasized actor lanes, ER uses entity tables and labeled relationships, and state diagrams keep state names and transition guards.

## Rebuild

Run from the repository root with Python 3.11, the existing 01 development dependencies and compatible Chromium. Download the pinned Mermaid bundle separately and verify it before rendering.

```bash
curl --fail --silent --show-error https://cdn.jsdelivr.net/npm/mermaid@11.12.2/dist/mermaid.min.js -o /tmp/mermaid-11.12.2.min.js
shasum -a 256 /tmp/mermaid-11.12.2.min.js
# Expected d0830a6c05546e9edb8fe20a8f545f3e0dc7c4c3134d584bad9c13a99d7a71e0
01-ai-customer-service/customer-service/.venv/bin/python -B docs/design/render_visuals.py \
  --mermaid-js /tmp/mermaid-11.12.2.min.js --chromium /path/to/chromium
python3 docs/design/check_visuals.py
python3 scripts/check_public_docs.py
```

The renderer loads only a local Mermaid bundle and blocks browser network requests. It applies separate SVG styling and annotations after Mermaid lays out the graph. Brand SVGs can be rebuilt using `python3 docs/design/render_visuals.py --assets-only`. Recheck text bounds and label spacing when changing fonts or Chromium, since installed font metrics can shift layout.

For 01, the query example comes from [the explicit-scope test](../../tests/test_rag_explicit_scope.py). The RRF panel draws its bars from [the offline result file](../evaluation/retrieval-offline.json). These are fixtures and experimental results, not simulated product UI or real answer-accuracy claims.
