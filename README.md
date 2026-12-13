# E-Commerce AI Platform

![E-Commerce AI Platform](docs/design/assets/platform.svg)

[简体中文](README_CN.md) · [Browse the portfolio](https://haozhaoliang.github.io/ecommerce-ai-platform/en/) · [About developer](https://haozhaoliang.github.io/ecommerce-ai-platform/en/about/) · [Latest release](https://github.com/haozhaoliang/ecommerce-ai-platform/releases/latest)

An engineering portfolio of eight e-commerce AI modules. Product content and livestream clips pass through asset review and knowledge publication. Support cites published versions and checks price or stock through the business API. Assessment drafts questions from approved knowledge and preserves human review.

## System architecture

![Platform workflow map](docs/portfolio/artwork/platform-en.svg)

The portal and shared identity connect the module entries. Publication and delivery have separate review gates. Module 07 provides MCP tooling. Module 08 prepares and evaluates datasets offline.

[Detailed architecture and source trace](docs/public/ARCHITECTURE.md) · [Diagram inventory](docs/public/DIAGRAM_REVIEW.md)

## Eight projects

| ID | Project | Primary responsibility | Showcase |
| --- | --- | --- | --- |
| 01 | [Grounded Commerce Support](docs/projects/01-grounded-commerce-support/README.md) | Cited knowledge and live SKU facts | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/01-grounded-commerce-support/) |
| 02 | [Content Operations Agent](docs/projects/02-content-operations-agent/README.md) | Editorial review and resumable generation | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/02-content-operations-agent/) |
| 03 | [Livestream Video Intelligence](docs/projects/03-livestream-clipping/README.md) | Timestamped plans and browser export | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/03-livestream-clipping/) |
| 04 | [Product Knowledge Governance](docs/projects/04-knowledge-governance/README.md) | Review, publish and withdraw knowledge | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/04-knowledge-governance/) |
| 05 | [Digital Asset Delivery](docs/projects/05-sku-asset-delivery/README.md) | SKU receipts and replay-safe intake | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/05-sku-asset-delivery/) |
| 06 | [AI Sales Assessment](docs/projects/06-sales-assessment/README.md) | Source-linked drafts and protected review | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/06-sales-assessment/) |
| 07 | [MCP Tool and Model Gateway](docs/projects/07-mcp-tool-gateway/README.md) | Project-scoped tools, retrieval and memory | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/07-mcp-tool-gateway/) |
| 08 | [SFT Data and Offline Evaluation](docs/projects/08-sft-data-and-evaluation/README.md) | Reviewed exports and integrity checks | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/08-sft-data-and-evaluation/) |

## Engineering evidence

- The isolated browser workflow exercises 03 media delivery, 05 review, 04 publication, 01 citations and 06 candidate permissions.
- The retrieval experiment evaluates 120 synthetic queries and eight configurations. The dataset fixture records manifest validation and offline prediction metrics.
- Hosted CI runs the locked offline contract checks, five frontend builds and the core Compose validation. Historical local runs and provider scope are documented separately.

[Workflow and screenshots](docs/screenshots/README.md) · [Synthetic retrieval metrics](docs/evaluation/RETRIEVAL.md) · [Verification scope](docs/public/VERIFICATION.md) · [CI](https://github.com/haozhaoliang/ecommerce-ai-platform/actions/workflows/verification.yml)

## Quickstart

1. **Browse online.** Open the public portfolio for diagrams and captured runtime results. Pages serves the static presentation.
2. **Run the five-module offline demo.** Clone the repository, install the locked dependencies in the setup guide, then run the checks and launcher below. It creates its own database, demo identities and synthetic media workflow. Stop with Ctrl+C.
3. **Configure the eight-module workspace.** Use the per-module startup and shared-service instructions for development. Configure only the Providers you intend to test.

```bash
git clone https://github.com/haozhaoliang/ecommerce-ai-platform.git
cd ecommerce-ai-platform
bash scripts/interview_demo.sh --check
bash scripts/interview_demo.sh
```

[Install, verify, stop and troubleshoot](docs/deployment/LOCAL_DEVELOPMENT.md) · [Operations runbook](docs/operations/RUNBOOK.md)

## License and source

MIT covers the repository’s eligible work. Recorded upstream components retain their accompanying license and attribution.

[MIT](LICENSE) · [Source manifest](docs/SOURCE_MANIFEST.md) · [Engineering contributions](docs/portfolio/CONTRIBUTIONS.md)
