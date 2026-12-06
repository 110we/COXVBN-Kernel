#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:-${REPO_ROOT}/out}"
BUNDLE_NAME="COXVBN-OS-1.0-aarch64-bundle.tar.gz"

mkdir -p "$OUT_DIR"
make -C "$REPO_ROOT" SHELL=bash kernel
make -C "$REPO_ROOT/kernel" SHELL=bash build/rootfs/hello.txt

python3 - "$REPO_ROOT" "$OUT_DIR" "$BUNDLE_NAME" <<'PY'
import hashlib
import sys
import tarfile
from pathlib import Path

repo = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
bundle_path = out_dir / sys.argv[3]

with tarfile.open(bundle_path, "w:gz") as tf:
    for name in ("kernel.bin", "kernel.elf", "kernel.map"):
        tf.add(repo / "kernel" / "build" / name, arcname=f"COXVBN-OS/kernel/{name}")
    for folder in ("system", "desktop", "toolbridge", "env"):
        src = repo / folder
        for p in sorted(src.rglob("*")):
            if "__pycache__" in p.parts:
                continue
            tf.add(p, arcname=f"COXVBN-OS/{folder}/{p.relative_to(src).as_posix()}")

digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
(out_dir / "SHA256SUMS.txt").write_text(f"{digest}  {bundle_path.name}\n", encoding="utf-8")
print(f"[OK] Built complete COXVBN-OS bundle: {bundle_path} ({bundle_path.stat().st_size} bytes)")
print(f"[OK] SHA256: {digest}")
PY
