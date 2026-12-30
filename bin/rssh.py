#!/usr/bin/env python3
"""RSSH — Portable Catppuccin SSH & ROS 1/2 Terminal Launcher.

Zero third-party dependencies (Python 3.8+ standard library only).
Works on Ubuntu 20.04 (ROS 1 Noetic), 22.04 (ROS 2 Humble), 24.04 (ROS 2 Jazzy),
and any Linux host with Python 3 and OpenSSH.
"""

from __future__ import annotations

import argparse
import dataclasses
import getpass
import json
import os
import re
import select
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import termios
import threading
import time
import tty
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

APP_VERSION = "1.0.0"

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

ROS1_DISTROS = {"kinetic", "lunar", "melodic", "noetic"}
ROS2_DISTROS = {"dashing", "eloquent", "foxy", "galactic", "humble", "iron", "jazzy", "kilted", "rolling"}

DEFAULT_CONFIG: Dict = {
    "version": 1,
    "auto_popup": True,
    "ros_mode": "auto",  # auto | ros1 | ros2 | none
    "ros1_master_ip": "192.168.1.102",
    "ros1_master_port": 11311,
    "ros1_default_local_ip": "192.168.1.100",
    "probe_online": True,
    "probe_timeout_ms": 250,
    "presets": [
        {
            "name": "Robot-A",
            "host": "192.168.1.102",
            "user": "robot",
            "port": 22,
            "password": "",
            "description": "示例主机 A",
            "host_key_policy": "accept-new",
            "x11_forward": True,
            "ros1_set_master": True,
            "color": "mauve",
        },
        {
            "name": "Robot-B",
            "host": "192.168.1.102",
            "user": "robot",
            "port": 22,
            "password": "",
            "description": "示例主机 B",
            "host_key_policy": "reset",
            "x11_forward": True,
            "ros1_set_master": True,
            "color": "sapphire",
        },
    ],
}

BANNER_LINES = [
    "██████╗ ███████╗███████╗██╗  ██╗",
    "██╔══██╗██╔════╝██╔════╝██║  ██║",
    "██████╔╝███████╗███████╗███████║",
    "██╔══██╗╚════██║╚════██║██╔══██║",
    "██║  ██║███████║███████║██║  ██║",
    "╚═╝  ╚═╝╚══════╝╚══════╝╚═╝  ╚═╝",
]


# ---------------------------------------------------------------------------
# Color Palette (Catppuccin Mocha TrueColor -> 16-color -> plain fallback)
# ---------------------------------------------------------------------------

class Palette:
    def __init__(self, enabled: bool = True, truecolor: bool = True) -> None:
        self.enabled = enabled
        self.truecolor = enabled and truecolor
        if not enabled:
            self.rst = ""
            self.bold = ""
            self.dim = ""
            self.text = ""
            self.subtext = ""
            self.overlay = ""
            self.surface = ""
            self.border = ""
            self.mauve = ""
            self.blue = ""
            self.sapphire = ""
            self.teal = ""
            self.green = ""
            self.yellow = ""
            self.peach = ""
            self.pink = ""
            self.red = ""
            self.sel_bg = ""
        elif truecolor:
            self.rst = "\x1b[0m"
            self.bold = "\x1b[1m"
            self.dim = "\x1b[2m"
            self.text = "\x1b[38;2;205;214;244m"
            self.subtext = "\x1b[38;2;166;173;200m"
            self.overlay = "\x1b[38;2;108;112;134m"
            self.surface = "\x1b[38;2;69;71;90m"
            self.border = "\x1b[38;2;116;131;185m"
            self.mauve = "\x1b[38;2;203;166;247m"
            self.blue = "\x1b[38;2;137;180;250m"
            self.sapphire = "\x1b[38;2;116;199;236m"
            self.teal = "\x1b[38;2;148;226;213m"
            self.green = "\x1b[38;2;166;227;161m"
            self.yellow = "\x1b[38;2;249;226;175m"
            self.peach = "\x1b[38;2;250;179;135m"
            self.pink = "\x1b[38;2;245;194;231m"
            self.red = "\x1b[38;2;243;139;168m"
            self.sel_bg = "\x1b[48;2;49;50;68m"
        else:
            self.rst = "\x1b[0m"
            self.bold = "\x1b[1m"
            self.dim = "\x1b[2m"
            self.text = "\x1b[37m"
            self.subtext = "\x1b[37m"
            self.overlay = "\x1b[90m"
            self.surface = "\x1b[90m"
            self.border = "\x1b[34m"
            self.mauve = "\x1b[95m"
            self.blue = "\x1b[94m"
            self.sapphire = "\x1b[96m"
            self.teal = "\x1b[36m"
            self.green = "\x1b[92m"
            self.yellow = "\x1b[93m"
            self.peach = "\x1b[33m"
            self.pink = "\x1b[95m"
            self.red = "\x1b[91m"
            self.sel_bg = "\x1b[44m"

    def by_name(self, name: str) -> str:
        mapping = {
            "mauve": self.mauve,
            "purple": self.mauve,
            "blue": self.blue,
            "sapphire": self.sapphire,
            "cyan": self.sapphire,
            "teal": self.teal,
            "green": self.green,
            "yellow": self.yellow,
            "peach": self.peach,
            "orange": self.peach,
            "pink": self.pink,
            "red": self.red,
        }
        return mapping.get((name or "").lower(), self.blue)

    def banner_gradient(self) -> List[str]:
        if not self.enabled:
            return ["", "", "", "", "", ""]
        if not self.truecolor:
            return [self.mauve, self.mauve, self.blue, self.blue, self.sapphire, self.teal]
        return [
            "\x1b[38;2;203;166;247m",  # mauve
            "\x1b[38;2;180;175;250m",
            "\x1b[38;2;137;180;250m",  # blue
            "\x1b[38;2;126;190;243m",
            "\x1b[38;2;116;199;236m",  # sapphire
            "\x1b[38;2;148;226;213m",  # teal
        ]


def make_palette(force_no_color: bool = False) -> Palette:
    term = os.environ.get("TERM", "")
    is_tty = sys.stdout.isatty()
    if force_no_color or not is_tty or os.environ.get("NO_COLOR") or term in ("", "dumb"):
        return Palette(enabled=False, truecolor=False)
    colorterm = os.environ.get("COLORTERM", "").lower()
    truecolor = (
        "truecolor" in colorterm
        or "24bit" in colorterm
        or bool(os.environ.get("TERMINATOR_UUID"))
        or bool(os.environ.get("WT_SESSION"))
        or "xterm-256color" in term
        or "tmux-256color" in term
        or "screen-256color" in term
        or "kitty" in term
        or "alacritty" in term
        or term == "xterm-ghostty"
    )
    if term == "linux":
        truecolor = False
    return Palette(enabled=True, truecolor=truecolor)


# ---------------------------------------------------------------------------
# Display Width & Box Layout Helpers (CJK-safe)
# ---------------------------------------------------------------------------

def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def char_width(ch: str) -> int:
    if unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: str) -> int:
    plain = strip_ansi(text)
    return sum(char_width(ch) for ch in plain)


def truncate_plain(text: str, max_w: int) -> str:
    if max_w <= 0:
        return ""
    if display_width(text) <= max_w:
        return text
    if max_w == 1:
        return "…"
    out: List[str] = []
    cur = 0
    limit = max_w - 1
    for ch in text:
        w = char_width(ch)
        if cur + w > limit:
            break
        out.append(ch)
        cur += w
    out.append("…")
    return "".join(out)


def pad_right(text: str, target_w: int) -> str:
    diff = target_w - display_width(text)
    if diff <= 0:
        return text
    return text + (" " * diff)


def box_line(inner: str, width: int, pal: Palette, bg: str = "") -> str:
    padded = pad_right(inner, width)
    if bg and pal.enabled:
        styled = padded.replace(pal.rst, f"{pal.rst}{bg}")
        return f"  {pal.border}│{pal.rst}{bg}{styled}{pal.rst}{pal.border}│{pal.rst}"
    return f"  {pal.border}│{pal.rst}{padded}{pal.border}│{pal.rst}"


def box_top(title: str, width: int, pal: Palette) -> str:
    if not title:
        return f"  {pal.border}╭{'─' * width}╮{pal.rst}"
    prefix = f"─ {title} "
    prefix_w = display_width(prefix)
    rem = max(0, width - prefix_w)
    return f"  {pal.border}╭─{pal.rst} {pal.bold}{pal.text}{title}{pal.rst} {pal.border}{'─' * rem}╮{pal.rst}"


def box_mid(width: int, pal: Palette) -> str:
    return f"  {pal.border}├{'─' * width}┤{pal.rst}"


def box_bottom(width: int, pal: Palette) -> str:
    return f"  {pal.border}╰{'─' * width}╯{pal.rst}"


# ---------------------------------------------------------------------------
# Config Management
# ---------------------------------------------------------------------------

def config_dir() -> Path:
    custom = os.environ.get("RSSH_CONFIG_DIR")
    if custom:
        return Path(custom).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg).expanduser() / "rssh"
    return Path.home() / ".config" / "rssh"


def config_path() -> Path:
    return config_dir() / "config.json"


def _normalize_preset(raw: Dict) -> Dict:
    return {
        "name": str(raw.get("name", "")).strip(),
        "host": str(raw.get("host", "")).strip(),
        "user": str(raw.get("user", "robot")).strip() or "robot",
        "port": int(raw.get("port", 22) or 22),
        "password": str(raw.get("password", "")),
        "description": str(raw.get("description", "")).strip(),
        "host_key_policy": raw.get("host_key_policy", "accept-new")
        if raw.get("host_key_policy") in ("reset", "accept-new", "ask")
        else "accept-new",
        "x11_forward": bool(raw.get("x11_forward", True)),
        "ros1_set_master": bool(raw.get("ros1_set_master", True)),
        "color": str(raw.get("color", "blue")).strip() or "blue",
    }


def load_config(path: Optional[Path] = None) -> Dict:
    cfg_file = path or config_path()
    data = json.loads(json.dumps(DEFAULT_CONFIG))
    if cfg_file.is_file():
        try:
            with cfg_file.open("r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                for key in (
                    "version",
                    "auto_popup",
                    "ros_mode",
                    "ros1_master_ip",
                    "ros1_master_port",
                    "ros1_default_local_ip",
                    "probe_online",
                    "probe_timeout_ms",
                ):
                    if key in loaded:
                        data[key] = loaded[key]
                if isinstance(loaded.get("presets"), list):
                    data["presets"] = [
                        _normalize_preset(p)
                        for p in loaded["presets"]
                        if isinstance(p, dict) and str(p.get("name", "")).strip() and str(p.get("host", "")).strip()
                    ]
        except Exception as exc:
            print(f"警告: 读取配置失败 ({cfg_file}): {exc}", file=sys.stderr)
    return data


def save_config(cfg: Dict, path: Optional[Path] = None) -> Path:
    cfg_file = path or config_path()
    cfg_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(cfg_file.parent, 0o700)
    except OSError:
        pass
    fd, tmp_name = tempfile.mkstemp(prefix=".rssh-cfg-", dir=str(cfg_file.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, cfg_file)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return cfg_file


# ---------------------------------------------------------------------------
# ROS 1 / ROS 2 & Network Detection
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class RosEnv:
    mode: str          # "ros1" | "ros2" | "none"
    distro: str        # e.g. "noetic" | "humble" | "jazzy" | ""
    rmw_short: str     # e.g. "zenoh" | "cyclonedds" | "fastdds" | ""
    domain_id: str     # ROS_DOMAIN_ID if set
    master_uri: str    # ROS_MASTER_URI if set
    hostname: str      # ROS_HOSTNAME if set
    source: str        # "cli" | "config" | "env" | "fs" | "none"


def _shorten_rmw(rmw: str) -> str:
    if not rmw:
        return ""
    s = rmw.strip()
    if s.startswith("rmw_") and s.endswith("_cpp"):
        s = s[4:-4]
    elif s.startswith("rmw_"):
        s = s[4:]
    return s


def _scan_opt_ros(opt_ros_dir: Path = Path("/opt/ros")) -> List[str]:
    if not opt_ros_dir.is_dir():
        return []
    try:
        return sorted(p.name for p in opt_ros_dir.iterdir() if p.is_dir())
    except OSError:
        return []


def detect_ros(
    cfg_mode: str = "auto",
    cli_override: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    opt_ros_dir: Path = Path("/opt/ros"),
) -> RosEnv:
    e = env if env is not None else os.environ
    distro = (e.get("ROS_DISTRO") or "").strip().lower()
    ros_ver = (e.get("ROS_VERSION") or "").strip()
    rmw_short = _shorten_rmw(e.get("RMW_IMPLEMENTATION", ""))
    domain_id = (e.get("ROS_DOMAIN_ID") or "").strip()
    master_uri = (e.get("ROS_MASTER_URI") or "").strip()
    hostname = (e.get("ROS_HOSTNAME") or "").strip()

    def _finish(mode: str, source: str, resolved_distro: str = "") -> RosEnv:
        return RosEnv(
            mode=mode,
            distro=resolved_distro or distro,
            rmw_short=rmw_short if mode == "ros2" else "",
            domain_id=domain_id if mode == "ros2" else "",
            master_uri=master_uri if mode == "ros1" else "",
            hostname=hostname if mode == "ros1" else "",
            source=source,
        )

    if cli_override in ("ros1", "ros2", "none"):
        return _finish(cli_override, "cli", distro)

    if cfg_mode in ("ros1", "ros2", "none"):
        return _finish(cfg_mode, "config", distro)

    # Auto mode: check active environment first
    if ros_ver == "1" or distro in ROS1_DISTROS:
        return _finish("ros1", "env", distro)
    if ros_ver == "2" or distro in ROS2_DISTROS:
        return _finish("ros2", "env", distro)

    # Fallback: inspect /opt/ros
    installed = _scan_opt_ros(opt_ros_dir)
    for d in installed:
        if d in ROS2_DISTROS:
            return _finish("ros2", "fs", d)
    for d in installed:
        if d in ROS1_DISTROS:
            return _finish("ros1", "fs", d)
    if installed:
        return _finish("ros2", "fs", installed[0])

    return _finish("none", "none", "")


def detect_local_ipv4s() -> List[str]:
    ips: List[str] = []
    ip_cmd = shutil.which("ip")
    if ip_cmd:
        try:
            proc = subprocess.run(
                [ip_cmd, "-4", "-o", "addr", "show", "scope", "global"],
                capture_output=True,
                text=True,
                timeout=1.0,
                check=False,
            )
            for line in proc.stdout.splitlines():
                m = re.search(r"\binet\s+(\d+\.\d+\.\d+\.\d+)/", line)
                if m:
                    ips.append(m.group(1))
        except Exception:
            pass
    if not ips:
        # Pure-Python UDP route trick (no packets sent)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("192.168.1.1", 80))
                addr = s.getsockname()[0]
                if addr and not addr.startswith("127."):
                    ips.append(addr)
        except OSError:
            pass
    # Deduplicate preserving order
    seen = set()
    unique: List[str] = []
    for ip in ips:
        if ip not in seen:
            seen.add(ip)
            unique.append(ip)
    return unique


def pick_local_ip_for_target(target_ip: str, fallback: str = "192.168.1.100", ips: Optional[List[str]] = None) -> Tuple[str, bool]:
    """Return (ip, matched_subnet)."""
    candidates = ips if ips is not None else detect_local_ipv4s()
    parts = target_ip.split(".")
    if len(parts) == 4:
        prefix = ".".join(parts[:3]) + "."
        for ip in candidates:
            if ip.startswith(prefix):
                return ip, True
    if candidates:
        return candidates[0], False
    return fallback, False


def probe_tcp(host: str, port: int, timeout_s: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def emit_shell_exports(path: Optional[str], exports: Dict[str, str]) -> None:
    if not path:
        return
    lines = [f"export {k}={shlex.quote(v)}" for k, v in exports.items()]
    content = "\n".join(lines) + ("\n" if lines else "")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


# ---------------------------------------------------------------------------
# Menu Action Model
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class MenuItem:
    key: str            # "1", "2", ...
    label: str
    subtitle: str
    color: str          # palette color name
    kind: str           # "preset" | "keep_local" | "ros1_local" | "ros1_slave" | "manual"
    preset: Optional[Dict] = None
    is_default: bool = False


def build_menu_items(cfg: Dict, ros: RosEnv) -> Tuple[List[MenuItem], int]:
    presets = cfg.get("presets", [])
    items: List[MenuItem] = []
    default_idx = 0

    if ros.mode == "ros1":
        # ROS 1 order:
        # 1. first preset (e.g. Robot-A / Magic)
        # 2. 本地从机调试 (local IP -> remote master)
        # 3. 本地主机调试 (default highlight -> Enter stays local master)
        # 4. remaining presets (e.g. Robot-B / OS-mate, custom...)
        # 5. 手动 SSH
        master_ip = cfg.get("ros1_master_ip", "192.168.1.102")
        master_port = int(cfg.get("ros1_master_port", 11311))
        idx_num = 1
        if presets:
            p0 = presets[0]
            port_part = f":{p0['port']}" if p0.get("port", 22) != 22 else ""
            target = f"{p0['user']}@{p0['host']}{port_part}"
            desc = f"{p0['description']} · {target}" if p0.get("description") else target
            items.append(
                MenuItem(
                    key=str(idx_num),
                    label=f"远程 {p0['name']}",
                    subtitle=desc,
                    color=p0.get("color", "mauve"),
                    kind="preset",
                    preset=p0,
                )
            )
            idx_num += 1
        items.append(
            MenuItem(
                key=str(idx_num),
                label="本地从机调试",
                subtitle=f"本机IP → {master_ip}:{master_port}",
                color="teal",
                kind="ros1_slave",
            )
        )
        idx_num += 1
        default_idx = len(items)
        items.append(
            MenuItem(
                key=str(idx_num),
                label="本地主机调试",
                subtitle=f"localhost:{master_port}",
                color="green",
                kind="ros1_local",
                is_default=True,
            )
        )
        idx_num += 1
        for p in presets[1:]:
            port_part = f":{p['port']}" if p.get("port", 22) != 22 else ""
            target = f"{p['user']}@{p['host']}{port_part}"
            desc = f"{p['description']} · {target}" if p.get("description") else target
            items.append(
                MenuItem(
                    key=str(idx_num) if idx_num <= 9 else "",
                    label=f"远程 {p['name']}",
                    subtitle=desc,
                    color=p.get("color", "sapphire"),
                    kind="preset",
                    preset=p,
                )
            )
            idx_num += 1
        items.append(
            MenuItem(
                key=str(idx_num) if idx_num <= 9 else "",
                label="手动 SSH",
                subtitle="临时输入主机、用户名与密码",
                color="peach",
                kind="manual",
            )
        )
    else:
        # ROS 2 or non-ROS:
        # 1. first preset (e.g. Robot-A)
        # 2. 保持本机网络 (default highlight -> Enter quickly skips/keeps default)
        # 3. remaining presets (e.g. Robot-B, custom...)
        # 4. 手动 SSH
        if presets:
            p0 = presets[0]
            port_part = f":{p0['port']}" if p0.get("port", 22) != 22 else ""
            target = f"{p0['user']}@{p0['host']}{port_part}"
            desc = f"{p0['description']} · {target}" if p0.get("description") else target
            items.append(
                MenuItem(
                    key="1",
                    label=f"远程 {p0['name']}",
                    subtitle=desc,
                    color=p0.get("color", "mauve"),
                    kind="preset",
                    preset=p0,
                )
            )
            items.append(
                MenuItem(
                    key="2",
                    label="保持本机网络",
                    subtitle="跳过连接 · 保持当前默认环境",
                    color="green",
                    kind="keep_local",
                    is_default=True,
                )
            )
            default_idx = 1
            idx_num = 3
            for p in presets[1:]:
                port_part = f":{p['port']}" if p.get("port", 22) != 22 else ""
                target = f"{p['user']}@{p['host']}{port_part}"
                desc = f"{p['description']} · {target}" if p.get("description") else target
                items.append(
                    MenuItem(
                        key=str(idx_num) if idx_num <= 9 else "",
                        label=f"远程 {p['name']}",
                        subtitle=desc,
                        color=p.get("color", "sapphire"),
                        kind="preset",
                        preset=p,
                    )
                )
                idx_num += 1
            items.append(
                MenuItem(
                    key=str(idx_num) if idx_num <= 9 else "",
                    label="手动 SSH",
                    subtitle="临时输入主机、用户名与密码",
                    color="peach",
                    kind="manual",
                )
            )
        else:
            items.append(
                MenuItem(
                    key="1",
                    label="保持本机网络",
                    subtitle="跳过连接 · 保持当前默认环境",
                    color="green",
                    kind="keep_local",
                    is_default=True,
                )
            )
            items.append(
                MenuItem(
                    key="2",
                    label="手动 SSH",
                    subtitle="临时输入主机、用户名与密码",
                    color="peach",
                    kind="manual",
                )
            )
            default_idx = 0

    return items, default_idx


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _card_width() -> int:
    try:
        cols = shutil.get_terminal_size((80, 24)).columns
    except OSError:
        cols = 80
    return max(54, min(76, cols - 4))


def _format_ros_chip(ros: RosEnv, pal: Palette) -> str:
    if ros.mode == "ros2":
        label = f"ROS 2 {ros.distro}" if ros.distro else "ROS 2"
        extras: List[str] = []
        if ros.rmw_short:
            extras.append(ros.rmw_short)
        if ros.domain_id:
            extras.append(f"id={ros.domain_id}")
        if extras:
            return f"{pal.teal}◆ {label}{pal.rst} {pal.overlay}({', '.join(extras)}){pal.rst}"
        return f"{pal.teal}◆ {label}{pal.rst}"
    if ros.mode == "ros1":
        label = f"ROS 1 {ros.distro}" if ros.distro else "ROS 1"
        return f"{pal.blue}◆ {label}{pal.rst}"
    return f"{pal.overlay}◆ 未检测到 ROS{pal.rst}"


def render_menu(
    items: List[MenuItem],
    selected: int,
    pal: Palette,
    ros: RosEnv,
    local_ip: str,
    probe_state: Dict[Tuple[str, int], Optional[bool]],
    probe_enabled: bool,
) -> str:
    w = _card_width()
    grad = pal.banner_gradient()
    out: List[str] = []
    out.append("")

    # Gradient ASCII Banner
    for i, line in enumerate(BANNER_LINES):
        tag = ""
        if i == 1:
            tag = f"   {pal.bold}{pal.text}Remote SSH Launcher{pal.rst}"
        elif i == 2:
            sub = "ROS 1 / ROS 2" if ros.mode in ("ros1", "ros2") else "Portable Terminal Menu"
            tag = f"   {pal.overlay}{sub}  ·  v{APP_VERSION}{pal.rst}"
        out.append(f"  {grad[i]}{line}{pal.rst}{tag}")
    out.append("")

    # Status Card Header
    out.append(box_top("RSSH · 环境", w, pal))
    user_host = f"{getpass.getuser()}@{socket.gethostname().split('.')[0]}"
    ip_display = local_ip or "未连接"
    status_left = f"  {pal.mauve}●{pal.rst} {pal.text}{user_host}{pal.rst}  {pal.overlay}│{pal.rst}  {pal.subtext}{ip_display}{pal.rst}"
    ros_chip = _format_ros_chip(ros, pal)
    gap = w - display_width(status_left) - display_width(ros_chip) - 2
    if gap >= 2:
        info_line = f"{status_left}{' ' * gap}{ros_chip}  "
    else:
        info_line = truncate_plain(strip_ansi(f"{status_left}  {ros_chip}"), w)
    out.append(box_line(info_line, w, pal))

    out.append(box_mid(w, pal))

    # Menu Items
    label_col_w = 16
    for idx, item in enumerate(items):
        is_sel = idx == selected
        c = pal.by_name(item.color)
        pointer = f"{pal.bold}{pal.mauve}❯{pal.rst}" if is_sel else " "
        key_str = f"[{item.key}]" if item.key else "   "
        key_part = f"{pal.bold}{c}{key_str}{pal.rst}" if is_sel else f"{c}{key_str}{pal.rst}"

        raw_label = truncate_plain(item.label, label_col_w)
        label_pad = pad_right(raw_label, label_col_w)
        label_part = f"{pal.bold}{pal.text}{label_pad}{pal.rst}" if is_sel else f"{pal.text}{label_pad}{pal.rst}"

        # Status badge for SSH presets
        badge = ""
        if item.kind == "preset" and item.preset and probe_enabled:
            hp = (item.preset["host"], int(item.preset.get("port", 22)))
            st = probe_state.get(hp)
            if st is True:
                badge = f"{pal.green}● 在线{pal.rst}"
            elif st is False:
                badge = f"{pal.overlay}○ 离线{pal.rst}"
            else:
                badge = f"{pal.yellow}◌ 检测中{pal.rst}"
        elif item.is_default:
            badge = f"{pal.green}默认{pal.rst}"

        badge_w = display_width(badge)
        prefix = f" {pointer} {key_part}  {label_part} "
        sub_budget = w - display_width(prefix) - badge_w - (4 if badge else 2)
        sub_txt = truncate_plain(item.subtitle, max(0, sub_budget))
        sub_part = f"{pal.subtext if is_sel else pal.overlay}{sub_txt}{pal.rst}"

        left = f"{prefix}{sub_part}"
        if badge:
            pad_len = max(2, w - display_width(left) - badge_w - 2)
            inner = f"{left}{' ' * pad_len}{badge}  "
        else:
            inner = left
        out.append(box_line(inner, w, pal, bg=pal.sel_bg if is_sel else ""))

    out.append(box_mid(w, pal))

    # Footer Hints
    hint = f"  {pal.blue}↑↓{pal.rst}{pal.overlay} 选择 · {pal.blue}Enter{pal.rst}{pal.overlay} 确认 · {pal.blue}数字{pal.rst}{pal.overlay} 直达 · {pal.blue}Esc{pal.rst}{pal.overlay} 跳过 · {pal.blue}a{pal.rst}{pal.overlay} 预设 · {pal.blue}r{pal.rst}{pal.overlay} 刷新{pal.rst}"
    if display_width(hint) > w - 1:
        hint = f"  {pal.blue}↑↓{pal.rst}{pal.overlay}选择 · {pal.blue}Enter{pal.rst}{pal.overlay}确认 · {pal.blue}Esc{pal.rst}{pal.overlay}跳过 · {pal.blue}a{pal.rst}{pal.overlay}预设{pal.rst}"
    out.append(box_line(hint, w, pal))
    out.append(box_bottom(w, pal))
    out.append("")
    return "\n".join(out)


def print_compact_status(pal: Palette, icon: str, color: str, title: str, detail: str = "") -> None:
    c = pal.by_name(color)
    suffix = f"  {pal.overlay}{detail}{pal.rst}" if detail else ""
    print(f"  {c}{icon}{pal.rst} {pal.bold}{pal.text}RSSH{pal.rst}  {pal.text}{title}{pal.rst}{suffix}")


# ---------------------------------------------------------------------------
# Background Host Reachability Probe
# ---------------------------------------------------------------------------

class ProbeManager:
    def __init__(self, targets: Sequence[Tuple[str, int]], timeout_s: float = 0.25) -> None:
        self.targets = list(dict.fromkeys(targets))
        self.timeout_s = max(0.05, min(2.0, timeout_s))
        self.state: Dict[Tuple[str, int], Optional[bool]] = {t: None for t in self.targets}
        self._lock = threading.Lock()
        self._dirty = threading.Event()

    def start(self) -> None:
        if not self.targets:
            return
        with self._lock:
            for t in self.targets:
                self.state[t] = None
        for host, port in self.targets:
            th = threading.Thread(target=self._run_one, args=(host, port), daemon=True)
            th.start()

    def _run_one(self, host: str, port: int) -> None:
        ok = probe_tcp(host, port, self.timeout_s)
        with self._lock:
            self.state[(host, port)] = ok
        self._dirty.set()

    def snapshot(self) -> Dict[Tuple[str, int], Optional[bool]]:
        with self._lock:
            return dict(self.state)

    def consume_dirty(self) -> bool:
        if self._dirty.is_set():
            self._dirty.clear()
            return True
        return False


# ---------------------------------------------------------------------------
# Raw Terminal Key Reader
# ---------------------------------------------------------------------------

def _read_key(fd: int, timeout: float = 0.12) -> Optional[str]:
    r, _, _ = select.select([fd], [], [], timeout)
    if not r:
        return None
    raw = os.read(fd, 1)
    if not raw:
        return "EOF"
    b = raw[0]
    if b in (13, 10):
        return "ENTER"
    if b == 3:
        return "CTRL_C"
    if b == 4:
        return "EOF"
    if b == 27:
        # Disambiguate standalone ESC from escape sequences (\x1b[A, \x1bOA, etc.)
        r2, _, _ = select.select([fd], [], [], 0.05)
        if not r2:
            return "ESC"
        seq = os.read(fd, 1)
        if seq in (b"[", b"O"):
            r3, _, _ = select.select([fd], [], [], 0.05)
            if not r3:
                return "ESC"
            code = os.read(fd, 1)
            if code == b"A":
                return "UP"
            if code == b"B":
                return "DOWN"
            if code == b"H":
                return "HOME"
            if code == b"F":
                return "END"
            # Consume trailing bytes for sequences like \x1b[1~ or \x1b[5~
            while select.select([fd], [], [], 0.01)[0]:
                ch = os.read(fd, 1)
                if ch and (64 <= ch[0] <= 126):
                    break
        return "OTHER"
    try:
        return raw.decode("utf-8", errors="ignore")
    except Exception:
        return "OTHER"


def run_interactive_menu(cfg: Dict, ros: RosEnv, pal: Palette) -> Tuple[Optional[MenuItem], str]:
    """Return (selected_item, action): action in {'select', 'skip', 'manage'}."""
    items, selected = build_menu_items(cfg, ros)
    local_ips = detect_local_ipv4s()
    target_hint = cfg.get("ros1_master_ip", "192.168.1.102")
    if cfg.get("presets"):
        target_hint = cfg["presets"][0].get("host", target_hint)
    local_ip, _ = pick_local_ip_for_target(target_hint, "", ips=local_ips)
    probe_enabled = bool(cfg.get("probe_online", True))
    timeout_s = float(cfg.get("probe_timeout_ms", 250)) / 1000.0
    targets = [
        (it.preset["host"], int(it.preset.get("port", 22)))
        for it in items
        if it.kind == "preset" and it.preset
    ]
    prober = ProbeManager(targets, timeout_s=timeout_s) if probe_enabled else None

    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        # Non-TTY fallback for pipes/tests
        print(render_menu(items, selected, pal, ros, local_ip, {}, False))
        try:
            choice = input("  请选择 [0-9 / Enter 默认 / q 跳过] › ").strip()
        except EOFError:
            return None, "skip"
        if choice == "":
            return items[selected], "select"
        if choice.lower() in ("0", "q"):
            return None, "skip"
        if choice.lower() == "a":
            return None, "manage"
        for it in items:
            if it.key and choice == it.key:
                return it, "select"
        return None, "skip"

    fd = sys.stdin.fileno()
    old_attrs = termios.tcgetattr(fd)
    first_draw = True
    try:
        if prober:
            prober.start()
        tty.setcbreak(fd)
        sys.stdout.write("\x1b[?25l")
        sys.stdout.flush()

        def draw() -> None:
            nonlocal first_draw
            snap = prober.snapshot() if prober else {}
            frame = render_menu(items, selected, pal, ros, local_ip, snap, probe_enabled)
            if first_draw:
                sys.stdout.write("\x1b[2J\x1b[H" + frame)
                first_draw = False
            else:
                sys.stdout.write("\x1b[H" + frame + "\x1b[J")
            sys.stdout.flush()

        draw()
        while True:
            key = _read_key(fd, timeout=0.1)
            if prober and prober.consume_dirty():
                draw()
            if key is None:
                continue
            if key in ("UP", "k", "K"):
                selected = (selected - 1) % len(items)
                draw()
            elif key in ("DOWN", "j", "J"):
                selected = (selected + 1) % len(items)
                draw()
            elif key in ("HOME", "g"):
                selected = 0
                draw()
            elif key in ("END", "G"):
                selected = len(items) - 1
                draw()
            elif key == "ENTER":
                return items[selected], "select"
            elif key in ("ESC", "q", "Q", "0", "CTRL_C", "EOF"):
                return None, "skip"
            elif key in ("a", "A"):
                return None, "manage"
            elif key in ("r", "R"):
                if prober:
                    prober.start()
                    draw()
            elif key.isdigit():
                for it in items:
                    if it.key == key:
                        return it, "select"
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)
        sys.stdout.write("\x1b[?25h")
        sys.stdout.flush()


# ---------------------------------------------------------------------------
# SSH Launcher
# ---------------------------------------------------------------------------

def _known_hosts_entry(host: str, port: int) -> str:
    return f"[{host}]:{port}" if port != 22 else host


def launch_ssh(preset: Dict, pal: Palette) -> int:
    host = preset["host"].strip()
    user = preset.get("user", "robot").strip() or "robot"
    port = int(preset.get("port", 22) or 22)
    password = preset.get("password", "")
    policy = preset.get("host_key_policy", "accept-new")
    x11 = bool(preset.get("x11_forward", True))
    name = preset.get("name") or f"{user}@{host}"

    port_suffix = f":{port}" if port != 22 else ""
    print_compact_status(pal, "→", preset.get("color", "blue"), f"正在连接 {name}", f"{user}@{host}{port_suffix}")

    if policy == "reset" and shutil.which("ssh-keygen"):
        kh = Path.home() / ".ssh" / "known_hosts"
        if kh.is_file():
            subprocess.run(
                ["ssh-keygen", "-f", str(kh), "-R", _known_hosts_entry(host, port)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

    ssh_cmd = ["ssh"]
    if port != 22:
        ssh_cmd.extend(["-p", str(port)])
    if x11:
        ssh_cmd.append("-Y")
    if policy == "reset":
        ssh_cmd.extend(["-o", "StrictHostKeyChecking=no"])
    elif policy == "accept-new":
        ssh_cmd.extend(["-o", "StrictHostKeyChecking=accept-new"])
    ssh_cmd.append(f"{user}@{host}")

    if not password:
        return subprocess.call(ssh_cmd)

    sshpass = shutil.which("sshpass")
    if not sshpass:
        print(f"\n  {pal.yellow}⚠ 未安装 sshpass，无法自动填充密码。{pal.rst}")
        print(f"    {pal.overlay}安装命令: sudo apt install -y sshpass{pal.rst}")
        try:
            ans = input("  是否改用交互式 SSH 手动输密码? [Y/n] › ").strip().lower()
        except EOFError:
            return 1
        if ans in ("", "y", "yes"):
            return subprocess.call(ssh_cmd)
        return 1

    # Pass password via pipe fd so it never appears in process argv (`ps`).
    rfd, wfd = os.pipe()
    try:
        os.write(wfd, (password + "\n").encode("utf-8"))
        os.close(wfd)
        wfd = -1
        cmd = [sshpass, "-d", str(rfd)] + ssh_cmd
        return subprocess.call(cmd, pass_fds=(rfd,))
    finally:
        if wfd >= 0:
            os.close(wfd)
        os.close(rfd)


def prompt_manual_ssh(cfg: Dict, pal: Palette) -> Optional[Dict]:
    print(f"\n  {pal.bold}{pal.peach}手动 SSH 连接{pal.rst}")
    print(f"  {pal.overlay}支持输入 IP，或 user@host[:port]{pal.rst}\n")
    try:
        raw_target = input("  主机地址 › ").strip()
        if not raw_target:
            print(f"  {pal.overlay}已取消。{pal.rst}")
            return None

        default_user = "robot"
        default_port = 22
        host = raw_target
        if "@" in host:
            default_user, host = host.split("@", 1)
        if ":" in host and host.count(":") == 1:
            host_part, port_part = host.rsplit(":", 1)
            if port_part.isdigit():
                host = host_part
                default_port = int(port_part)

        user = input(f"  用户名 [{default_user}] › ").strip() or default_user
        port_raw = input(f"  端口 [{default_port}] › ").strip()
        port = int(port_raw) if port_raw.isdigit() else default_port
        password = getpass.getpass("  密码 (留空使用密钥/手动输入) › ")
        x11_raw = input("  启用 X11 转发 (-Y)? [Y/n] › ").strip().lower()
        x11 = x11_raw in ("", "y", "yes")
        pol_raw = input("  Host Key 策略 [1=accept-new, 2=reset(同IP多系统)] (默认 1) › ").strip()
        policy = "reset" if pol_raw == "2" else "accept-new"

        preset = _normalize_preset(
            {
                "name": f"{user}@{host}",
                "host": host,
                "user": user,
                "port": port,
                "password": password,
                "description": "手动连接",
                "host_key_policy": policy,
                "x11_forward": x11,
                "ros1_set_master": True,
                "color": "peach",
            }
        )

        save_ans = input("  是否保存为自定义预设? [y/N] › ").strip().lower()
        if save_ans in ("y", "yes"):
            name = input(f"  预设名称 [{host}] › ").strip() or host
            desc = input("  备注说明 (可选) › ").strip()
            preset["name"] = name
            preset["description"] = desc
            cfg.setdefault("presets", []).append(preset)
            saved = save_config(cfg)
            print(f"  {pal.green}✓ 已保存到 {saved}{pal.rst}\n")
        return preset
    except (EOFError, KeyboardInterrupt):
        print(f"\n  {pal.overlay}已取消。{pal.rst}")
        return None


# ---------------------------------------------------------------------------
# Preset Manager
# ---------------------------------------------------------------------------

def _prompt_preset_fields(pal: Palette, existing: Optional[Dict] = None) -> Optional[Dict]:
    ex = existing or {}
    try:
        name = input(f"  名称 [{ex.get('name', '')}] › ").strip() or ex.get("name", "")
        host = input(f"  主机 IP/域名 [{ex.get('host', '192.168.1.102')}] › ").strip() or ex.get("host", "192.168.1.102")
        if not name or not host:
            print(f"  {pal.red}名称和主机不能为空。{pal.rst}")
            return None
        user = input(f"  用户名 [{ex.get('user', 'robot')}] › ").strip() or ex.get("user", "robot")
        port_s = input(f"  端口 [{ex.get('port', 22)}] › ").strip()
        port = int(port_s) if port_s.isdigit() else int(ex.get("port", 22))
        pw_hint = " (留空保持原密码)" if existing and ex.get("password") else " (留空使用密钥/手动输入)"
        pw_in = getpass.getpass(f"  密码{pw_hint} › ")
        password = ex.get("password", "") if (pw_in == "" and existing) else pw_in
        desc = input(f"  备注 [{ex.get('description', '')}] › ").strip()
        if desc == "" and existing:
            desc = ex.get("description", "")
        pol_def = ex.get("host_key_policy", "accept-new")
        pol_in = input(f"  Host Key 策略 (reset / accept-new / ask) [{pol_def}] › ").strip().lower()
        policy = pol_in if pol_in in ("reset", "accept-new", "ask") else pol_def
        x11_def = "Y" if ex.get("x11_forward", True) else "n"
        x11_in = input(f"  X11 转发 [{x11_def}] › ").strip().lower()
        x11 = ex.get("x11_forward", True) if x11_in == "" else (x11_in in ("y", "yes"))
        col_def = ex.get("color", "sapphire")
        col_in = input(f"  颜色 (mauve/blue/sapphire/teal/green/peach/pink) [{col_def}] › ").strip().lower() or col_def

        return _normalize_preset(
            {
                "name": name,
                "host": host,
                "user": user,
                "port": port,
                "password": password,
                "description": desc,
                "host_key_policy": policy,
                "x11_forward": x11,
                "ros1_set_master": bool(ex.get("ros1_set_master", True)),
                "color": col_in,
            }
        )
    except (EOFError, KeyboardInterrupt):
        print(f"\n  {pal.overlay}已取消。{pal.rst}")
        return None


def manage_presets(cfg: Dict, pal: Palette) -> None:
    while True:
        presets: List[Dict] = cfg.setdefault("presets", [])
        print(f"\n  {pal.bold}{pal.mauve}RSSH 预设管理{pal.rst}  {pal.overlay}({config_path()}){pal.rst}")
        print(f"  {pal.border}{'─' * 56}{pal.rst}")
        if not presets:
            print(f"  {pal.overlay}  (暂无预设){pal.rst}")
        else:
            for i, p in enumerate(presets, 1):
                pw_mask = "已设密码" if p.get("password") else "密钥/手动"
                port_s = f":{p['port']}" if p.get("port", 22) != 22 else ""
                print(
                    f"  {pal.by_name(p.get('color', 'blue'))}[{i}]{pal.rst} "
                    f"{pal.bold}{p['name']}{pal.rst}  "
                    f"{pal.subtext}{p['user']}@{p['host']}{port_s}{pal.rst}  "
                    f"{pal.overlay}({pw_mask} · {p.get('host_key_policy', 'accept-new')}){pal.rst}"
                )
        print(f"  {pal.border}{'─' * 56}{pal.rst}")
        print(f"  {pal.green}[a]{pal.rst} 新增  {pal.blue}[e]{pal.rst} 编辑  {pal.red}[d]{pal.rst} 删除  {pal.overlay}[q] 返回菜单{pal.rst}")
        try:
            cmd = input("\n  操作 › ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return

        if cmd in ("", "q", "0"):
            return
        elif cmd == "a":
            p = _prompt_preset_fields(pal)
            if p:
                presets.append(p)
                save_config(cfg)
                print(f"  {pal.green}✓ 已新增预设: {p['name']}{pal.rst}")
        elif cmd == "e":
            idx_s = input("  要编辑的编号 › ").strip()
            if idx_s.isdigit() and 1 <= int(idx_s) <= len(presets):
                i = int(idx_s) - 1
                p = _prompt_preset_fields(pal, presets[i])
                if p:
                    presets[i] = p
                    save_config(cfg)
                    print(f"  {pal.green}✓ 已更新预设: {p['name']}{pal.rst}")
            else:
                print(f"  {pal.red}编号无效。{pal.rst}")
        elif cmd == "d":
            idx_s = input("  要删除的编号 › ").strip()
            if idx_s.isdigit() and 1 <= int(idx_s) <= len(presets):
                removed = presets.pop(int(idx_s) - 1)
                save_config(cfg)
                print(f"  {pal.yellow}✓ 已删除预设: {removed['name']}{pal.rst}")
            else:
                print(f"  {pal.red}编号无效。{pal.rst}")


# ---------------------------------------------------------------------------
# Action Execution
# ---------------------------------------------------------------------------

def execute_item(item: MenuItem, cfg: Dict, ros: RosEnv, pal: Palette, emit_path: Optional[str]) -> int:
    # Clear the TUI frame cleanly before printing final action status / launching SSH
    if sys.stdout.isatty():
        sys.stdout.write("\x1b[2J\x1b[H")
        sys.stdout.flush()

    if item.kind == "keep_local":
        detail = ""
        if ros.mode == "ros2":
            parts = [f"ROS 2 {ros.distro}" if ros.distro else "ROS 2"]
            if ros.rmw_short:
                parts.append(ros.rmw_short)
            detail = " · ".join(parts)
        print_compact_status(pal, "●", "green", "保持本机网络", detail)
        return 0

    if item.kind == "ros1_local":
        port = int(cfg.get("ros1_master_port", 11311))
        exports = {
            "ROS_HOSTNAME": "localhost",
            "ROS_MASTER_URI": f"http://localhost:{port}",
        }
        emit_shell_exports(emit_path, exports)
        print_compact_status(pal, "●", "green", "ROS 1 本地主机调试", f"ROS_MASTER_URI={exports['ROS_MASTER_URI']}")
        return 0

    if item.kind == "ros1_slave":
        master_ip = cfg.get("ros1_master_ip", "192.168.1.102")
        port = int(cfg.get("ros1_master_port", 11311))
        fallback = cfg.get("ros1_default_local_ip", "192.168.1.100")
        local_ip, matched = pick_local_ip_for_target(master_ip, fallback)
        exports = {
            "ROS_HOSTNAME": local_ip,
            "ROS_MASTER_URI": f"http://{master_ip}:{port}",
        }
        emit_shell_exports(emit_path, exports)
        if not matched:
            print(f"  {pal.yellow}⚠ 未检测到与 {master_ip} 同网段 IP，使用 {local_ip}{pal.rst}")
        print_compact_status(
            pal,
            "●",
            "teal",
            "ROS 1 本地从机调试",
            f"HOST={local_ip}  MASTER={exports['ROS_MASTER_URI']}",
        )
        return 0

    if item.kind == "preset" and item.preset:
        p = item.preset
        if ros.mode == "ros1" and p.get("ros1_set_master", True):
            port = int(cfg.get("ros1_master_port", 11311))
            emit_shell_exports(
                emit_path,
                {
                    "ROS_HOSTNAME": "localhost",
                    "ROS_MASTER_URI": f"http://{p['host']}:{port}",
                },
            )
        return launch_ssh(p, pal)

    if item.kind == "manual":
        preset = prompt_manual_ssh(cfg, pal)
        if not preset:
            return 0
        if ros.mode == "ros1" and preset.get("ros1_set_master", True):
            port = int(cfg.get("ros1_master_port", 11311))
            emit_shell_exports(
                emit_path,
                {
                    "ROS_HOSTNAME": "localhost",
                    "ROS_MASTER_URI": f"http://{preset['host']}:{port}",
                },
            )
        return launch_ssh(preset, pal)

    return 0


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

def cmd_status(cfg: Dict, ros: RosEnv, pal: Palette) -> int:
    local_ips = detect_local_ipv4s()
    print(f"\n  {pal.bold}{pal.mauve}RSSH 状态{pal.rst}  {pal.overlay}v{APP_VERSION}{pal.rst}")
    print(f"  配置文件 : {config_path()}")
    print(f"  本机 IP  : {', '.join(local_ips) if local_ips else '无'}")
    print(f"  ROS 模式 : {ros.mode} ({ros.distro or '未设置'}, 来源: {ros.source})")
    if ros.mode == "ros2":
        print(f"  DDS/RMW  : {ros.rmw_short or '默认'}  DOMAIN_ID={ros.domain_id or '默认'}")
    elif ros.mode == "ros1":
        print(f"  ROS 1    : MASTER={ros.master_uri or '未设置'}  HOST={ros.hostname or '未设置'}")
    print(f"  sshpass  : {'已安装' if shutil.which('sshpass') else '未安装 (sudo apt install sshpass)'}")
    timeout_s = float(cfg.get("probe_timeout_ms", 250)) / 1000.0
    print("\n  预设主机:")
    for p in cfg.get("presets", []):
        port = int(p.get("port", 22))
        ok = probe_tcp(p["host"], port, timeout_s=timeout_s)
        dot = f"{pal.green}● 在线{pal.rst}" if ok else f"{pal.overlay}○ 离线{pal.rst}"
        pw = "密码" if p.get("password") else "密钥"
        print(f"    {dot}  {pal.bold}{p['name']:<12}{pal.rst}  {p['user']}@{p['host']}:{port}  [{pw} / {p.get('host_key_policy')}]")
    print("")
    return 0


def cmd_list(cfg: Dict, pal: Palette) -> int:
    presets = cfg.get("presets", [])
    if not presets:
        print("暂无预设。")
        return 0
    for i, p in enumerate(presets, 1):
        pw = "密码" if p.get("password") else "密钥"
        desc = f"  - {p['description']}" if p.get("description") else ""
        print(f"{i}. {p['name']} ({p['user']}@{p['host']}:{p.get('port', 22)}) [{pw}]{desc}")
    return 0


def cmd_connect(name: str, cfg: Dict, ros: RosEnv, pal: Palette, emit_path: Optional[str]) -> int:
    needle = name.strip().lower()
    for p in cfg.get("presets", []):
        if p["name"].lower() == needle:
            if ros.mode == "ros1" and p.get("ros1_set_master", True):
                port = int(cfg.get("ros1_master_port", 11311))
                emit_shell_exports(
                    emit_path,
                    {
                        "ROS_HOSTNAME": "localhost",
                        "ROS_MASTER_URI": f"http://{p['host']}:{port}",
                    },
                )
            return launch_ssh(p, pal)
    print(f"未找到预设: {name}", file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rssh",
        description="RSSH — Portable Catppuccin SSH & ROS 1/2 Terminal Launcher",
    )
    parser.add_argument("--version", action="version", version=f"rssh {APP_VERSION}")
    parser.add_argument("--emit-shell", dest="emit_shell", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--no-color", action="store_true", help="禁用彩色输出")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--ros1", action="store_true", help="强制使用 ROS 1 菜单模式")
    mode_group.add_argument("--ros2", action="store_true", help="强制使用 ROS 2 菜单模式")
    mode_group.add_argument("--no-ros", action="store_true", help="强制隐藏 ROS 信息")
    mode_group.add_argument("--auto", action="store_true", help="自动检测 ROS 环境")

    sub = parser.add_subparsers(dest="command")
    sub.add_parser("menu", help="打开交互式菜单（默认）")
    sub.add_parser("list", help="列出所有主机预设")
    sub.add_parser("status", help="显示本机网络、ROS 环境与主机在线状态")
    sub.add_parser("add", help="新增自定义主机预设")
    p_rm = sub.add_parser("rm", help="删除指定名称的主机预设")
    p_rm.add_argument("name", help="预设名称")
    p_conn = sub.add_parser("connect", help="直接连接指定预设")
    p_conn.add_argument("name", help="预设名称")
    sub.add_parser("config", help="显示配置文件路径")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    pal = make_palette(force_no_color=args.no_color)
    cfg = load_config()

    cli_override: Optional[str] = None
    if args.ros1:
        cli_override = "ros1"
    elif args.ros2:
        cli_override = "ros2"
    elif args.no_ros:
        cli_override = "none"
    elif args.auto:
        cli_override = None
        cfg["ros_mode"] = "auto"

    ros = detect_ros(cfg.get("ros_mode", "auto"), cli_override=cli_override)

    cmd = args.command or "menu"
    if cmd == "list":
        return cmd_list(cfg, pal)
    if cmd == "status":
        return cmd_status(cfg, ros, pal)
    if cmd == "config":
        print(config_path())
        return 0
    if cmd == "connect":
        return cmd_connect(args.name, cfg, ros, pal, args.emit_shell)
    if cmd == "add":
        p = _prompt_preset_fields(pal)
        if not p:
            return 1
        cfg.setdefault("presets", []).append(p)
        save_config(cfg)
        print(f"  {pal.green}✓ 已新增预设: {p['name']}{pal.rst}")
        return 0
    if cmd == "rm":
        presets = cfg.get("presets", [])
        new_presets = [p for p in presets if p["name"].lower() != args.name.lower()]
        if len(new_presets) == len(presets):
            print(f"未找到预设: {args.name}", file=sys.stderr)
            return 1
        cfg["presets"] = new_presets
        save_config(cfg)
        print(f"  {pal.yellow}✓ 已删除预设: {args.name}{pal.rst}")
        return 0

    # Interactive menu loop (returns to menu after preset management)
    while True:
        item, action = run_interactive_menu(cfg, ros, pal)
        if action == "manage":
            if sys.stdout.isatty():
                sys.stdout.write("\x1b[2J\x1b[H")
                sys.stdout.flush()
            manage_presets(cfg, pal)
            continue
        if action == "skip" or item is None:
            if sys.stdout.isatty():
                sys.stdout.write("\x1b[2J\x1b[H")
                sys.stdout.flush()
            detail = ""
            if ros.mode == "ros2":
                parts = [f"ROS 2 {ros.distro}" if ros.distro else "ROS 2"]
                if ros.rmw_short:
                    parts.append(ros.rmw_short)
                detail = " · ".join(parts)
            elif ros.mode == "ros1":
                detail = f"ROS 1 {ros.distro}" if ros.distro else "ROS 1"
            print_compact_status(pal, "●", "overlay", "已跳过 · 保持默认环境", detail)
            return 0
        return execute_item(item, cfg, ros, pal, args.emit_shell)


if __name__ == "__main__":
    raise SystemExit(main())
