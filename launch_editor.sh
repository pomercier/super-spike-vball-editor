#!/usr/bin/env bash
# Run from a normal user terminal on CachyOS, not a restricted agent sandbox.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
PYTHON="${PYTHON:-python3}"
if ! "$PYTHON" -c 'import flask, PIL, numpy' >/dev/null 2>&1; then
  printf '%s\n' 'Dépendances manquantes. Crée un venv puis installe web_editor/requirements.txt :'   'python3 -m venv .venv' 'source .venv/bin/activate' 'pip install -r web_editor/requirements.txt' './launch_editor.sh'
  exit 1
fi
PORT="${SPIKE_WEB_PORT:-8766}"
printf '\nSPIKE STUDIO — http://127.0.0.1:%s\nCtrl+C pour arrêter. ROM intacte.\n\n' "$PORT"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
exec "$PYTHON" web_editor/server.py
