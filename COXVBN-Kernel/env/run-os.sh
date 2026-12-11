#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="interactive"

usage() {
  cat <<'EOF'
Usage: bash env/run-os.sh [option]

Options:
  --interactive   Build and boot COXVBN-OS in QEMU with stdio serial console (default)
  --test          Run full QEMU bare-metal boot + P0 + M4 verification
  --docker        Build and run COXVBN-OS inside the bundled Ubuntu 24.04 Docker environment
  -h, --help      Show this help
EOF
}

case "${1:-}" in
  ""|--interactive) MODE="interactive" ;;
  --test) MODE="test" ;;
  --docker) MODE="docker" ;;
  -h|--help) usage; exit 0 ;;
  *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
esac

if [[ "$MODE" == "docker" ]]; then
  if ! command -v docker >/dev/null 2>&1; then
    echo "[ERR] docker is not installed." >&2
    exit 1
  fi
  docker build -f "${REPO_ROOT}/env/Dockerfile" -t coxvbn-os:latest "${REPO_ROOT}"
  exec docker run --rm -it coxvbn-os:latest
fi

if ! command -v qemu-system-aarch64 >/dev/null 2>&1; then
  echo "[ERR] qemu-system-aarch64 not found. Run 'bash env/setup-env.sh' or use 'bash env/run-os.sh --docker'." >&2
  exit 1
fi

if [[ "$MODE" == "test" ]]; then
  make -C "${REPO_ROOT}" SHELL=bash kernel-test
  make -C "${REPO_ROOT}" SHELL=bash kernel-m4
  exit 0
fi

make -C "${REPO_ROOT}/kernel" SHELL=bash all build/disk.img
echo "[INFO] Booting COXVBN-OS in QEMU (Ctrl-A then X to exit)..."
exec make -C "${REPO_ROOT}/kernel" SHELL=bash run
