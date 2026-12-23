#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -eq 0 ]]; then
  SUDO=""
else
  SUDO="sudo"
fi

echo "[DEAD-PING] Installing system requirements..."
$SUDO apt-get update
$SUDO apt-get install -y python3 toilet iproute2 iputils-ping iputils-arping avahi-utils

echo
echo "[DEAD-PING] Checking Python..."
python3 --version
echo "[DEAD-PING] Checking toilet..."
toilet --version 2>/dev/null || true
echo
echo "Setup complete. Start with: sudo python3 deadping.py"
