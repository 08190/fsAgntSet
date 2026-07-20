# 部署方案 v1.3

> 基于 v1.2 更新，反映 2026-05-31 实际部署状态。

## 环境要求

- Windows 11 Home + WSL 2 (Ubuntu)
- Python 3.12.3 (WSL 内)
- Node.js v22+ / npm (WSL 内)
- bubblewrap 0.9.0 + socat
- Claude Code CLI v2.1.144 (WSL)
- Docker Desktop v29.4.0 (可选，当前未使用)

## 部署步骤与完成状态

### Day 0: 飞书接入验证 — 已完成

1. [x] 飞书开放平台创建自建应用 (`cli_aa86faf8b6f91bb5`)
2. [x] 开启机器人能力 + 订阅 `im.message.receive_v1` 事件
3. [x] WS 长连接验证 (lark-oapi SDK)
4. [x] 飞书 API 连通性测试 (`tests/feishu_check.py`)

### Day 1: WSL 环境加固 — 部分完成

1. [x] 安装依赖: `bubblewrap socat python3-pip nodejs npm`
2. [x] 创建 `claude-runner` 低权限用户 (uid=999)
3. [x] 配置项目白名单 (`demo-project`, `sysElePaper`)
4. [ ] **`/etc/wsl.conf` 加固** — 当前 `automount.enabled=true`, `interop.enabled=true`，应改为 `false`
5. [ ] WSL 网络模式检查（禁止 mirrored）

### Day 2: Session Server 部署 — 已完成

1. [x] 部署 `/usr/local/bin/claude-bridge-run-job` 脚本
2. [x] 部署 `/usr/local/bin/claude-bridge-prepare-workspace` 脚本
3. [x] 部署 `/usr/local/bin/claude-bridge-apply-patch` 脚本
4. [x] 部署 `/usr/local/bin/claude-bridge-network-check` 脚本
5. [x] 创建 `/etc/claude-bridge/secrets.env`（实际凭证已配置）
6. [x] 配置 `allowed-users.json`
7. [x] 部署 Python server 代码到 `/srv/claude-bridge/server/`
8. [x] 创建 Python venv + 安装依赖 (fastapi, lark-oapi, uvicorn, jinja2 等)
9. [ ] **sudoers 配置**: `/etc/sudoers.d/claude-bridge` 需确认

### Day 3: 全链路测试 — 进行中

1. [x] 启动 Session Server 成功（历史记录有 20+ session）
2. [ ] 验证 Windows 主目录不可见 (`automount=false` 未设置)
3. [x] pip 正常工作（venv 内已安装所有依赖）
4. [x] 本地触发测试通过（`POST /local/run`）
5. [x] 飞书触发测试通过（有 feishu source 的 session 记录）
6. [ ] 验证 VSCode WebSocket 连接
7. [ ] Session Server 自启服务 (systemd)

### Day 4: 加固 + 清理 — 待开始

1. [ ] WSL `wsl.conf` 加固 (`automount=false`, `interop=false`)
2. [ ] systemd service 配置 (`claude-bridge.service`)
3. [ ] cron 清理任务配置
4. [ ] VHDX compact 脚本

### Day 5+: 功能增强 — 待开始

1. [ ] 自由对话模式（去掉 `/cc` 前缀限制）
2. [ ] 飞书文件发送 / 下载链接功能
3. [ ] 飞书卡片消息（富文本输出）
4. [ ] 长任务进度推送
5. [ ] 多用户并发支持

## 关键路径

| 组件 | 路径 | 状态 |
| ---- | ---- | ---- |
| Session Server 代码 | `/srv/claude-bridge/server/` | 已部署 |
| Python venv | `/srv/claude-bridge/.venv/` | 已创建 |
| Runner 脚本 | `/usr/local/bin/claude-bridge-run-job` | 已部署 |
| Workspace 准备脚本 | `/usr/local/bin/claude-bridge-prepare-workspace` | 已部署 |
| Patch 应用脚本 | `/usr/local/bin/claude-bridge-apply-patch` | 已部署 |
| 网络检查脚本 | `/usr/local/bin/claude-bridge-network-check` | 已部署 |
| Secrets | `/etc/claude-bridge/secrets.env` | 已配置 |
| 用户白名单 | `/srv/claude-bridge/config/allowed-users.json` | 已配置 |
| Workspace 目录 | `/srv/claude-bridge/workspaces/` | 已使用 |
| Session 日志 | `/srv/claude-bridge/sessions/` | 已有 20+ 条 |
| 项目目录 | `/home/ethanliu/projects/` | demo-project, sysElePaper |

## 飞书命令格式

```bash
/cc <项目名> <任务描述>

/cc demo-project 总结项目结构，不修改文件
/cc sysElePaper 修复 tests/test_x.py 中失败的单元测试
```

## VSCode 插件连接

```typescript
const token = '<BRIDGE_LOCAL_TOKEN>';
const ws = new WebSocket(`ws://127.0.0.1:8787/vscode/ws?token=${token}`);
```

## Web 对话查看器

浏览器访问 `http://127.0.0.1:8787/view` 可查看所有 session 及其对话详情。
