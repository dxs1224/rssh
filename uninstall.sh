#!/usr/bin/env bash
set -euo pipefail

RUNTIME_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/rssh"
BIN_SHIM="$HOME/.local/bin/rssh"
CFG_DIR="${RSSH_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/rssh}"
BASHRC="$HOME/.bashrc"
MARK_BEGIN="# >>> rssh >>>"
MARK_END="# <<< rssh <<<"

PURGE_CONFIG=0
if [[ "${1:-}" == "--purge-config" ]]; then
    PURGE_CONFIG=1
fi

if [[ -f "$BASHRC" ]]; then
    python3 - "$BASHRC" "$MARK_BEGIN" "$MARK_END" <<'PY'
import sys
from pathlib import Path

bashrc = Path(sys.argv[1])
mark_begin = sys.argv[2]
mark_end = sys.argv[3]
lines = bashrc.read_text(encoding="utf-8").splitlines(keepends=True)
out = []
skip = False
for line in lines:
    s = line.strip()
    if s == mark_begin:
        skip = True
        continue
    if s == mark_end and skip:
        skip = False
        continue
    if not skip:
        out.append(line)
bashrc.write_text("".join(out), encoding="utf-8")
PY
fi

rm -rf "$RUNTIME_DIR"
rm -f "$BIN_SHIM"

if [[ "$PURGE_CONFIG" -eq 1 ]]; then
    rm -rf "$CFG_DIR"
    echo "已卸载 rssh 并清除配置文件: $CFG_DIR"
else
    echo "已卸载 rssh（保留配置文件: $CFG_DIR）。如需一并删除请加 --purge-config。"
fi
