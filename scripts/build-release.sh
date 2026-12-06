#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:-${REPO_ROOT}/out}"
VERSION="${2:-1.0.0}"
BUNDLE_NAME="COXVBN-OS-${VERSION}-aarch64-bundle.tar.gz"

mkdir -p "$OUT_DIR"
make -C "$REPO_ROOT" SHELL=bash kernel
make -C "$REPO_ROOT/kernel" SHELL=bash build/disk.img

cp "${REPO_ROOT}/kernel/build/kernel.bin" "${OUT_DIR}/COXVBN-Kernel-${VERSION}-aarch64.bin"
cp "${REPO_ROOT}/kernel/build/kernel.elf" "${OUT_DIR}/COXVBN-Kernel-${VERSION}-aarch64.elf"

python3 - "$REPO_ROOT" "$OUT_DIR" "$BUNDLE_NAME" "$VERSION" <<'PY'
import hashlib
import sys
import tarfile
from pathlib import Path

repo = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
bundle_path = out_dir / sys.argv[3]
version = sys.argv[4]

with tarfile.open(bundle_path, "w:gz") as tf:
    for name in ("kernel.bin", "kernel.elf", "kernel.map", "disk.img"):
        p = repo / "kernel" / "build" / name
        if p.is_file():
            tf.add(p, arcname=f"COXVBN-OS/kernel/{name}")
    for root_file in ("README.md", "LICENSE", "Makefile"):
        p = repo / root_file
        if p.is_file():
            tf.add(p, arcname=f"COXVBN-OS/{root_file}")
    for script_name in ("start-services.py", "mk-ext2-img.sh"):
        p = repo / "scripts" / script_name
        if p.is_file():
            tf.add(p, arcname=f"COXVBN-OS/scripts/{script_name}")
    for folder in ("system", "desktop", "toolbridge", "env"):
        src = repo / folder
        for p in sorted(src.rglob("*")):
            if "__pycache__" in p.parts:
                continue
            tf.add(p, arcname=f"COXVBN-OS/{folder}/{p.relative_to(src).as_posix()}")

artifacts = [
    bundle_path,
    out_dir / f"COXVBN-Kernel-{version}-aarch64.bin",
    out_dir / f"COXVBN-Kernel-{version}-aarch64.elf",
]
lines = []
for art in artifacts:
    digest = hashlib.sha256(art.read_bytes()).hexdigest()
    lines.append(f"{digest}  {art.name}")
    print(f"[OK] {art.name}: {art.stat().st_size} bytes | SHA256={digest}")

(out_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
