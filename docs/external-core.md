# Tik with external Core

Use `compose.external.yaml` by itself in Coolify or Docker Compose 2.24+. It starts the product, migration job and workers on an existing network. It includes no database, broker, identity server, provider keys or demo data.

1. Attach Core, PostgreSQL, Valkey, Kafka and the required proxy and product services to the existing private network `resana-production`. Set `CORE_INTERNAL_URL` to Core's reachable origin and `CORE_PUBLIC_URL` to its public issuer. Omit trailing slashes.
2. Load `deploy/resana/product.yaml` into Core. Set `TIK_API_URL=http://tik-api:8000` and the matching public `TIK_WEB_URL` in Core. Provision the `tik` client secret. AI requests go through Core.
3. Provide a PostgreSQL migration role and a restricted runtime role with table and sequence grants, no superuser or RLS bypass. Use `postgresql+asyncpg://` DSNs, a dedicated Valkey database and the Core Kafka bootstrap address. Generate independent high-entropy secrets of at least 32 bytes each.
4. Route the web origin to `tik-web:3000`. Restrict API traffic to the internal network except for explicitly required public routes. Block public access to internal service endpoints. Verify `/readyz`, sign-in and an authenticated product action before enabling traffic.

Point the additional portal host at `tik-portal:3000` and set `TIK_PORTAL_URL` on Core and Tik. Compose supplies that same public address to the portal at build time and runtime so that the safety notice uses the deployed host. Rebuild the portal if its origin changes. Supply the issuer signing key as PEM. Configure licensed providers in `TIK_CHECKS_PROVIDERS` as a JSON array of HTTP adapters with id, kind, type, base_url and api_key. The checks worker disables sandbox providers.

## Private network

Every service, including migration jobs, explicitly joins `resana-production` and advertises its product-prefixed service name as a DNS alias. Coolify reads the network name before environment interpolation. Use a literal name in the deployment YAML. For another installation, supply a second Compose file named `network.override.yaml` with the following content and replace `another-private-network` with the existing network name.

```yaml
networks:
  resana-production:
    name: another-private-network
    external: true
```

Load it after `compose.external.yaml` with `docker compose -f compose.external.yaml -f network.override.yaml`. If the deployment accepts one file, merge the override before providing that file to Coolify. Check that the API and migration job resolve the database host on the selected network and that Core can resolve `tik-api` on port 8000.

## Required settings

`.env.example` lists every setting. In production the API and the webs do not start with a value from the development files, and the webs also need an https address. Before a release, read [backup, restore and rollback](runbooks/backup-restore-rollback.md).

Set these as deployment environment variables through a secret manager. Optional product flags can be provided via `TIK_EXTRA_ENV_FILE` to the API and every worker. Keep secrets outside the build context. See [configuration](configuration.md) for formats.

- `CORE_INTERNAL_URL`
- `CORE_PUBLIC_URL`
- `KAFKA_BOOTSTRAP`
- `TIK_CHECKS_PROVIDERS`
- `TIK_DATABASE_URL`
- `TIK_INTERNAL_TOKEN`
- `TIK_CREDENTIALS_BASE_URL`
- `TIK_ISSUER_HOST`
- `TIK_ISSUER_KEY_PEM`
- `TIK_MIGRATION_DATABASE_URL`
- `TIK_PLATFORM_CLIENT_SECRET`
- `TIK_PORTAL_SESSION_SECRET`
- `TIK_PORTAL_URL`
- `TIK_REDIS_URL`
- `TIK_SECRET_KEY`
- `TIK_WEB_SESSION_SECRET`
- `TIK_WEB_URL`

Database connections: the API opens at most `replicas x TIK_WEB_WORKERS x (TIK_DB_POOL_SIZE + TIK_DB_MAX_OVERFLOW)` (15 for one replica with the defaults), and each background service at most 10. Keep the sum over all products that share a PostgreSQL server below its `max_connections`, with room for migrations and backups. Prefer more replicas to more `TIK_WEB_WORKERS`: the metrics of `/metrics` belong to one process.

Validate the resolved file with `docker compose -f compose.external.yaml config --quiet`. Never print the fully interpolated configuration in logs.

## Prompt deployment

The Python runtime image includes 4 [prompt templates](../prompts/tik/) under `/opt/prompts/tik`. The API registers them with Core whenever HTTP mode and the token URL are configured. The optional product registration flag only controls the product manifest. Keep provider credentials, model routing, spend limits and masking in Core. The service uses its existing `core.ai:write` and `core.ai:use` grants.

## Review workflows in Copilot

Employers can compare verification packages on `/requests`. No request ID, candidate details or report contents are transferred.

External Compose sets `RESANA_COPILOT_URL` to the public Core URL followed by `/copilot`. Leave it unset for independent deployments. The workflow selector stays hidden without a configured endpoint and an active organization matching the session. Core rechecks membership and product permissions.

Choose `tik_packages` for this product or `offer_checks` to review Shafaf salary benchmarks and Tik verification packages in order. The optional `pipeline_insights` view covers 7, 30 or 90 days and requires Core model access for a summary. Opening the link prepares a review in a new tab. The user starts the workflow in Core.
