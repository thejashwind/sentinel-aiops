# SENTINEL

**SENTINEL** is an AI-powered autonomous operations system. Its goal is to monitor services, detect anomalies, plan and execute recovery actions, verify that systems are healthy again, and log every incident for review.

> **Current Stage: Step 1 — Project Skeleton**
> This repository currently contains the clean folder structure and a minimal runnable FastAPI + Frontend skeleton. Core engine features will be built step by step.

---

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn
- **Frontend:** HTML, CSS, JavaScript
- **Database:** SQLite
- **Containerization:** Docker

---

## Project Structure

```text
sentinel/
├── frontend/                   # 1. Frontend dashboard (HTML, CSS, JS)
│   ├── index.html              # Main dashboard page
│   ├── styles.css              # Dashboard styling
│   └── app.js                  # Calls backend APIs and updates UI
│
├── backend/                    # 2. Backend APIs (FastAPI)
│   ├── __init__.py
│   ├── main.py                 # FastAPI app entry point & static file serving
│   └── routes.py               # API endpoints (currently /api/health)
│
├── monitoring_engine/          # 3. Monitoring engine
│   ├── __init__.py
│   └── monitor.py              # Collects system & service health metrics (stub)
│
├── anomaly_detection_engine/   # 4. Anomaly detection engine
│   ├── __init__.py
│   └── detector.py             # Analyzes metrics to spot anomalies (stub)
│
├── ai_recovery_engine/         # 5. AI recovery engine
│   ├── __init__.py
│   └── planner.py              # Decides safe recovery actions using AI (stub)
│
├── recovery_executor/          # 6. Recovery executor
│   ├── __init__.py
│   └── executor.py             # Runs approved recovery actions (stub)
│
├── verification_engine/        # 7. Verification engine
│   ├── __init__.py
│   └── verifier.py             # Confirms recovery fixed the problem (stub)
│
├── incident_history/           # 8. Incident history
│   ├── __init__.py
│   └── database.py             # Stores incidents & actions in SQLite (stub)
│
├── Dockerfile                  # Instructions to package SENTINEL in Docker
├── docker-compose.yml          # Easy command to run the container
├── requirements.txt            # Python packages needed
├── .dockerignore               # Files excluded from Docker image
├── .gitignore                  # Files excluded from Git
└── README.md                   # This guide
```

---

## How the 8 Modules Fit Together

When fully built, SENTINEL will operate as an autonomous loop:

```text
[3. Monitoring Engine] ──▶ [4. Anomaly Detection] ──▶ [5. AI Recovery Engine]
         ▲                                                      │
         │                                                      ▼
[7. Verification Engine] ◀─────────────────────────── [6. Recovery Executor]
         │
         ▼
[8. Incident History (SQLite)] ◀──▶ [2. Backend APIs (FastAPI)] ◀──▶ [1. Frontend Dashboard]
```

1. **Frontend dashboard (`frontend/`)** — Visual control panel in your browser showing system health, active incidents, and recovery logs.
2. **Backend APIs (`backend/`)** — FastAPI server that connects the dashboard to all internal engines and exposes REST endpoints.
3. **Monitoring engine (`monitoring_engine/`)** — Periodically collects metrics (such as CPU, memory, latency, and service status).
4. **Anomaly detection engine (`anomaly_detection_engine/`)** — Inspects incoming metrics to flag unusual spikes, drops, or failures.
5. **AI recovery engine (`ai_recovery_engine/`)** — Analyzes the anomaly context and proposes a safe remediation plan.
6. **Recovery executor (`recovery_executor/`)** — Carries out the chosen recovery action (for example, restarting a service or clearing cache).
7. **Verification engine (`verification_engine/`)** — Re-checks metrics after recovery to confirm the issue is truly resolved.
8. **Incident history (`incident_history/`)** — Persists every detected incident, AI decision, action taken, and verification outcome in SQLite.

---

## How to Run the Project (Step 1)

### Option 1: Run Locally with Python

1. **Open a terminal** in the `sentinel/` project folder.

2. **Create and activate a virtual environment** (recommended):
   - **Windows (PowerShell):**
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   - **macOS / Linux:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Start the FastAPI server:**
   ```bash
   uvicorn backend.main:app --reload
   ```

5. **Open SENTINEL in your browser:**
   - Dashboard: [http://127.0.0.1:8000](http://127.0.0.1:8000)
   - Interactive API Docs (Swagger UI): [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
   - Health Check JSON: [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health)

Press `Ctrl + C` in the terminal to stop the server.

---

### Option 2: Run with Docker / Cloud Deployment

Make sure Docker and Docker Compose are installed, copy `.env.example` to `.env`, and run inside `sentinel/`:

```bash
docker compose up -d --build
```

For full cloud VM setup, HTTPS reverse proxy (`deploy/Caddyfile`), operator authentication (`SENTINEL_API_KEY`), and isolated Docker socket proxy instructions, see [DEPLOYMENT.md](DEPLOYMENT.md).

---

## Step-by-Step Build Roadmap (All Core Modules Active)

- **Step 1 (Done):** Project structure, FastAPI entry point, and Docker setup.
- **Step 2 (Done):** Automatic background `monitoring_engine/` + `anomaly_detection_engine/`.
- **Step 3 (Done):** Hybrid `ai_recovery_engine/` (deterministic rules + optional AI API + authorized action whitelist).
- **Step 4 (Done):** Allowlisted `recovery_executor/` with Docker container restart, cooldowns, max retries, and human approvals.
- **Step 5 (Done):** `verification_engine/` + SQLite `incident_history/` (Incident Memory, similarity search, and full timelines).
- **Step 6 (Done):** Live 7-section Operations Command Center dashboard with Chaos Lab and cloud deployment configuration.
