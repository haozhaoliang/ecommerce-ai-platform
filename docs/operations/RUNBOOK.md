# Local operations and handover / 运行与交付

[Setup](../deployment/LOCAL_DEVELOPMENT.md) · [Verification](../public/VERIFICATION.md) · [Security and roles](../security/RBAC_PERMISSION_MATRIX.md)

| Environment | Scope | Start and stop |
| --- | --- | --- |
| Demo | Fresh isolated databases, temporary credentials, 01/03/04/05/06 and a guide. Explicit offline configuration. | Run `bash scripts/interview_demo.sh --check`, then the launcher. Ctrl+C or SIGTERM stops the launcher and children. Browser smoke exits after cleanup. |
| Development | Independent module entry points and optional real providers. Existing production or personal databases are outside the demo path. | Use the per-module guides and stop only processes created for that run. |
| Staging | Proposed deployment checklist with separated media, credentials and database. Any external provider requires explicit budget. | No validated multi-host staging deployment is claimed. |
| Docker core | Compose profile `core` contains PostgreSQL/pgvector and the shared backend. | Validate with `docker compose --profile core config --quiet`, `up -d --build`, `ps` and `stop` in a disposable deployment. Other modules use their documented local paths. |

## Triage

- An HTTP health response establishes liveness. Check schema, the correct project identity and storage readiness before business tests.
- An old database may need the catalog and quiz migrations. Confirm the target and back up before upgrading. Review [migration files](../../infrastructure/postgres/migrations). The Compose bootstrap on a new volume enables pgvector, then the application creates its current tables. SQL upgrades for existing data run separately after baseline tables exist.
- A failed clip upload can reflect missing write-enabled storage or an unauthorized service identity. Check the 03 forwarding error and the shared API response with credentials redacted.
- An ASR `Arrearage` remains a provider failure. Use the synthetic prepared task for the offline demo.
- If KB content is withdrawn, verify the snapshot and the 01 citation. Prior positive results are not current evidence.
- Use the portal as a status index. 07 tool authorization uses a project API key. Health and tool results have different scopes.

## Backups and restoration

Back up the database and media separately. Test restoration into a disposable namespace with the same schema and storage configuration. Compare row/receipt counts, select several known media digests, and confirm withdrawal and quiz permission behavior before promoting a restored instance. Existing datasets exported by 08 can be checked with `python3 08-model-finetuning/verify_dataset.py <dataset-directory>`. Hash checks detect changes relative to a trusted manifest; they do not prove publisher identity.

These are handover procedures. Database restore, production incident response, Docker in this environment and cross-host failover need independent execution evidence.

The Compose CI job uses a disposable project, checks pgvector and representative baseline tables, and cleans up its own volumes. The ordinary local stop command preserves your volume. Use the test job cleanup only for disposable environments.
