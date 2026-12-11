#!/bin/sh
# Lumi no Mac/Linux: prepara o ambiente na primeira vez e abre em http://localhost:8000
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
.venv/bin/python scripts/baixar_modelo.py
[ -f .env ] || cp .env.exemplo .env
echo "Lumi em http://localhost:8000 (Ctrl+C para desligar)"
exec .venv/bin/python -m uvicorn app.web:app --host 127.0.0.1 --port 8000
