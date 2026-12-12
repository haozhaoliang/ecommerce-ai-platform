# E-Commerce AI Platform

[中文说明](README_CN.md) · [v0.1.0 release notes](RELEASE_NOTES.md)

Eight e-commerce AI modules share a product catalog, role-based access and a publishing workflow. Products group sellable SKUs. Customer service uses published, versioned knowledge for explanations and the business API for live prices and inventory. Generated content and clips enter an asset review workflow before they can become trusted knowledge.

## Architecture

```mermaid
flowchart LR
    P["Portal"] --> UI["Module interfaces 01–08"]
    UI --> CS["01 Customer service"]
    UI --> G["02 Content and 03 clipping"]
    UI --> S["04 Data, 05 Assets and 06 Assessment"]
    UI --> M["07 MCP gateway"]
    UI --> T["08 Offline training tools"]
    S --> B["Shared business API and role checks"]
    G --> B
    B --> DB[("PostgreSQL + pgvector")]
    B --> FS[("Media storage")]
    B -->|Published snapshot| CS
    CS -->|Live price and stock| B
```

| Module | What it does | Default UI port |
| --- | --- | --- |
| 01 Customer service | Answers product questions with citations and looks up current prices and inventory | 8000 |
| 02 Content Agent | Drafts e-commerce copy and delivers generated assets for review | 3002 |
| 03 Live Clipping Agent | Transcribes media, proposes time ranges and exports or delivers clips | 3003 |
| 04 Data platform | Reviews and publishes SKU-linked knowledge as versioned snapshots | 3004 |
| 05 Asset center | Receives content and clips, manages media and routes approved material to knowledge review | 3005 |
| 06 Sales assessment | Drafts questions from approved material and exposes a reviewer preview before approval | 3006 |
| 07 MCP and Agent platform | Provides a project-scoped gateway for model, retrieval, memory and prompt services | 3007 |
| 08 Training and fine-tuning | Provides dataset preparation, evaluation utilities and a LoRA reference pipeline | 3008 |

The standard portal uses port 3000. See the [data contracts](docs/public/DATA_MODEL.md) and [role matrix](docs/security/RBAC_PERMISSION_MATRIX.md).

### 02 → 05 → 04 → 01

```mermaid
flowchart LR
    C["02 Generate and deliver content for a SKU"] --> A["05 Review the asset and send it to 04"]
    A --> K["04 Review knowledge text and publish a version"]
    K --> S["01 Read the snapshot and cite the knowledge ID and version"]
```

### 03 → 05 → 04 → 01

```mermaid
flowchart LR
    C["03 Export a clip and deliver its MP4 for a SKU"] --> A["05 Check the media and send it to 04"]
    A --> K["04 Add usable knowledge text, review and publish"]
    K --> S["01 Read the snapshot and cite the knowledge ID and version"]
```

## Quickstart

Install Python 3.11, uv, Node.js 22.12+ with npm, and PostgreSQL command-line tools with pgvector available for that PostgreSQL installation. From the repository root:

```bash
(cd shared/ai-sale-suite/backend && uv sync --locked --python 3.11)
(cd 01-ai-customer-service/customer-service && uv sync --locked --python 3.11)
(cd 03-live-clipping-agent/backend && uv sync --locked --extra demo --python 3.11)
for project in 03-live-clipping-agent 04-data-platform 05-ai-asset-center 06-sales-assessment; do
  (cd "$project/frontend" && npm ci) || break
done
bash scripts/interview_demo.sh --check
bash scripts/interview_demo.sh
```

Open the URL printed in the terminal and use the temporary credentials it prints. Press Ctrl+C to stop the demo. Synthetic data and logs stay under `.runtime/browser-demo/`. If the launcher cannot find `initdb` and `pg_ctl` through `pg_config`, set `INTERVIEW_PG_BIN` to the PostgreSQL binaries directory.

The guided demo starts 01, 03, 04, 05 and 06 with new local data stores. 03 begins with a completed task and a silent synthetic MP4. 01 uses a deterministic answer drawn from published demo text, and 06 uses a question template. Independently configured real providers perform transcription, generation and retrieval inference and may charge for calls. Personal accounts and provider keys are unnecessary for the guided demo. See [local configuration](docs/deployment/LOCAL_DEVELOPMENT.md) for other entry points.

## Verified scope

| Evidence | Result |
| --- | --- |
| Browser run before release packaging, from a clean source archive with dependencies already available | 7 checks passed, including 03 delivery and receipt hash, 05 media download and review, 04 knowledge publication, 01 ID/version citation, 06 draft preview and denial of reviewer-only preview to the sales role |
| Targeted regression before packaging | 19 customer-service tests passed; TypeScript checks passed for the four demo frontends |
| Earlier real-provider runs with synthetic data | Selected 01 grounded answer, 02 text generation and delivery, 03 historical transcription and export, 06 one-question draft, and separate embedding/rerank checks |
| Public snapshot preparation | Static checks and local review. Prior business checks were reused. Third-party model requests during preparation: 0. |

## Screenshots

01 customer workspace showing the published-knowledge citation in the offline browser run.

![Customer-service answer and published-knowledge citation](docs/screenshots/offline-citation.png)

03 delivery receipt from a previous local run with a synthetic video and SKU.

![Clip delivery receipt with synthetic SKU](docs/screenshots/clip-delivery.png)

## Known limitations

The one-command demo covers five modules. 02 and 07 need separate setup, and 08 is an offline toolkit. The last recorded real ASR attempt was rejected by the provider with `Arrearage`. Real image generation and cloud RTC are outside the verified demo scope. Full GPU training, production-scale load and multi-host deployment have not been validated. The public repository has no GitHub Actions workflow.

## Licensing and source

The root [MIT license](LICENSE) applies to original platform contributions. See the [source and redistribution record](docs/SOURCE_MANIFEST.md) for reused code and the preserved RTC notice.
