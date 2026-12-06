#!/usr/bin/env bash
set -euo pipefail

echo "=== COXVBN-OS Runtime Environment Check & Setup ==="

has_cmd() { command -v "$1" >/dev/null 2>&1; }

ARCH="$(uname -m)"
echo "[INFO] Host architecture: ${ARCH}"

check_tools() {
  local missing=()
  if ! has_cmd aarch64-linux-gnu-gcc && { [[ "$ARCH" != "aarch64" ]] || ! has_cmd gcc; }; then
    missing+=("aarch64-gcc")
  fi
  has_cmd make || missing+=("make")
  has_cmd python3 || missing+=("python3")
  has_cmd qemu-system-aarch64 || missing+=("qemu-system-aarch64")
  has_cmd mke2fs || missing+=("e2fsprogs(mke2fs)")

  if [[ ${#missing[@]} -eq 0 ]]; then
    echo "[OK] All required runtime tools are installed."
    return 0
  fi
  echo "[WARN] Missing tools: ${missing[*]}"
  return 1
}

if [[ "${1:-}" == "--check" ]]; then
  check_tools
  exit $?
fi

if check_tools; then
  exit 0
fi

if has_cmd apt-get; then
  echo "[INFO] Installing dependencies via apt-get..."
  sudo apt-get update -qq
  sudo apt-get install -y -qq build-essential gcc-aarch64-linux-gnu qemu-system-arm e2fsprogs python3
elif has_cmd pkg; then
  echo "[INFO] Installing dependencies via pkg (Android/Termux/AGY)..."
  pkg install gcc make python qemu-system-aarch64-headless e2fsprogs
elif has_cmd brew; then
  echo "[INFO] Installing dependencies via Homebrew..."
  brew install qemu e2fsprogs aarch64-elf-gcc
else
  echo "[ERR] Unsupported package manager. Please install QEMU (qemu-system-aarch64), GCC, Make, and e2fsprogs manually, or use env/Dockerfile." >&2
  exit 1
fi

check_tools
