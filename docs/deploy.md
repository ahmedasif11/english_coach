# Hosted deployment runbook

> **Status:** Approved v1 (T-058) **Summary:** Fresh Linux VM steps for the `hosted` Compose stack: Docker, secrets, TLS, migrate/ready, backup/restore, and key rotation.

This runbook assumes a single VM running the stack defined in `deploy/compose.yaml` (project `english-coach-hosted`). Personal data stays on the operator’s disks and object storage; the application image does not enable disk encryption.

## 1. Prerequisites

- Linux VM with root or sudo (Debian/Ubuntu examples below).
- DNS name pointing at the VM if you serve public HTTPS (optional for loopback-only smoke).
- Outbound access only where your chosen **hosted** providers require it (D-14); the stack itself binds API, Caddy, Postgres, and MinIO on loopback unless you change Caddy for public TLS.

## 2. Install Docker

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo tee /etc/apt/keyrings/docker.asc >/dev/null
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker "$USER"
```

Log out and back in so `docker` runs without sudo.

## 3. Clone and secrets

```bash
git clone <your-repo-url> english_coach
cd english_coach
cp deploy/env.example deploy/env
chmod 600 deploy/env
```

Edit `deploy/env` and replace every placeholder with production values:

| Variable | Purpose |
|----------|---------|
| `POSTGRES_*` | Postgres superuser (used only by migrate and by `scripts/backup` pg_dump) |
| `ENGLISH_COACH_APP_DB_*` | Non-superuser role for API and worker |
| `ENGLISH_COACH_MIGRATE_DATABASE_URL` | Superuser URL on `127.0.0.1:5434` |
| `ENGLISH_COACH_DATABASE_URL` | App-role URL on `127.0.0.1:5434` |
| `ENGLISH_COACH_AUTH_SECRET` | HMAC signing for session tokens |
| `ENGLISH_COACH_GOOGLE_CLIENT_ID` | Google sign-in audience |
| Blob and MinIO keys | Object storage |
| `ENGLISH_COACH_BACKUP_PASSPHRASE` | AES-256-CBC backup encryption |

Never commit `deploy/env` or backup files. Use strong random secrets (not `smoke-*` prefixes).

**Disk encryption at rest** is the operator’s responsibility: encrypt the VM volume or cloud disk that holds Docker volumes (`postgres_data`, `minio_data`, `app_data`) and backup files. The container image does not configure LUKS or cloud KMS.

## 4. First start (migrate, then ready)

From the repository root:

```bash
export DOCKER_CONTEXT=default   # if the desktop socket is missing
docker compose -p english-coach-hosted --env-file deploy/env -f deploy/compose.yaml up -d --build
```

Postgres runs init scripts in `deploy/initdb/` only on an **empty** data volume. That creates the `english_coach_app` login role (name from `ENGLISH_COACH_APP_DB_USER`).

The **migrate** one-shot container must exit 0 before API and worker start. Check:

```bash
docker logs english-coach-hosted-migrate
curl -fsS -H 'Host: 127.0.0.1:8765' http://127.0.0.1:8765/api/v1/health/ready
```

Ready should report `"ready":true` when Postgres, config, and dependencies are up.

Default loopback HTTPS for smoke and local checks: `https://127.0.0.1:8443` (Caddy `tls internal`, self-signed).

## 5. Public TLS on port 443

For production, terminate TLS on the public hostname instead of `127.0.0.1:8443` with an internal certificate.

1. Point DNS at the VM.
2. Edit `deploy/Caddyfile`. Replace the site block with your hostname, for example:

```caddyfile
your.example.com {
	tls your@example.com
	reverse_proxy 127.0.0.1:8765 {
		header_up Host 127.0.0.1:8765
	}
}
```

Caddy obtains a public certificate (Let’s Encrypt) when ports **80** and **443** are reachable from the internet. Keep `ENGLISH_COACH_HOST=127.0.0.1` and `ENGLISH_COACH_PORT=8765` so the API stays loopback-bound; only Caddy faces the network.

3. Remove or adjust `auto_https disable_redirects` if you want HTTP→HTTPS redirects on the public site.
4. Reload: `docker compose -p english-coach-hosted --env-file deploy/env -f deploy/compose.yaml restart caddy`
5. Set `ENGLISH_COACH_CORS_ORIGINS` to your web client origin(s).

Clients should call `https://your.example.com/...` only; database and MinIO remain on `127.0.0.1`.

## 6. Backup

With the stack running and Postgres on `127.0.0.1:5434`:

```bash
export ENGLISH_COACH_BACKUP_PASSPHRASE='…'   # or set in deploy/env
export ENGLISH_COACH_DEPLOY_ENV="$PWD/deploy/env"
./scripts/backup /var/backups/english-coach-$(date +%F).dump.enc
```

The script refuses paths inside the git checkout. It does not connect to the dev database on port 5433.

Decrypt to stdout (for inspection or restore prep):

```bash
./scripts/backup --decrypt /var/backups/english-coach-2026-12-08.dump.enc | less
```

Schedule this with cron or your volume snapshot tool; store ciphertext offline.

## 7. Restore

1. Stop API and worker (leave Postgres up or restore into a maintenance window):

   ```bash
   docker compose -p english-coach-hosted --env-file deploy/env -f deploy/compose.yaml stop api worker
   ```

2. Decrypt and load (superuser; adjust paths):

   ```bash
   export PGPASSWORD='…'   # POSTGRES_PASSWORD from deploy/env
   ./scripts/backup --decrypt /var/backups/your.dump.enc | psql -h 127.0.0.1 -p 5434 -U coach -d english_coach
   ```

   For a full replace, drop and recreate the database first (`dropdb`/`createdb` as superuser), then pipe the SQL.

3. Start API and worker again:

   ```bash
   docker compose -p english-coach-hosted --env-file deploy/env -f deploy/compose.yaml up -d api worker
   ```

Re-run migrate only if you restored an older dump without current Alembic revision; otherwise skip migrate on a complete restore.

## 8. Secret rotation

### `ENGLISH_COACH_AUTH_SECRET`

1. Set a new value in `deploy/env`.
2. Restart API and worker:

   ```bash
   docker compose -p english-coach-hosted --env-file deploy/env -f deploy/compose.yaml restart api worker
   ```

All issued refresh tokens remain in the database but **existing access tokens** expire within their TTL (~15 minutes). Users sign in again after refresh fails.

### Blob keys (`ENGLISH_COACH_BLOB_*` / MinIO)

1. Create new MinIO credentials (or cloud keys) and update `deploy/env` for both MinIO root and app blob variables.
2. Restart API and worker so presigned URLs use the new signing identity.
3. Migrate stored objects if you changed vendors; same-bucket key rotation may require re-upload depending on provider policy.

No database migration is required for auth or blob rotation.

## 9. Smoke check

After changes:

```bash
bash scripts/compose_smoke
```

Uses `deploy/env.example` in a temp file, not your production `deploy/env`.

## 10. CI image build

Pull requests and `master` builds run `docker build -f deploy/Dockerfile .` in GitHub Actions (`.github/workflows/image.yml`). The workflow does not push images or run Compose.