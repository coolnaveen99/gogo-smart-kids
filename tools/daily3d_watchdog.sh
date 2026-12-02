#!/usr/bin/env bash
# Waits until 02:00 Asia/Kolkata (IST) each day, then runs the daily 3D job.
# Used because this box has no cron package and no systemd-as-init.
set -euo pipefail
REPO=/workspace/repos/gogo-smart-kids
LOG=/home/box/logs/gogo-daily3d.log
LOCK=/home/box/logs/gogo-daily3d.lock
STAMP=/home/box/logs/gogo-daily3d.last_ist_date
mkdir -p /home/box/logs

exec 9>"$LOCK"
if ! flock -n 9; then
  echo "daily3d watchdog already running" >>"$LOG"
  exit 0
fi

next_epoch() {
  python3 - << 'PY'
from datetime import datetime, timedelta, timezone
IST = timezone(timedelta(hours=5, minutes=30))
now = datetime.now(timezone.utc).astimezone(IST)
target = now.replace(hour=2, minute=0, second=0, microsecond=0)
if now >= target:
    target += timedelta(days=1)
print(int(target.astimezone(timezone.utc).timestamp()), target.strftime("%Y-%m-%d %H:%M IST"))
PY
}

echo "[$(date -u +'%Y-%m-%d %H:%M:%S UTC')] watchdog start pid=$$" >>"$LOG"
while true; do
  read -r epoch when < <(next_epoch)
  echo "[$(date -u +'%Y-%m-%d %H:%M:%S UTC')] next run $when (epoch $epoch)" >>"$LOG"
  while true; do
    now=$(date -u +%s)
    remain=$((epoch - now))
    if (( remain <= 0 )); then
      break
    fi
    # Sleep in short slices so a restart can pick up quickly.
    slice=$(( remain > 60 ? 60 : remain ))
    sleep "$slice"
  done
  ist_date=$(TZ=Asia/Kolkata date +%F)
  if [[ -f "$STAMP" && $(cat "$STAMP") == "$ist_date" ]]; then
    echo "[$(date -u +'%Y-%m-%d %H:%M:%S UTC')] already ran on $ist_date IST, skip" >>"$LOG"
    sleep 90
    continue
  fi
  echo "[$(date -u +'%Y-%m-%d %H:%M:%S UTC')] launching daily3d for $ist_date IST" >>"$LOG"
  "$REPO/tools/run_daily3d.sh" || true
  echo "$ist_date" >"$STAMP"
  sleep 90
done
