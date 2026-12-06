#!/usr/bin/env bash
# Build an ext2 disk image safely even when the source or output directory resides
# on a filesystem without xattr support (e.g. hpvs_fs, 9p, virtiofs, Android FUSE).
#
# Usage: bash scripts/mk-ext2-img.sh <stage_dir> <out_img> [blocks_1k]
set -euo pipefail

STAGE_DIR="${1:?stage_dir required}"
OUT_IMG="${2:?out_img required}"
BLOCKS="${3:-1024}"

if ! command -v mke2fs >/dev/null 2>&1; then
  : > "$OUT_IMG"
  exit 0
fi

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/coxvbn-ext2.XXXXXX")"
trap 'rm -rf "$TMP_ROOT"' EXIT

TMP_STAGE="${TMP_ROOT}/rootfs"
TMP_IMG="${TMP_ROOT}/disk.img"
mkdir -p "$TMP_STAGE"

# Plain recursive copy without preserving xattrs/ACLs from host virtual FS.
if [ -d "$STAGE_DIR" ]; then
  cp -r "${STAGE_DIR}/." "$TMP_STAGE/"
fi

build_via_debugfs() {
  local cmdfile="${TMP_ROOT}/debugfs.cmds"
  rm -f "$TMP_IMG"
  mke2fs -q -F -t ext2 -b 1024 -O ^extent "$TMP_IMG" "$BLOCKS"
  : > "$cmdfile"
  (
    cd "$TMP_STAGE"
    find . -mindepth 1 -type d | sort | while IFS= read -r d; do
      d="${d#./}"
      printf 'mkdir "%s"\n' "$d" >> "$cmdfile"
    done
    find . -mindepth 1 -type f | sort | while IFS= read -r f; do
      f="${f#./}"
      printf 'write "%s/%s" "%s"\n' "$TMP_STAGE" "$f" "$f" >> "$cmdfile"
    done
  )
  debugfs -w -f "$cmdfile" "$TMP_IMG" >/dev/null
}

if [ "${COXVBN_EXT2_FORCE_DEBUGFS:-0}" = "1" ] && command -v debugfs >/dev/null 2>&1; then
  build_via_debugfs
elif mke2fs -q -F -t ext2 -b 1024 -O ^extent -d "$TMP_STAGE" "$TMP_IMG" "$BLOCKS" 2>/dev/null; then
  :
elif mke2fs -q -F -t ext2 -b 1024 -O ^extent,^ext_attr -d "$TMP_STAGE" "$TMP_IMG" "$BLOCKS" 2>/dev/null; then
  :
elif command -v debugfs >/dev/null 2>&1; then
  build_via_debugfs
else
  # Surface the real mke2fs error if no fallback succeeded.
  mke2fs -F -t ext2 -b 1024 -O ^extent -d "$TMP_STAGE" "$TMP_IMG" "$BLOCKS"
fi

mkdir -p "$(dirname "$OUT_IMG")"
cp "$TMP_IMG" "$OUT_IMG"
