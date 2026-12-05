# SENTINEL — Cloud Virtual Machine Deployment Guide

This beginner-friendly guide walks you through deploying **SENTINEL** and **ShopEase** together on a cloud Virtual Machine (such as AWS EC2, DigitalOcean Droplet, Google Compute Engine, or Azure VM running Ubuntu 22.04 / 24.04).

---

## Architecture & Security Overview

When deployed with `docker-compose.yml`, three containers run together:

1. **`shopease` (`shopease-app`)** — The monitored demo e-commerce app on port `8001` (non-root `appuser`, persistent `/app/data` and `/app/logs` volumes, built-in `/health` check).
2. **`docker-proxy` (`sentinel-docker-proxy`)** — A tightly restricted Docker Socket Proxy (`tecnativa/docker-socket-proxy`) placed on an **internal-only Docker network (`sentinel-internal`)** with **zero public ports**. It permits **only** container restarts (`CONTAINERS=1`, `POST=1`, `ALLOW_RESTARTS=1`) while blocking shell `EXEC`, `IMAGES`, `VOLUMES`, and `NETWORKS`.
3. **`sentinel` (`sentinel-app`)** — The SENTINEL backend & dashboard on port `8000` (non-root `sentineluser`, single Uvicorn worker for safe SQLite + background monitoring, persistent `/app/data` and `/app/logs` volumes, operator key protection via `SENTINEL_API_KEY`).

> **Why Docker control & secrets are safe:**
> - `docker-proxy` has **no published ports** and lives on `internal: true` network `sentinel-internal`, so nobody on the internet can reach Docker control.
> - By default, `BIND_IP=127.0.0.1` keeps ports `8000` and `8001` bound to localhost so you can put an HTTPS reverse proxy (like Caddy or Nginx) in front of them.
> - Sensitive control routes (`/api/recovery/investigate`, `/api/executor/*`, `/api/verification/verify`, `/api/chaos/*`) require the `X-Sentinel-Key` header whenever `SENTINEL_API_KEY` is set.

---

## Step 1: Create a Cloud VM & Configure Firewall

1. Launch an **Ubuntu 22.04 LTS** or **24.04 LTS** VM (2 vCPU, 2 GB RAM is plenty).
2. In your cloud provider's firewall / Security Group, open **only**:
   - **Port `22` (SSH)** — restrict to your own IP address if possible.
   - **Port `80` (HTTP) & Port `443` (HTTPS)** — if using Caddy/Nginx with a domain name *(Recommended)*.
   - *(Or Port `8000` only if testing temporarily without HTTPS; **never** open port `2375`.)*

---

## Step 2: Install Docker & Docker Compose on the VM

SSH into your VM and run:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg

# Install Docker Engine and Docker Compose plugin from Docker's official repository
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker

# Verify installation
docker --version
docker compose version
```

---

## Step 3: Copy Both Projects to the VM

Place `sentinel/` and `shopease/` side by side inside a directory (for example `/opt/sentinel-stack/`):

```bash
sudo mkdir -p /opt/sentinel-stack
sudo chown -R $USER:$USER /opt/sentinel-stack
cd /opt/sentinel-stack

# Copy or git-clone your sentinel/ and shopease/ folders here so you have:
# /opt/sentinel-stack/sentinel/
# /opt/sentinel-stack/shopease/
```

---

## Step 4: Configure Environment Variables Securely

1. Move into `sentinel/` and copy `.env.example` to `.env`:
   ```bash
   cd /opt/sentinel-stack/sentinel
   cp .env.example .env
   ```

2. Generate a strong `SENTINEL_API_KEY`:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

3. Edit `.env` (`nano .env`):
   - Paste your generated value into `SENTINEL_API_KEY=...`
   - Optionally add `GEMINI_API_KEY=...` or `OPENAI_API_KEY=...`
   - Keep `ENABLE_DOCS=false` in production so `/docs` isn't exposed publicly
   - Keep `BIND_IP=127.0.0.1` if putting Caddy/Nginx in front (Step 6), **or** set `BIND_IP=0.0.0.0` only for a quick direct-port demo with your firewall restricted.

4. Lock down `.env` file permissions so only your user can read secrets:
   ```bash
   chmod 600 .env
   ```

---

## Step 5: Build & Start in Production Mode

Inside `/opt/sentinel-stack/sentinel`:

```bash
docker compose up -d --build
```

Check that all three containers are running and healthy:

```bash
docker compose ps
docker compose logs -f sentinel
```

Verify the health endpoints from inside the VM:

```bash
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8001/health
```

Expected response from SENTINEL:
`{"status":"ok","service":"SENTINEL","database":"connected","monitoring_running":true,"auth_enabled":true}`

---

## Step 6: Enable HTTPS with Caddy (Recommended)

Instead of exposing HTTP ports `8000`/`8001` directly to the internet, install **Caddy** on the VM for free automatic Let's Encrypt HTTPS:

```bash
sudo apt-get install -y caddy
sudo cp /opt/sentinel-stack/sentinel/deploy/Caddyfile /etc/caddy/Caddyfile
# Edit /etc/caddy/Caddyfile and replace sentinel.yourdomain.com / shopease.yourdomain.com
sudo nano /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Now open `https://sentinel.yourdomain.com` in your browser!
Click **Set Operator Key** in the top bar and paste your `SENTINEL_API_KEY` (stored only for your browser tab session).

---

## Step 7: Verify Cloud Monitoring & Container Recovery

1. Open the SENTINEL dashboard -> verify **Overview** shows `1` Healthy Service (`http://shopease:8001`).
2. In **Chaos Lab**, click **Activate** on **Application Unavailable**.
3. Wait ~5 seconds -> **Live Monitoring** detects `UNAVAILABLE` (`503`).
4. Click **Run Autonomous Cycle**:
   - **AI Investigation** selects `restart_application`.
   - **Recovery Executor** calls `http://docker-proxy:2375/containers/shopease-app/restart` over the internal Docker network, restarting the `shopease-app` container cleanly!
   - **Verification** confirms `/health` (`200`) and `/api/products` (`200`), and **Incident History** logs the full timeline to SQLite inside the persistent `sentinel_data` volume.

---

## Step 8: Operations, Logs, & Backups

- **View live logs:**
  ```bash
  docker compose logs -f sentinel shopease
  ```
- **Inspect rotating log files inside volumes:**
  ```bash
  docker compose exec sentinel ls -lh /app/logs /app/data
  ```
- **Back up SQLite data (`sentinel.db`):**
  ```bash
  docker compose cp sentinel:/app/data/sentinel.db ./sentinel-backup-$(date +%F).db
  ```
- **Stop or update:**
  ```bash
  docker compose down        # Keeps SQLite data & log volumes intact
  docker compose up -d --build
  ```

---

## Optional: Host Frontend on Free GitHub Pages (`sentinel-aiops`)

This repository includes `.github/workflows/deploy-pages.yml`, which publishes **only `./frontend`** (plain HTML, CSS, and JavaScript) to GitHub Pages—keeping your Python backend, `.env`, SQLite databases, and keys off GitHub Pages.

1. Push the `sentinel` codebase to a GitHub repository named `sentinel-aiops` on the `main` branch.
   - Verify `.gitignore` excludes `.env`, `*.db*`, `logs/`, and `data/` before pushing.
2. In GitHub: **Settings -> Pages -> Build and deployment -> Source**, select **GitHub Actions**.
3. After the workflow completes, open `https://<your-github-username>.github.io/sentinel-aiops/`.
4. On your deployed FastAPI backend (`.env`), allow your GitHub Pages origin in CORS:
   ```env
   CORS_ALLOWED_ORIGINS=https://<your-github-username>.github.io
   ```
   *(If your backend runs over HTTPS, restart it with `docker compose up -d`.)*
5. On the GitHub Pages dashboard, click **Set Backend URL** (or append `?api=https://sentinel.yourdomain.com`) and, if `SENTINEL_API_KEY` is enabled, click **Set Operator Key**.