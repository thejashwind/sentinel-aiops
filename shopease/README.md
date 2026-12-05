# ShopEase — Demo E-Commerce Application

**ShopEase** is a small, beginner-friendly demo e-commerce application built with **Python**, **FastAPI**, **HTML**, **CSS**, and **SQLite**. It serves as the target application monitored by **SENTINEL**.

---

## Features

1. **Home Page (`/`):** Store overview and quick navigation.
2. **Product Listing (`/products`):** Displays sample products loaded from SQLite (`shopease.db`).
3. **Simulated Login (`/login`):** Simple HTML login form verified against a demo user (`demo@shopease.com` / `demo123`).
4. **Health Check (`/health`):** Returns application and database health status (`200` when healthy/degraded, `503` when unavailable or database is down).
5. **Application Metrics (`/metrics`):** Exposes request counts, error rate percentage, uptime, and average response time as JSON for SENTINEL.
6. **Error Logging (`/logs`):** Logs application errors to `logs/shopease.log` and exposes recent logs as JSON for SENTINEL.
7. **Failure Simulator (`/simulator`):** Lets you activate and deactivate each failure independently:
   - Application unavailable (`app_unavailable`)
   - High response time (`high_response_time`)
   - Database connection failure (`db_failure`)
   - Increased error rate (`increased_error_rate`)

---

## Project Structure

```text
shopease/
├── app/
│   ├── __init__.py     # Package marker
│   ├── main.py         # FastAPI app, startup DB init, and failure/metrics middleware
│   ├── routes.py       # Web pages and Sentinel endpoints (/health, /metrics, /logs)
│   ├── pages.py        # Simple HTML page templates
│   ├── database.py     # SQLite connection, schema setup, products, and demo user
│   ├── failures.py     # Controlled failure flags and activate/deactivate functions
│   ├── metrics.py      # Tracks requests, errors, uptime, and response latency
│   └── logger.py       # File + console + in-memory log handler for /logs
├── static/
│   └── styles.css      # Simple CSS styling for all ShopEase pages
├── logs/               # Auto-created folder storing shopease.log
├── requirements.txt    # Python dependencies
└── README.md           # This file
```

---

## How to Run ShopEase

Run ShopEase on port **8001** (so SENTINEL can run separately on port **8000**):

1. Open PowerShell inside `shopease/`:
   ```powershell
   cd C:\Users\user\.gemini\antigravity\scratch\shopease
   ```

2. *(Optional)* Create and activate a virtual environment, then install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Start the ShopEase server:
   ```powershell
   uvicorn app.main:app --reload --port 8001
   ```

4. Open in your browser:
   - **Store Home:** [http://127.0.0.1:8001](http://127.0.0.1:8001)
   - **Products:** [http://127.0.0.1:8001/products](http://127.0.0.1:8001/products)
   - **Simulated Login:** [http://127.0.0.1:8001/login](http://127.0.0.1:8001/login)
   - **Failure Simulator UI:** [http://127.0.0.1:8001/simulator](http://127.0.0.1:8001/simulator)
   - **Health Endpoint (for Sentinel):** [http://127.0.0.1:8001/health](http://127.0.0.1:8001/health)
   - **Metrics Endpoint (for Sentinel):** [http://127.0.0.1:8001/metrics](http://127.0.0.1:8001/metrics)
   - **Logs Endpoint (for Sentinel):** [http://127.0.0.1:8001/logs](http://127.0.0.1:8001/logs)
