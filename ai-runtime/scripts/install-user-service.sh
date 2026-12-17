#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
DATA_DIR="${HOME}/.local/share/coxvbn-ai-runtime"
CONFIG_DIR="${HOME}/.config/coxvbn"
UNIT_DIR="${HOME}/.config/systemd/user"
VENV_DIR="${DATA_DIR}/.venv"
ENV_FILE="${CONFIG_DIR}/ai-runtime.env"
UNIT_FILE="${UNIT_DIR}/coxvbn-ai-runtime.service"

if ! command -v systemctl >/dev/null 2>&1; then
  echo "systemd user services are unavailable on this system." >&2
  exit 1
fi

mkdir -p "${DATA_DIR}" "${CONFIG_DIR}" "${UNIT_DIR}"
python3 -m venv "${VENV_DIR}"
"${VENV_DIR}/bin/python" -m pip install --upgrade pip
"${VENV_DIR}/bin/pip" install "${PROJECT_DIR}"

if [[ ! -f "${ENV_FILE}" ]]; then
  cat > "${ENV_FILE}" <<'EOF'
# Set llama_cpp after installing a compatible llama-cpp-python build.
COXVBN_ENGINE=none
COXVBN_DEVICE_MODE=auto
COXVBN_N_CTX=4096
COXVBN_MAX_TOKENS=512
EOF
  chmod 600 "${ENV_FILE}"
fi

sed \
  -e "s|@INSTALL_DIR@|${PROJECT_DIR}|g" \
  -e "s|@VENV_DIR@|${VENV_DIR}|g" \
  -e "s|@ENV_FILE@|${ENV_FILE}|g" \
  "${PROJECT_DIR}/deploy/systemd/coxvbn-ai-runtime.service.in" > "${UNIT_FILE}"

systemctl --user daemon-reload
systemctl --user enable --now coxvbn-ai-runtime.service

echo "COXVBN AI Runtime user service installed and started."
echo "Status: systemctl --user status coxvbn-ai-runtime"
echo "Logs:   journalctl --user -u coxvbn-ai-runtime -f"
echo "Config: ${ENV_FILE}"
echo "The service binds to 127.0.0.1:11434; no web control panel is installed."
echo "To start it at boot without an interactive login, enable systemd lingering for this user."
