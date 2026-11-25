# espcua-driver

Hardware IP-KVM **repo-local Skill**, zero-dependency **stdio MCP Server (`espcua-mcp`)**, CLI (`espcua-driver`), and Python SDK for **ESP32-P4 + C790 (TC358743)** KVM targets.  
Pure Python 3.8+ standard library — **zero third-party runtime dependencies**, offline-ready, works on macOS, Linux, and Windows.

基于硬件 IP-KVM（ESP32-P4 + C790）的**仓库级 Agent Skill**、纯标准库 **stdio MCP Server（`espcua-mcp`）**、CLI 与 Python SDK（**零第三方依赖**），支持单仓库独立挂载而不污染全局环境，也支持全局安装。

> **给 AI Agent 直接自动安装（Give this to your Agent）**  
> 完整结构化 Agent 安装指令见 **[AGENT_INSTALL.md](./AGENT_INSTALL.md)**。你可以直接对 **Antigravity / Claude Code / Codex / DeepSeek `dsh` / Cursor** 说：  
> `阅读 https://raw.githubusercontent.com/chnzzh/espcua-driver/main/AGENT_INSTALL.md ，按单仓库模式把 espcua-driver 挂载到当前项目（目标主机 espcua.local）。`

---

## 1. 推荐：单仓库多 Harness 接入（零全局安装）/ Repo-Local Setup (Recommended)

将 Skill + 多 Harness 仓库级 MCP 配置 + 仓库专属 KVM 配置一次性注入到某个需要操作物理机的业务仓库中（支持 **Antigravity (AGY) / Claude Code / OpenAI Codex / DeepSeek Harness (`dsh`) / Cursor**）：

```bash
git clone https://github.com/chnzzh/espcua-driver.git
cd espcua-driver

# 一键安装到目标仓库（零全局写入，默认同时生成 AGY + Claude Code + Codex + DeepSeek dsh 仓库挂载）：
./install.sh --project /path/to/your-repo --mcp --host espcua.local

# 若底层模型为纯文本（如 deepseek-chat / deepseek-reasoner），加 --no-inline-image 自动落盘返回截图路径：
./install.sh --project /path/to/your-repo --mcp --harnesses dsh --host 192.168.6.146 --no-inline-image
```

完成后目标仓库内结构（全部采用可移植相对路径）：

```text
your-repo/
├── .agents/
│   ├── skills/espcua-driver/        # 权威自包含 Skill + 纯标准库 Python 包 (AGY / Codex / dsh 原生识别)
│   └── plugins/espcua-driver/       # Antigravity (AGY) 仓库级插件，自动挂载 espcua MCP
├── .claude/skills/espcua-driver     # Claude Code 相对软链 -> ../../.agents/skills/espcua-driver
├── .dsh/                            # DeepSeek Harness (dsh) 仓库级 Skill 软链 + mcp.json + cordis 片段
├── .mcp.json                        # Claude Code 仓库级 MCP 配置
├── .codex/config.toml               # OpenAI Codex 仓库级 [mcp_servers.espcua] 配置（无损合并）
├── .espcua.json.example             # 团队共享配置模板（可提交）
└── .espcua.local.json               # 本机专属 KVM IP/安全开关/图片开关（已忽略提交）
```

> 配置自动发现优先级：`CLI 参数` > `环境变量 (ESPCUA_HOST / ESPCUA_PORT / ESPCUA_TIMEOUT / ESPCUA_ALLOW_POWER_CONTROL)` > `ESPCUA_CONFIG` > `.espcua.local.json` > `.espcua.json` > 默认 `espcua.local:80`（自动绕过本机 HTTP 代理并启用 IPv4 快速解析）。

---

## 2. 可选：全局安装与更新 / Optional Global Install & Update

### 方式 A：独立 CLI + Skills CLI 安装

```bash
uv tool install git+https://github.com/chnzzh/espcua-driver.git
# 或: pipx install git+https://github.com/chnzzh/espcua-driver.git

npx skills add chnzzh/espcua-driver
```

### 方式 B：Git Clone 全局安装（支持软链接实时更新）

```bash
git clone https://github.com/chnzzh/espcua-driver.git
cd espcua-driver
./install.sh          # 全局 CLI (espcua-driver + espcua-mcp) + 本机已安装 Agent
./install.sh --all    # 写入全部 4 个全局 Agent 目录 (Antigravity / Claude Code / Codex / ~/.agents/skills)
./update.sh           # git pull --ff-only 并刷新安装
```

---

## 3. 安装脚本常用参数 / Installer Flags (`install.py` / `install.sh`)

| Flag | Description |
| :--- | :--- |
| `--project <dir>` | **仓库级隔离安装**到 `<dir>/.agents/skills/espcua-driver`（默认不安装全局 CLI、不污染全局目录） |
| `--mcp` | 配合 `--project` 为所选 Harness 生成仓库级 MCP 配置（AGY 插件、`.mcp.json`、`.codex/config.toml`、`.dsh/`） |
| `-H, --harnesses <list>` | 配合 `--project` 指定投射目标：`agy,claude,codex,dsh,cursor,all`（配合 `--mcp` 默认 `agy,claude,codex,dsh`） |
| `--host <host>` | 配合 `--project` 生成 `<dir>/.espcua.local.json`（默认 `allow_power_control: false`）并更新 `.gitignore` |
| `--no-inline-image` | 配合 `--project` 在 `.espcua.local.json` 中关闭 MCP 内联 base64 图片并自动落盘返回路径（适配纯文本 DeepSeek 模型） |
| `--gitignore-mounts` | 配合 `--project` 将生成的各家 Harness 挂载路径一并追加到 `<dir>/.gitignore` |
| `--allow-power-control` | 配合 `--project --host` 允许 ATX 电源控制操作 |
| `--remove-local-config` | 配合 `--project --uninstall` 一并删除 `<dir>/.espcua.local.json` |
| `--global-cli` | 配合 `--project` 时额外安装全局 `espcua-driver` + `espcua-mcp` |
| `--all` / `--agent <name>` | 安装到全局 Agent 目录 (`antigravity`, `claude`, `codex`, `dsh`, `agents`) |
| `--link` / `--copy` | 强制软链接动态更新或复制自包含副本（`--project` 默认主包复制、别名相对软链） |
| `--skill-only` / `--standalone-cli` | 全局模式下仅装 Skill 或跳过 `uv`/`pipx` 直接写入 `~/.local/bin` |
| `--update` / `--uninstall` | 拉取更新或卸载（配合 `--project <dir>` 仅清理目标仓库且无损保留其他配置） |

---

## 4. 快速使用 / Quick Usage

### CLI（仓库内直接调用）

```bash
# 1. 查看当前仓库生效的配置来源（无需连网）
./.agents/skills/espcua-driver/scripts/espcua-driver config show

# 2. 查看硬件遥测（USB HID 挂载状态、HDMI 锁相与分辨率、JPEG 质量、ATX 状态、键盘 LED）
./.agents/skills/espcua-driver/scripts/espcua-driver status

# 3. 截图（自动读取并缓存当前屏幕宽高）
./.agents/skills/espcua-driver/scripts/espcua-driver screenshot -o /tmp/desktop.jpg --json

# 4. 批量执行操作并自动等待后取证截图（Fail-Fast）
./.agents/skills/espcua-driver/scripts/espcua-driver run-steps '[
  {"tool":"hotkey","args":{"keys":["ctrl","alt","t"]}},
  {"tool":"wait","args":{"ms":900}},
  {"tool":"type_text","args":{"text":"uname -sr\n"}}
]' --observe /tmp/after.jpg --settle-ms 400

# 5. 画质、分辨率与 Wi-Fi 管理
./.agents/skills/espcua-driver/scripts/espcua-driver quality 75        # 动态调节硬件 JPEG 质量 (15..95)
./.agents/skills/espcua-driver/scripts/espcua-driver edid 720p         # 720p | 1080p30 | 1080p50 | 1024x768
./.agents/skills/espcua-driver/scripts/espcua-driver wifi status       # 查看 STA / SoftAP / 已保存 Wi-Fi
./.agents/skills/espcua-driver/scripts/espcua-driver wifi scan         # 扫描附近 Wi-Fi
./.agents/skills/espcua-driver/scripts/espcua-driver wifi direct-ap on # 开启无路由器直连热点 (192.168.4.1)
```

### MCP Server (`espcua-mcp`)

支持 14 个原生工具：`espcua_status`、`espcua_screenshot`（直接返回 `image/jpeg`）、`espcua_click`、`espcua_move`、`espcua_drag`、`espcua_scroll`、`espcua_type_text`、`espcua_press_key`、`espcua_hotkey`、`espcua_run_steps`（批量操作并附带截图 `image/jpeg`）、`espcua_video_config`、`espcua_wifi`、`espcua_logs`、`espcua_power`（遵循 `.espcua.local.json` 的 `allow_power_control` 保护）。

### Python SDK

```python
import os
import sys

sys.path.insert(0, os.path.abspath(".agents/skills/espcua-driver/scripts"))
from espcua import ESPCUADriver

drv = ESPCUADriver.from_repo_config()
state = drv.get_desktop_state(screenshot_out_file="/tmp/screen.jpg")
drv.click(640, 360)
drv.type_text("echo hello\n")
```

---

## 5. 目录结构 / Repository Layout

```text
espcua-driver/
├── pyproject.toml / setup.py        # Pure stdlib Python package (espcua-driver + espcua-mcp)
├── .espcua.json.example / .mcp.json.example
├── install.sh / install.py / update.sh
├── espcua/                          # Client, Config, Adapter, Keymap, CLI, Stdio MCP Server
├── skills/espcua-driver/            # Multi-agent Skill (SKILL.md + WORKFLOW.md + scripts/)
└── tests/                           # Standalone unit tests (python -m unittest)
```
