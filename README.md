# RSSH — 轻量级 SSH 与 ROS 1/2 终端启动器

![Python](https://img.shields.io/badge/Python-3.8%2B-89b4fa?style=flat-square)
![ROS](https://img.shields.io/badge/ROS-Noetic%20%7C%20Humble%20%7C%20Jazzy-94e2d5?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-cba6f7?style=flat-square)

面向机器人开发者的零依赖 SSH 快捷远程与 ROS 网络启动菜单。使用 Catppuccin Mocha 配色，适配 **Ubuntu 20.04 (ROS 1 Noetic)**、**Ubuntu 22.04 (ROS 2 Humble)** 与 **Ubuntu 24.04 (ROS 2 Jazzy)**。

## 界面预览

ROS 2 环境（自动识别 `RMW_IMPLEMENTATION` / `ROS_DOMAIN_ID`，不写入废弃的 ROS 1 变量）：

```text
  ██████╗ ███████╗███████╗██╗  ██╗
  ██╔══██╗██╔════╝██╔════╝██║  ██║   Remote SSH Launcher
  ██████╔╝███████╗███████╗███████║   ROS 1 / ROS 2  ·  v1.0.0
  ██╔══██╗╚════██║╚════██║██╔══██║
  ██║  ██║███████║███████║██║  ██║
  ╚═╝  ╚═╝╚══════╝╚══════╝╚═╝  ╚═╝

  ╭─ RSSH · 环境 ──────────────────────────────────────────────────────────────╮
  │  ● user@laptop  │  192.168.1.104                   ◆ ROS 2 humble (zenoh)  │
  ├────────────────────────────────────────────────────────────────────────────┤
  │   [1]  远程 Robot-A     示例主机 A · robot@192.168.1.102           ● 在线  │
  │ ❯ [2]  保持本机网络     跳过连接 · 保持当前默认环境                  默认  │
  │   [3]  远程 Robot-B     示例主机 B · robot@192.168.1.102           ● 在线  │
  │   [4]  手动 SSH         临时输入主机、用户名与密码                         │
  ├────────────────────────────────────────────────────────────────────────────┤
  │  ↑↓ 选择 · Enter 确认 · 数字 直达 · Esc 跳过 · a 预设 · r 刷新             │
  ╰────────────────────────────────────────────────────────────────────────────╯
```

ROS 1 环境（额外提供本地主机 / 从机调试模式）：

```text
  ╭─ RSSH · 环境 ──────────────────────────────────────────────────────────────╮
  │  ● user@laptop  │  192.168.1.104                           ◆ ROS 1 noetic  │
  ├────────────────────────────────────────────────────────────────────────────┤
  │ ❯ [1]  本地主机调试     localhost:11311                              默认  │
  │   [2]  本地从机调试     本机IP → 192.168.1.102:11311                       │
  │   [3]  远程 Robot-A     示例主机 A · robot@192.168.1.102           ● 在线  │
  │   [4]  远程 Robot-B     示例主机 B · robot@192.168.1.102           ● 在线  │
  │   [5]  手动 SSH         临时输入主机、用户名与密码                         │
  ├────────────────────────────────────────────────────────────────────────────┤
  │  ↑↓ 选择 · Enter 确认 · 数字 直达 · Esc 跳过 · a 预设 · r 刷新             │
  ╰────────────────────────────────────────────────────────────────────────────╯
```

## 核心特性

- **开终端自动弹出**（无倒计时、无阻塞）：
  - 仅在交互式本地 TTY 触发，自动跳过 SSH 登录会话、`bash -i -c` 和非交互脚本
  - 可随时通过 `Esc` / `Enter`（默认高亮项）/ `0` / `q` 快速跳过，保持默认网络环境
  - 跳过后想再连接，当前终端直接输入 `rssh` 即可重新唤起
- **环境零污染 & 易移植**：
  - 程序与配置独立存放在 `~/.local/share/rssh/` 与 `~/.config/rssh/config.json`（权限 `0600`）
  - `~/.bashrc` 中仅写入 3 行 `# >>> rssh >>>` 引导块，安装前自动备份，卸载干净无残留
- **安全与零依赖**：
  - 仅使用 Python 3.8+ 标准库，不依赖 `gum`/`fzf`/`ifconfig`
  - 密码仅存储在本地 `0600` 权限配置文件中，并通过 `sshpass -d <fd>` 管道传递，不出现在 `ps` 进程列表中
- **双模式交互 & 在线探测**：
  - 同时支持 **方向键 (`↑↓`/`jk`) + `Enter`** 与 **数字键 `1`~`9` 直达**
  - 后台并发 TCP 探测目标 SSH 端口（默认超时 `250ms`），实时显示 `● 在线` / `○ 离线`
  - 内置自定义预设管理（按 `a` 或运行 `rssh add`）
- **ROS 1 / ROS 2 自动适配**：
  - 使用 `ip -4` 自动匹配目标网段本机 IP（无 `ip` 命令时自动回退 Python 探测）
  - ROS 2 模式自动识别 `humble` / `jazzy` 等版本及 `RMW_IMPLEMENTATION` / `ROS_DOMAIN_ID`（兼容 `dds-switch`）
  - ROS 1 模式支持切换 `ROS_HOSTNAME` / `ROS_MASTER_URI`（本机主机 / 本机从机调试）

## 环境要求

- Linux / WSL（Bash 4.0+）
- `python3`（3.8+，Ubuntu 默认已安装）
- `openssh-client`（`ssh` / `ssh-keygen`）
- `sshpass`（可选，仅在使用密码自动登录时需要）：
  ```bash
  sudo apt install -y sshpass
  ```

## 一键安装

> 上传到你自己的 GitHub 仓库后，将下面命令中的 `<USER>/<REPO>` 替换为你的用户名和仓库名（如 `alice/rssh`）。

### 方式一：`git clone` 安装（推荐）

```bash
git clone https://github.com/<USER>/<REPO>.git rssh
cd rssh
./install.sh
```

### 方式二：`wget` 一键远程安装

```bash
wget -qO- https://raw.githubusercontent.com/<USER>/<REPO>/main/install.sh | RSSH_REPO=<USER>/<REPO> bash
```

### 方式三：`curl` 一键远程安装

```bash
curl -fsSL https://raw.githubusercontent.com/<USER>/<REPO>/main/install.sh | RSSH_REPO=<USER>/<REPO> bash
```

### 安装选项

| 参数 / 环境变量 | 说明 |
| --- | --- |
| `--no-auto` / `RSSH_NO_AUTO=1` | 安装后不在新终端自动弹出（写入 `auto_popup: false`） |
| `--alias-sb` / `RSSH_ALIAS_SB=1` | 额外添加 `alias sb='rssh'` 兼容旧习惯 |
| `--branch <name>` / `RSSH_BRANCH=<name>` | 远程安装时指定分支或标签（默认 `main`） |
| `--check` | 仅检查依赖环境，不执行安装 |

例如远程安装并关闭自动弹出：

```bash
wget -qO- https://raw.githubusercontent.com/<USER>/<REPO>/main/install.sh | RSSH_REPO=<USER>/<REPO> RSSH_NO_AUTO=1 bash
```

## 快速开始与配置

首次安装会生成 `~/.config/rssh/config.json`（权限 `0600`），模板如下：

```json
{
  "version": 1,
  "auto_popup": true,
  "ros_mode": "auto",
  "ros1_master_ip": "192.168.1.102",
  "ros1_master_port": 11311,
  "ros1_default_local_ip": "192.168.1.100",
  "probe_online": true,
  "probe_timeout_ms": 250,
  "presets": [
    {
      "name": "Robot-A",
      "host": "192.168.1.102",
      "user": "robot",
      "port": 22,
      "password": "",
      "description": "示例主机 A（密钥或密码登录）",
      "host_key_policy": "accept-new",
      "x11_forward": true,
      "ros1_set_master": true,
      "color": "mauve"
    }
  ]
}
```

### 字段说明

- `auto_popup`：`true` 开启新终端自动弹出，`false` 仅手动输入 `rssh` 打开
- `ros_mode`：
  - `auto`（默认）：先读 `ROS_VERSION` / `ROS_DISTRO`，再扫描 `/opt/ros/*`
  - `ros1` / `ros2` / `none`：强制指定模式
- `host_key_policy`：
  - `accept-new`（推荐）：自动接受新主机密钥，拒绝已变化密钥
  - `reset`：连接前自动清理 `known_hosts` 并忽略密钥校验（适合同 IP 双系统 / 刷机切换）
  - `ask`：使用 OpenSSH 默认校验
- `password`：留空时使用 SSH 密钥登录或交互式输入密码；填写后需安装 `sshpass`
- `x11_forward`：是否开启 `-Y` X11 图形转发

## 快捷键（交互菜单内）

| 按键 | 功能 |
| --- | --- |
| `↑` / `↓` 或 `k` / `j` | 上下移动高亮项 |
| `Home` / `End` 或 `g` / `G` | 跳到首项 / 末项 |
| `Enter` | 确认执行当前高亮项（默认停在安全项，直接按即跳过） |
| `1` ~ `9` | 直接执行对应编号选项（免回车） |
| `Esc` / `q` / `0` | 跳过菜单，保持当前默认环境 |
| `a` | 打开预设管理（新增 / 编辑 / 删除） |
| `r` | 重新探测各主机在线状态 |

## 常用命令

```bash
rssh                  # 打开交互式菜单
rssh connect Robot-A  # 直接连接指定预设（不区分大小写）
rssh list             # 列出所有主机预设
rssh status           # 查看本机 IP、ROS 环境、sshpass 与预设在线状态
rssh add              # 交互式新增自定义预设
rssh rm Robot-A       # 删除指定预设
rssh config           # 打印配置文件路径
rssh --ros1           # 临时以 ROS 1 模式打开菜单
rssh --ros2           # 临时以 ROS 2 模式打开菜单
rssh --no-ros         # 临时隐藏 ROS 信息
rssh --no-color       # 禁用 ANSI 彩色输出
rssh --version        # 显示版本号
```

## 常见问题（FAQ）

**1. 临时开一个不想弹出菜单的终端 / 脚本怎么办？**
设置环境变量即可跳过当次自动弹出：
```bash
RSSH_NO_AUTO=1 bash -i
```
若想永久关闭，将 `~/.config/rssh/config.json` 中的 `"auto_popup"` 改为 `false`。

**2. 跳过后又想连接远端主机怎么办？**
直接在当前终端输入 `rssh` 重新唤起菜单，或输入 `rssh connect <预设名>` 直连。

**3. 提示“未安装 sshpass”怎么办？**
运行 `sudo apt install -y sshpass`，或者将预设的 `password` 留空改为 SSH 密钥免密登录。

**4. 在无 `ifconfig` 的 Ubuntu 24.04 (ROS 2 Jazzy) 上能用吗？**
可以。工具使用 `ip -4`（并在缺失时自动回退 Python socket 探测），不依赖 `net-tools`。

## 项目目录结构

```text
rssh/
├── bin/
│   └── rssh.py           # 核心 TUI 菜单、配置管理、ROS 探测与 SSH 启动器
├── shell/
│   └── rssh.sh           # Bash 集成脚本（环境变量导出、Tab 补全、自动弹出守卫）
├── tests/
│   └── test_rssh.py      # 单元测试
├── .github/workflows/
│   └── ci.yml            # GitHub Actions CI（Python 3.8 / 3.10 / 3.12）
├── config.example.json   # 配置文件模板
├── install.sh            # 一键安装脚本（支持本地克隆 & wget/curl 远程安装）
├── uninstall.sh          # 一键卸载脚本
├── LICENSE               # MIT License
└── README.md             # 使用说明
```

## 卸载

```bash
./uninstall.sh                  # 移除程序与 ~/.bashrc 引导块，保留配置
./uninstall.sh --purge-config   # 连同 ~/.config/rssh 一并删除
```

## 开源许可

[MIT License](LICENSE)
