#!/bin/bash
# One-time setup of a rented Ubuntu server that stages Chronicling America page images on Hugging Face.
# Run as root:  curl -fsSL https://raw.githubusercontent.com/captgouda24/Newspaper-scans/main/scripts/server/setup_downloader.sh | bash
# It asks for a Hugging Face WRITE token (typed, not shown), stores it only on this server (/etc/loc-download.env,
# readable by root only), and installs a service that runs the downloader in 6-hour rounds, restarts after a crash or
# reboot, and pulls the latest code from GitHub before each round. Re-running it is safe (it updates in place).
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
echo "== installing packages"
apt-get update -qq
apt-get install -y -qq git python3 python3-venv python3-pip libopenjp2-7 >/dev/null
id loc >/dev/null 2>&1 || useradd -m -s /bin/bash loc
R=/home/loc/newspaper-scans
if [ -d "$R/.git" ]; then sudo -u loc git -C "$R" pull -q --ff-only || true
else sudo -u loc git clone -q https://github.com/captgouda24/Newspaper-scans.git "$R"; fi
sudo -u loc git -C "$R" fetch -q origin queue-state:queue-state 2>/dev/null || true
sudo -u loc python3 -m venv /home/loc/venv
sudo -u loc /home/loc/venv/bin/pip install -q --upgrade pip pillow huggingface_hub requests
if [ ! -s /etc/loc-download.env ]; then
  echo
  echo "Paste your Hugging Face WRITE token (huggingface.co > Settings > Access Tokens), then press Enter."
  echo "Nothing appears while you paste; that is normal."
  read -rs T </dev/tty; echo
  [ -n "$T" ] || { echo "No token entered; run this script again."; exit 1; }
  umask 077; printf 'HF_TOKEN=%s\n' "$T" > /etc/loc-download.env; unset T
fi
chmod 600 /etc/loc-download.env
sudo -u loc mkdir -p /home/loc/.cache/huggingface   # token check below must not touch other users' files
set -a; . /etc/loc-download.env; set +a
if ! sudo -u loc env HF_TOKEN="$HF_TOKEN" /home/loc/venv/bin/python -c "
from huggingface_hub import HfApi; print('Hugging Face login OK as', HfApi().whoami()['name'])"; then
  echo "That token did not work. Delete /etc/loc-download.env and run this script again."; exit 1; fi
cat > /etc/systemd/system/loc-download.service <<UNIT
[Unit]
Description=Chronicling America page images to Hugging Face (Newspaper-scans)
After=network-online.target
Wants=network-online.target
[Service]
User=loc
WorkingDirectory=$R
EnvironmentFile=/etc/loc-download.env
ExecStart=/bin/bash $R/scripts/server/run_downloader.sh
Restart=always
RestartSec=120
KillSignal=SIGINT
TimeoutStopSec=600
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now loc-download.service
systemctl restart loc-download.service
echo
echo "== running. Useful commands:"
echo "   journalctl -u loc-download -f         # watch it live (Ctrl-C to stop watching)"
echo "   systemctl stop loc-download           # stop it"
echo "   systemctl start loc-download          # start it again"
