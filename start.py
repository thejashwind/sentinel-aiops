"""Production startup script for SENTINEL.

Runs Uvicorn with a single worker process so the in-process monitoring loop
and SQLite database remain consistent without duplicate background tasks or
write-lock contention.
"""

import os

from dotenv import load_dotenv
import uvicorn

load_dotenv()


def main() -> None:
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    log_level = os.getenv("LOG_LEVEL", "info").strip().lower()
    forwarded_allow_ips = os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1")

    uvicorn.run(
        "backend.main:app",
        host=host,
        port=port,
        workers=1,
        log_level=log_level,
        proxy_headers=True,
        forwarded_allow_ips=forwarded_allow_ips,
    )


if __name__ == "__main__":
    main()
