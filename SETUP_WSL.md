# Running AGENT GUARD on WSL2 (Windows)

Notes from the build machine, where Docker Desktop was broken and all containers run
in the WSL2 Ubuntu distro instead.

## Why WSL

Docker Desktop's engine returned HTTP 500 on every API route. Running `dockerd`
natively inside WSL2 avoids it entirely, and containers still reach Windows over
`localhost` for ports they publish.

## Prerequisites

```bash
# inside WSL, as root
apt-get update
apt-get install -y docker.io python3-pip postgresql-client
systemctl enable --now docker
```

`docker compose` (plugin) may be unavailable through apt. Install the standalone
binary once:

```bash
curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
  -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose
```

Use `docker-compose` (hyphen) throughout — not `docker compose`.

## IPv6: the pull-stall fix

On this network `curl -6` hangs while `curl -4` works, so Go's dialer stalls on
registry pulls (`read tcp ...:443: connection timed out`). Disable IPv6 for the
distro, then restart Docker:

```bash
printf 'net.ipv6.conf.all.disable_ipv6 = 1\nnet.ipv6.conf.default.disable_ipv6 = 1\nnet.ipv6.conf.lo.disable_ipv6 = 1\n' \
  | tee /etc/sysctl.d/99-disable-ipv6.conf
sysctl --system
systemctl restart docker
```

Reduce parallel downloads so a single stalled layer doesn't block the rest:

```bash
printf '{"max-concurrent-downloads": 2}\n' | tee /etc/docker/daemon.json
systemctl restart docker
```

Retry scripts live in `scripts/`:

```bash
bash scripts/up_flagsmith.sh
bash scripts/up_evolution.sh
```

## Order of operations

```bash
bash scripts/up_flagsmith.sh        # http://localhost:8000
bash scripts/up_evolution.sh        # http://localhost:8080
```

Then, from Windows (or WSL — both have the deps):

```bash
python bootstrap_flagsmith.py       # fresh DB: admin, org, project, env → .env
python setup_flagsmith.py           # three flags, 50/50 multivariate
```

### Fresh-database admin user

Registration is disabled, so `createsuperuser` must run inside the container:

```bash
docker exec -e DJANGO_SUPERUSER_EMAIL=admin@agentguard.local \
  -e DJANGO_SUPERUSER_PASSWORD=agentguard-demo-2026 \
  flagsmith-flagsmith-1 python manage.py createsuperuser --noinput \
  --first_name Agent --last_name Guard --sign_up_type NO_INVITE
```

`bootstrap_flagsmith.py` accepts either `token` or `key` from `/auth/login/`.

## The WhatsApp bridge must run in WSL

Evolution's webhook target is `http://host.docker.internal:9000/webhook/evolution`.
Inside the container `host.docker.internal` is the **WSL host gateway**, not Windows,
so the FastAPI bridge listens inside WSL:

```bash
bash scripts/run_bridge.sh          # PORT=9000 by default
```

Verify from Windows:

```bash
curl http://localhost:9000/health
```

Evolution and Flagsmith both forward `localhost:8080` / `localhost:8000` to Windows.

## Evolution API notes

- Compose needs `extra_hosts: ["host.docker.internal:host-gateway"]` on the `api`
  service, otherwise `host.docker.internal` does not resolve.
- `POSTGRES_USERNAME` must be set in `.env` (the compose file uses it, not
  `POSTGRES_USER`); otherwise Postgres boots with a blank user while the API
  connects as `evolution`.
- Do not quote values in `.env`: `DATABASE_CONNECTION_URI='...'` passes the single
  quotes through compose and the Prisma migration logs `Database URL:` empty.
- The pairing QR is delivered as a `QRCODE_UPDATED` webhook, not in the
  `/instance/connect` response. `whatsapp_agent.py` decodes it to `qr.png`.
  A stale `connecting` instance never re-emits a QR, so `pair_whatsapp.py`
  deletes and recreates it.
