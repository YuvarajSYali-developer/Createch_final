#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if [ ! -f ".venv/Scripts/python.exe" ] && [ ! -f ".venv/bin/python" ]; then
  python -m venv .venv
fi

if [ -f ".venv/Scripts/activate" ]; then
  source .venv/Scripts/activate
else
  source .venv/bin/activate
fi

pip install -r requirements.txt
python -m webbrowser http://127.0.0.1:8000/ >/dev/null 2>&1 || true
uvicorn backend.app:app --reload
