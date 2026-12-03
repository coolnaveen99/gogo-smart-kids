#!/usr/bin/env bash
# Daily 3D Short runner. Invoked at 02:00 IST by the box timer.
set -euo pipefail
REPO=/workspace/repos/gogo-smart-kids
LOG=/home/box/logs/gogo-daily3d.log
mkdir -p /home/box/logs
cd "$REPO"
# Do not print secrets. Load names only; Python reads files itself.
if [[ -d "$REPO/.venv" ]]; then
  PY="$REPO/.venv/bin/python"
else
  PY=python3
fi
{
  echo "===== $(date -u +'%Y-%m-%d %H:%M:%S UTC') daily3d start ====="
  "$PY" -m pipeline.daily3d --skip-browser "$@"
  echo "===== $(date -u +'%Y-%m-%d %H:%M:%S UTC') daily3d exit $? ====="
} >> "$LOG" 2>&1
