#!/usr/bin/env bash
# Install a systemd user timer for 02:00 IST. Falls back to a documented crontab line
# if systemd --user cannot be enabled.
set -euo pipefail
REPO=/workspace/repos/gogo-smart-kids
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$UNIT_DIR" /home/box/logs
cp "$REPO/tools/systemd/gogo-daily3d.service" "$UNIT_DIR/"
# Timer with explicit IST timezone. systemd v247+ supports timezone in OnCalendar.
cat > "$UNIT_DIR/gogo-daily3d.timer" << 'T'
[Unit]
Description=Run the GoGo daily 3D Short at 02:00 Asia/Kolkata (IST)

[Timer]
OnCalendar=*-*-* 02:00:00 Asia/Kolkata
AccuracySec=1m
Persistent=true
Unit=gogo-daily3d.service

[Install]
WantedBy=timers.target
T
# If OnCalendar timezone is rejected, use the UTC equivalent 20:30 UTC.
if ! systemd-analyze calendar '*-*-* 02:00:00 Asia/Kolkata' >/dev/null 2>&1; then
  cat > "$UNIT_DIR/gogo-daily3d.timer" << 'T'
[Unit]
Description=Run the GoGo daily 3D Short at 02:00 IST (20:30 UTC)

[Timer]
OnCalendar=*-*-* 20:30:00 UTC
AccuracySec=1m
Persistent=true
Unit=gogo-daily3d.service

[Install]
WantedBy=timers.target
T
fi
systemctl --user daemon-reload
systemctl --user enable --now gogo-daily3d.timer
systemctl --user list-timers --all | grep -i daily3d || true
# Linger so the timer fires when no interactive session is open.
if command -v loginctl >/dev/null && sudo -n loginctl enable-linger "$USER" 2>/dev/null; then
  echo "linger enabled for $USER"
else
  echo "NOTE: could not enable linger; the 02:00 IST timer may need a logged-in session or root unit."
fi
echo "Installed. Log: /home/box/logs/gogo-daily3d.log"
echo "Crontab equivalent (box clock is UTC):  30 20 * * * $REPO/tools/run_daily3d.sh"
echo "Crontab with CRON_TZ:  CRON_TZ=Asia/Kolkata  0 2 * * * $REPO/tools/run_daily3d.sh"
