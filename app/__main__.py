"""Run the API with privacy-preserving server defaults:  uv run python -m app

- Binds to 127.0.0.1 only (not reachable from other machines on the network).
- uvicorn's access log is disabled: it records client IP addresses, and the
  metadata-only audit log (app/audit.py) replaces it (D-013).
"""

from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Manuel AI PoC API locally.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="restart on code changes (development)")
    args = parser.parse_args()
    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, reload=args.reload, access_log=False)


if __name__ == "__main__":
    main()
