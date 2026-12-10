#!/bin/bash
# Double-click on a Mac (or run in Terminal) to start Ledgerline.
# The first run sets up a private Python environment in .venv next to this file.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Setting up (first run only)..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet cryptography starlette uvicorn jinja2 lxml pypdf
fi
# Parts added after a first setup: install whatever is missing.
.venv/bin/python -c "import pypdf" 2>/dev/null || .venv/bin/python -m pip install --quiet pypdf
( sleep 2; open "http://127.0.0.1:8765" 2>/dev/null || true ) &
exec .venv/bin/python -m ledgerline.app "$@"
