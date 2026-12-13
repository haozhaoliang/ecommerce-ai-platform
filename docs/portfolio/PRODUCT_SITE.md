# Product portfolio / 产品作品集

[Public portfolio](https://haozhaoliang.github.io/ecommerce-ai-platform/) · [Chinese homepage](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/) · [Engineering evidence](../evaluation/DELIVERY.md) · [Figure ledger](../public/DIAGRAM_REVIEW.md)

This is a bilingual static presentation of the eight projects with Simplified Chinese at the root address. Local applications, databases and AI Providers run in the [documented environment](../deployment/LOCAL_DEVELOPMENT.md).

## Maintenance

- `site/project_story.json` supplies the same bilingual audiences, business scenarios, design rationale, demo steps and contribution summaries to the Pages site and project READMEs.
- `site/projects.json` contains bilingual cases, mechanism descriptions, figure selections, screenshot captions and verification boundaries.
- `site/artwork.py`, `site/support.py` and `site/gallery.py` build the responsive bilingual artwork. Project 01 has separate indexing, rank-fusion and retrieval examples. Projects 02–08 pair an overview with two source-traced technical walk-throughs.
- `site/project_diagrams.json` and `site/platform_diagrams.json` define localized stack roles, titles, Mermaid sources, layouts and numbered content cards. `flow` draws arrows in the authored order. `list` groups roles or alternatives without implying sequential execution.
- The 44 checked-in source-ledger SVGs retain all original Mermaid sources and execution relationships. The [figure ledger](../public/DIAGRAM_REVIEW.md) traces each graph to reviewed implementation.
- Runtime images are copied from the [reviewed screenshot gallery](../screenshots/README.md). Captions state what each clip or screenshot demonstrates. Only selected public assets are copied into the Pages artifact.
- Local and hosted validation checks image loading, topic links, language navigation, mobile scroll width and the zoom viewer.

Run from the repository root:

```bash
python3 -B docs/portfolio/site/build.py --refresh --output output/pages/ecommerce-ai-platform
python3 -m http.server 8080 --bind 127.0.0.1 --directory output/pages
```

Open [the local homepage](http://127.0.0.1:8080/ecommerce-ai-platform/). To construct the site without refreshing tracked images or Markdown excerpts, omit `--refresh`. The standard-library builder requires Python 3.8 or later. Python Playwright with Chromium is needed only for visual acceptance.

```bash
python3 -B docs/portfolio/site/browser_check.py --directory output/pages --evidence output/playwright/portfolio
```

GitHub Actions deploys the generated static artifact from `main`. Project URLs use the repository path and language subdirectory. Both languages share fact data, the artwork renderer and the historical source record.

About the developer and the per-project contribution record are available in [English](https://haozhaoliang.github.io/ecommerce-ai-platform/en/about/) and [中文](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/about/).
