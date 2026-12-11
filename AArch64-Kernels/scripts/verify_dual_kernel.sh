#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONTRACT="$ROOT/contracts/dual-kernel-contract.json"
CROSS="${CROSS:-aarch64-linux-gnu-}"
QEMU="${QEMU:-qemu-system-aarch64}"
READELF="${READELF:-${CROSS}readelf}"

if ! command -v "$READELF" >/dev/null 2>&1; then
  READELF="readelf"
fi

echo "==> [1/4] Validating dual-kernel contract manifest"
test -f "$CONTRACT"
jq -e '.schema_version == 1 and .boot_abi_version == 1 and (.kernels | length) == 2' "$CONTRACT" >/dev/null
ABI_HEADER="$ROOT/$(jq -r '.abi_header' "$CONTRACT")"
test -f "$ABI_HEADER"

echo "==> [2/4] Building both maintained kernels (COXVBN + OpenKernel)"
make -C "$ROOT" CROSS="$CROSS" all

echo "==> [3/4] Verifying AArch64 ELF headers and boot artifacts"
EXPECTED_MACHINE="$(jq -r '.platform.elf_machine' "$CONTRACT")"
for row in $(jq -r '.kernels[] | @base64' "$CONTRACT"); do
  _jq() { printf '%s' "$row" | base64 -d | jq -r "$1"; }
  kid="$(_jq '.id')"
  elf="$ROOT/$(_jq '.elf_artifact')"
  boot="$ROOT/$(_jq '.boot_artifact')"
  test -s "$elf"
  test -s "$boot"
  hdr="$("$READELF" -h "$elf")"
  echo "$hdr" | grep -q "Machine:.*${EXPECTED_MACHINE}"
  echo "  [OK] $kid: ELF=$elf ($(wc -c < "$elf") B), boot=$boot ($(wc -c < "$boot") B)"
done

echo "==> [4/4] Running dual-kernel QEMU boot & self-test contract checks"
make -C "$ROOT" CROSS="$CROSS" QEMU="$QEMU" test

MACHINE="$(jq -r '.platform.machine' "$CONTRACT")"
CPU="$(jq -r '.platform.cpu' "$CONTRACT")"
OK_BOOT="$ROOT/$(jq -r '.kernels[] | select(.id=="openkernel") | .boot_artifact' "$CONTRACT")"
OK_LOG="$(mktemp)"
trap 'rm -f "$OK_LOG"' EXIT

timeout 15 "$QEMU" -M "$MACHINE" -cpu "$CPU" -display none -monitor none \
  -serial "file:$OK_LOG" -kernel "$OK_BOOT" || true
cat "$OK_LOG"

while IFS= read -r marker; do
  [[ -z "$marker" ]] && continue
  grep -Fq "$marker" "$OK_LOG" || {
    echo "FAIL: OpenKernel serial output missing contract marker: $marker" >&2
    exit 1
  }
  echo "  [OK] OpenKernel marker: $marker"
done < <(jq -r '.kernels[] | select(.id=="openkernel") | .required_serial_markers[]' "$CONTRACT")

echo "==> Dual-kernel contract verification PASSED (COXVBN + OpenKernel)"
