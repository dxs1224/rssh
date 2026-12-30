#!/usr/bin/env bash
set -euo pipefail

RUNTIME_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/rssh"
BIN_DIR="$HOME/.local/bin"
CFG_DIR="${RSSH_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/rssh}"
CFG_FILE="$CFG_DIR/config.json"
BASHRC="$HOME/.bashrc"
MARK_BEGIN="# >>> rssh >>>"
MARK_END="# <<< rssh <<<"

ENABLE_AUTO="${RSSH_ENABLE_AUTO:-1}"
INSTALL_ALIAS_SB="${RSSH_ALIAS_SB:-0}"
REPO="${RSSH_REPO:-}"
BRANCH="${RSSH_BRANCH:-main}"
CHECK_ONLY=0

if [[ "${RSSH_NO_AUTO:-0}" == "1" ]]; then
    ENABLE_AUTO=0
fi

usage() {
    cat <<'USAGE'
用法:
  本地安装:
    ./install.sh [选项]

  远程一键安装 (wget / curl):
    wget -qO- https://raw.githubusercontent.com/<USER>/<REPO>/main/install.sh | RSSH_REPO=<USER>/<REPO> bash
    curl -fsSL https://raw.githubusercontent.com/<USER>/<REPO>/main/install.sh | RSSH_REPO=<USER>/<REPO> bash

选项:
  --no-auto            不在新终端自动弹出（写入 config.json: auto_popup=false）
  --alias-sb           额外添加 alias sb='rssh' 兼容旧习惯
  --repo <owner/repo>  远程安装时指定 GitHub 仓库 (也可通过 RSSH_REPO 环境变量指定)
  --branch <branch>    远程安装时指定分支或标签 (默认: main)
  --check              仅检查环境依赖，不执行安装
  -h, --help           显示帮助
USAGE
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-auto)
            ENABLE_AUTO=0
            shift
            ;;
        --alias-sb)
            INSTALL_ALIAS_SB=1
            shift
            ;;
        --repo)
            [[ $# -ge 2 ]] || { echo "错误: --repo 需要参数 <owner/repo>" >&2; exit 1; }
            REPO="$2"
            shift 2
            ;;
        --branch)
            [[ $# -ge 2 ]] || { echo "错误: --branch 需要参数 <branch>" >&2; exit 1; }
            BRANCH="$2"
            shift 2
            ;;
        --check)
            CHECK_ONLY=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "未知参数: $1" >&2
            usage >&2
            exit 1
            ;;
    esac
done

check_deps() {
    local ok=1
    if command -v python3 >/dev/null 2>&1; then
        echo "[OK] python3: $(python3 --version 2>&1)"
    else
        echo "[ERR] 未找到 python3（Ubuntu 默认已安装）" >&2
        ok=0
    fi
    if command -v ssh >/dev/null 2>&1; then
        echo "[OK] ssh: $(ssh -V 2>&1)"
    else
        echo "[WARN] 未检测到 ssh 客户端，请安装: sudo apt install -y openssh-client"
    fi
    if command -v sshpass >/dev/null 2>&1; then
        echo "[OK] sshpass: 已安装"
    else
        echo "[INFO] 未检测到 sshpass（仅自动填充密码需要）: sudo apt install -y sshpass"
    fi
    if command -v ip >/dev/null 2>&1; then
        echo "[OK] ip: 已安装"
    else
        echo "[INFO] 未检测到 ip 命令，将自动回退到 Python 探测本机 IP"
    fi
    [[ "$ok" -eq 1 ]]
}

if [[ "$CHECK_ONLY" -eq 1 ]]; then
    check_deps
    exit $?
fi

command -v python3 >/dev/null 2>&1 || {
    echo "错误: 需要 python3（Ubuntu 默认已安装）。" >&2
    exit 1
}

if ! command -v ssh >/dev/null 2>&1; then
    echo "警告: 未检测到 ssh 客户端 (openssh-client)。" >&2
fi

if ! command -v sshpass >/dev/null 2>&1; then
    echo "提示: 未检测到 sshpass。如需自动填充密码，可执行: sudo apt install -y sshpass"
fi

# Determine local source directory or download tarball for wget/curl | bash mode
SRC_DIR=""
TMP_DIR=""
cleanup() {
    if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
        rm -rf "$TMP_DIR"
    fi
}
trap cleanup EXIT

SCRIPT_PATH="${BASH_SOURCE[0]:-}"
if [[ -n "$SCRIPT_PATH" && -f "$SCRIPT_PATH" ]]; then
    CANDIDATE_DIR="$(cd "$(dirname "$SCRIPT_PATH")" && pwd)"
    if [[ -f "$CANDIDATE_DIR/bin/rssh.py" && -f "$CANDIDATE_DIR/shell/rssh.sh" && -f "$CANDIDATE_DIR/config.example.json" ]]; then
        SRC_DIR="$CANDIDATE_DIR"
    fi
fi

if [[ -z "$SRC_DIR" ]]; then
    if [[ -z "$REPO" ]]; then
        echo "错误: 当前为远程管道安装模式，请通过 --repo <owner/repo> 或 RSSH_REPO=<owner/repo> 指定 GitHub 仓库。" >&2
        echo "示例: wget -qO- https://raw.githubusercontent.com/<USER>/<REPO>/main/install.sh | RSSH_REPO=<USER>/<REPO> bash" >&2
        exit 1
    fi
    command -v tar >/dev/null 2>&1 || { echo "错误: 远程安装需要 tar 命令。" >&2; exit 1; }

    TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/rssh-install.XXXXXXXX")"
    ARCHIVE_URL="https://github.com/${REPO}/archive/refs/heads/${BRANCH}.tar.gz"
    ARCHIVE_FILE="$TMP_DIR/rssh.tar.gz"

    echo "正在下载 rssh: $ARCHIVE_URL"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$ARCHIVE_URL" -o "$ARCHIVE_FILE"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$ARCHIVE_FILE" "$ARCHIVE_URL"
    else
        echo "错误: 远程安装需要 curl 或 wget。" >&2
        exit 1
    fi

    tar -xzf "$ARCHIVE_FILE" -C "$TMP_DIR"
    SRC_DIR="$(find "$TMP_DIR" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
    if [[ -z "$SRC_DIR" || ! -f "$SRC_DIR/bin/rssh.py" ]]; then
        echo "错误: 解压后的安装包中未找到 bin/rssh.py。" >&2
        exit 1
    fi
fi

# 1. Install runtime files
mkdir -p "$RUNTIME_DIR/bin" "$RUNTIME_DIR/shell" "$BIN_DIR" "$CFG_DIR"
chmod 700 "$CFG_DIR"
install -m 755 "$SRC_DIR/bin/rssh.py" "$RUNTIME_DIR/bin/rssh.py"
install -m 644 "$SRC_DIR/shell/rssh.sh" "$RUNTIME_DIR/shell/rssh.sh"

# 2. Install ~/.local/bin/rssh shim (for non-interactive calls)
cat > "$BIN_DIR/rssh" <<EOF
#!/usr/bin/env bash
exec python3 "$RUNTIME_DIR/bin/rssh.py" "\$@"
EOF
chmod 755 "$BIN_DIR/rssh"

# 3. Initialize config.json if missing (never overwrite existing secrets)
if [[ ! -f "$CFG_FILE" ]]; then
    install -m 600 "$SRC_DIR/config.example.json" "$CFG_FILE"
    echo "已生成配置文件: $CFG_FILE (权限 600)"
    echo "请编辑该文件填入真实主机与密码，或运行: rssh add"
fi

if [[ "$ENABLE_AUTO" -eq 0 ]]; then
    python3 - "$CFG_FILE" <<'PY'
import json, os, sys
path = sys.argv[1]
with open(path, "r", encoding="utf-8") as fh:
    data = json.load(fh)
data["auto_popup"] = False
with open(path, "w", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
os.chmod(path, 0o600)
PY
fi

# 4. Update ~/.bashrc with a tiny managed block (backup first)
touch "$BASHRC"
BACKUP="$CFG_DIR/bashrc.backup.$(date +%Y%m%d_%H%M%S)"
cp "$BASHRC" "$BACKUP"

python3 - "$BASHRC" "$MARK_BEGIN" "$MARK_END" "$RUNTIME_DIR/shell/rssh.sh" "$INSTALL_ALIAS_SB" <<'PY'
import sys
from pathlib import Path

bashrc = Path(sys.argv[1])
mark_begin = sys.argv[2]
mark_end = sys.argv[3]
hook_path = sys.argv[4]
add_alias = sys.argv[5] == "1"

content = bashrc.read_text(encoding="utf-8")
lines = content.splitlines(keepends=True)

# Remove previous managed block if present
new_lines = []
skip = False
for line in lines:
    stripped = line.strip()
    if stripped == mark_begin:
        skip = True
        continue
    if stripped == mark_end and skip:
        skip = False
        continue
    if not skip:
        new_lines.append(line)

while new_lines and new_lines[-1].strip() == "":
    new_lines.pop()

block = [
    "\n",
    "\n",
    f"{mark_begin}\n",
    f'if [ -r "{hook_path}" ]; then\n',
    f'    source "{hook_path}"\n',
    "fi\n",
]
if add_alias:
    block.append("alias sb='rssh'\n")
block.append(f"{mark_end}\n")

bashrc.write_text("".join(new_lines) + "".join(block), encoding="utf-8")
PY

echo "安装完成！"
echo "  运行目录: $RUNTIME_DIR"
echo "  配置文件: $CFG_FILE"
echo "  命令入口: $BIN_DIR/rssh"
echo "  备份文件: $BACKUP"
echo ""
echo "提示："
echo "  1. 新开终端即可自动弹出 RSSH 菜单；随时输入 rssh 可手动唤起。"
echo "  2. 首次使用请运行 rssh add 添加预设，或编辑 $CFG_FILE。"
echo "  3. 如需关闭自动弹出，可将 config.json 中 auto_popup 设为 false。"
