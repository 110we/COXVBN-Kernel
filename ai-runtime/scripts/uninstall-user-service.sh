#!/usr/bin/env bash
set -euo pipefail

UNIT_FILE="${HOME}/.config/systemd/user/coxvbn-ai-runtime.service"
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user disable --now coxvbn-ai-runtime.service 2>/dev/null || true
  systemctl --user daemon-reload
fi
rm -f "${UNIT_FILE}"
echo "Service unit removed. Project files, virtual environment, model files and configuration were kept."
