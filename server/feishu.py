"""
飞书 WebSocket 集成。

独立线程 + 独立事件循环中的飞书 WS 长连接，
通过 asyncio.run_coroutine_threadsafe() 桥接到主事件循环。
"""

import asyncio
import json
import logging
import os
import re
import threading
from typing import Optional

from config import config
from session import session_mgr

logger = logging.getLogger("feishu")

# 模块级变量：飞书 WS 线程和事件循环
_feishu_loop: Optional[asyncio.AbstractEventLoop] = None
_feishu_thread: Optional[threading.Thread] = None


# ---------- tenant_access_token 获取 ----------

def _get_tenant_access_token() -> str:
    """获取飞书 tenant_access_token"""
    import requests

    if not config.feishu_app_id or not config.feishu_app_secret:
        logger.warning("飞书凭证未配置")
        return ""

    try:
        token_url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
        resp = requests.post(token_url, json={
            "app_id": config.feishu_app_id,
            "app_secret": config.feishu_app_secret,
        }, timeout=10)
        token_data = resp.json()
        access_token = token_data.get("tenant_access_token", "")
        if not access_token:
            logger.error(f"获取飞书 token 失败: {token_data}")
        return access_token
    except Exception as e:
        logger.error(f"获取飞书 token 异常: {e}")
        return ""


# ---------- 消息发送 ----------

def send_feishu_message(open_id: str, text: str) -> bool:
    """通过飞书 REST API 发送私聊文本消息"""
    import requests

    access_token = _get_tenant_access_token()
    if not access_token:
        return False

    try:
        msg_url = "https://open.feishu.cn/open-apis/im/v1/messages"
        params = {"receive_id_type": "open_id"}
        body = {
            "receive_id": open_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}),
        }
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        resp = requests.post(msg_url, params=params, json=body, headers=headers, timeout=10)
        data = resp.json()
        if data.get("code") == 0:
            return True
        else:
            logger.error(f"飞书发送消息失败: {data}")
            return False
    except Exception as e:
        logger.error(f"飞书发送消息异常: {e}")
        return False


def send_feishu_card(open_id: str, title: str, content: str,
                     status: str = "info") -> bool:
    """发送飞书卡片消息（富文本）"""
    import requests

    color_map = {"info": "blue", "success": "green",
                 "error": "red", "warning": "orange"}
    color = color_map.get(status, "blue")

    card = {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": title},
            "template": color,
        },
        "elements": [
            {"tag": "markdown", "content": content}
        ]
    }

    access_token = _get_tenant_access_token()
    if not access_token:
        return False

    try:
        body = {
            "receive_id": open_id,
            "msg_type": "interactive",
            "content": json.dumps(card),
        }
        resp = requests.post(
            "https://open.feishu.cn/open-apis/im/v1/messages",
            params={"receive_id_type": "open_id"},
            json=body,
            headers={"Authorization": f"Bearer {access_token}",
                     "Content-Type": "application/json"},
            timeout=10,
        )
        data = resp.json()
        if data.get("code") == 0:
            return True
        logger.error(f"飞书发送卡片失败: {data}")
        return False
    except Exception as e:
        logger.error(f"飞书发送卡片异常: {e}")
        return False


def send_feishu_file(open_id: str, file_path: str, file_name: str = "") -> bool:
    """上传文件到飞书并发送文件消息"""
    import requests

    if not os.path.exists(file_path):
        logger.error(f"文件不存在: {file_path}")
        return False

    if not file_name:
        file_name = os.path.basename(file_path)

    access_token = _get_tenant_access_token()
    if not access_token:
        return False

    try:
        upload_url = "https://open.feishu.cn/open-apis/im/v1/files"
        with open(file_path, "rb") as f:
            resp = requests.post(
                upload_url,
                headers={"Authorization": f"Bearer {access_token}"},
                data={"file_type": "stream", "file_name": file_name},
                files={"file": (file_name, f)},
                timeout=60,
            )
        data = resp.json()
        file_key = data.get("data", {}).get("file_key", "")
        if not file_key:
            logger.error(f"上传文件失败: {data}")
            return False

        msg_url = "https://open.feishu.cn/open-apis/im/v1/messages"
        body = {
            "receive_id": open_id,
            "msg_type": "file",
            "content": json.dumps({"file_key": file_key}),
        }
        resp = requests.post(
            msg_url,
            params={"receive_id_type": "open_id"},
            json=body,
            headers={"Authorization": f"Bearer {access_token}",
                     "Content-Type": "application/json"},
            timeout=10,
        )
        result = resp.json()
        if result.get("code") == 0:
            return True
        logger.error(f"发送文件消息失败: {result}")
        return False
    except Exception as e:
        logger.error(f"飞书发送文件异常: {e}")
        return False


# ---------- 消息处理 ----------

async def handle_im_message(data):
    """处理飞书 IM 消息事件（在主事件循环中执行）

    data 是 lark-oapi SDK 的 P2ImMessageReceiveV1 对象（不是 dict）。
    """
    try:
        evt = data.event
        open_id = evt.sender.sender_id.open_id or ""
        chat_type = evt.message.chat_type or ""
        content_str = evt.message.content or "{}"
        content_json = json.loads(content_str)
        text = content_json.get("text", "").strip()

        if text.startswith("@") and " " in text:
            text = text.split(" ", 1)[1].strip()
    except Exception as e:
        logger.error(f"[飞书] 解析消息失败: {e}", exc_info=True)
        return

    logger.info(f"[飞书] 收到消息: sender={open_id} chat_type={chat_type} text={text}")

    if chat_type != "p2p":
        logger.info(f"[飞书] 忽略非私聊消息: chat_type={chat_type}")
        return

    if not config.is_user_allowed(open_id):
        logger.warning(f"[飞书] 用户不在白名单中: {open_id}")
        send_feishu_message(open_id, "你没有权限使用此机器人")
        return

    # ── 命令路由 ──

    if text.startswith("/cc "):
        await _handle_cc_command(open_id, text)
    elif text.startswith("/status"):
        _handle_status_command(open_id, text)
    elif text.startswith("/projects"):
        _handle_projects_command(open_id)
    elif text.startswith("/help"):
        _handle_help_command(open_id)
    else:
        await _handle_free_chat(open_id, text)


async def _handle_cc_command(open_id: str, text: str):
    """处理 /cc <项目> <任务> 命令"""
    parts = text[3:].strip().split(None, 1)
    if len(parts) < 2:
        send_feishu_message(open_id, "格式错误。请使用: /cc <项目> <任务描述>")
        return

    project_key = parts[0]
    task = parts[1]

    if not config.is_project_allowed(project_key):
        send_feishu_message(
            open_id,
            f"项目 '{project_key}' 不在允许列表中。\n可用项目: {', '.join(config.allowed_projects)}"
        )
        return

    await _start_task(open_id, project_key, task)


async def _handle_free_chat(open_id: str, text: str):
    """自由对话模式：使用默认项目执行任务"""
    if not text:
        return

    default_project = config.default_project
    if not default_project:
        send_feishu_message(
            open_id,
            "未配置默认项目。请使用 /cc <项目> <任务> 格式，或联系管理员设置 DEFAULT_PROJECT。\n"
            f"可用项目: {', '.join(config.allowed_projects)}\n\n"
            "发送 /help 查看帮助"
        )
        return

    if not config.is_project_allowed(default_project):
        send_feishu_message(open_id, f"默认项目 '{default_project}' 不在允许列表中，请联系管理员修复配置")
        return

    await _start_task(open_id, default_project, text)


async def _start_task(open_id: str, project_key: str, task: str):
    """创建 session 并启动任务（公共逻辑）"""
    if session_mgr.is_project_running(project_key):
        send_feishu_message(open_id, f"项目 '{project_key}' 当前有任务正在执行，请等待完成后再提交")
        return

    from main import session_ws_mgr

    session = session_mgr.create(project_key=project_key, task=task, source="feishu")
    session_mgr.acquire(project_key, session.session_id)

    asyncio.create_task(_execute_feishu_task(session.session_id, project_key, task, open_id))


def _handle_status_command(open_id: str, text: str):
    """处理 /status [session_id] 命令"""
    parts = text.split(None, 1)
    if len(parts) > 1:
        session_id = parts[1].strip()
        session = session_mgr.get(session_id)
        if session:
            send_feishu_message(
                open_id,
                f"Session: {session.session_id}\n"
                f"项目: {session.project_key}\n"
                f"状态: {session.status}\n"
                f"创建时间: {session.created_at}\n"
                f"退出码: {session.exit_code}"
            )
        else:
            send_feishu_message(open_id, f"Session 不存在: {session_id}")
    else:
        sessions = session_mgr.list_all()
        sessions.sort(key=lambda s: s.get("created_at", ""), reverse=True)
        if not sessions:
            send_feishu_message(open_id, "暂无 session 记录")
            return
        lines = ["最近的 Sessions:\n"]
        for s in sessions[:5]:
            sid = s["session_id"]
            lines.append(f"  {sid[:30]}  [{s['status']}]  {s['project_key']}")
        send_feishu_message(open_id, "\n".join(lines))


def _handle_projects_command(open_id: str):
    """处理 /projects 命令"""
    projects = ", ".join(config.allowed_projects) if config.allowed_projects else "(无)"
    default = config.default_project or "(未设置)"
    send_feishu_message(
        open_id,
        f"可用项目: {projects}\n"
        f"默认项目: {default}\n\n"
        "使用 /cc <项目名> <任务> 指定项目\n"
        "直接发消息将使用默认项目"
    )


def _handle_help_command(open_id: str):
    """处理 /help 命令"""
    send_feishu_message(
        open_id,
        "Claude Bridge 命令帮助:\n\n"
        "直接发消息 — 使用默认项目执行任务\n"
        "/cc <项目> <任务> — 指定项目执行任务\n"
        "/status — 查看最近的 session\n"
        "/status <session_id> — 查看指定 session 详情\n"
        "/projects — 列出可用项目\n"
        "/help — 显示本帮助\n\n"
        f"当前可用项目: {', '.join(config.allowed_projects)}"
    )


# ---------- 任务执行 ----------

_SEND_FILE_RE = re.compile(r'\[SEND_FILE:(.+?)\]')


async def _execute_feishu_task(session_id: str, project_key: str, task: str, open_id: str):
    """执行飞书触发的任务，完成后将结果文本发送到飞书"""
    from main import execute_cc_task

    success = await execute_cc_task(session_id, project_key, task, open_id)

    session = session_mgr.get(session_id)
    exit_code = session.exit_code if session else -1
    result_text = session.result_text if session else ""

    file_paths = _SEND_FILE_RE.findall(result_text)
    display_text = _SEND_FILE_RE.sub('', result_text).strip()

    MAX_RESULT_LEN = 4000
    if len(display_text) > MAX_RESULT_LEN:
        display_text = display_text[:MAX_RESULT_LEN] + "\n\n...(内容过长，已截断)"

    if success:
        patch_path = os.path.join(
            config.bridge_root, "workspaces", project_key, session_id, "final.patch"
        )
        has_patch = os.path.exists(patch_path) and os.path.getsize(patch_path) > 0

        if file_paths:
            existing = [fp.strip() for fp in file_paths if os.path.isfile(fp.strip())]
            missing = [fp.strip() for fp in file_paths if not os.path.isfile(fp.strip())]
            lines = []
            if existing:
                lines.append(f"正在发送 {len(existing)} 个文件...")
            if missing:
                lines.append(f"文件不存在: {', '.join(missing)}")
            if display_text:
                lines.append(display_text)
            msg = "\n".join(lines) if lines else "任务已完成"
        else:
            msg = display_text if display_text else "任务已完成（无文本输出）"

        if has_patch:
            msg += "\n\n文件已变更，patch 将单独发送"
        if msg:
            send_feishu_message(open_id, msg)

        if has_patch:
            send_feishu_file(open_id, patch_path, f"{session_id}.patch")

        for fpath in file_paths:
            fpath = fpath.strip()
            if os.path.isfile(fpath):
                send_feishu_file(open_id, fpath, os.path.basename(fpath))
    else:
        msg = display_text if display_text else "任务执行失败，请查看日志排查原因"
        send_feishu_message(open_id, msg)


def handle_any_event(data):
    """捕获所有事件（调试用）—— data 是 SDK 对象"""
    evt_type = type(data).__name__
    logger.info(f"[飞书事件] type={evt_type}")


def run_feishu_sync():
    """在独立线程中运行飞书 WS 长连接"""
    global _feishu_loop

    loop = asyncio.new_event_loop()
    _feishu_loop = loop
    asyncio.set_event_loop(loop)

    try:
        from lark_oapi.event.dispatcher_handler import EventDispatcherHandlerBuilder
        from lark_oapi.ws import Client as FeishuWSClient

        builder = EventDispatcherHandlerBuilder(
            encrypt_key=config.feishu_encrypt_key,
            verification_token=config.feishu_verification_token,
        )

        def _on_im_message(data):
            """IM 消息回调（带日志）—— data 是 P2ImMessageReceiveV1 对象"""
            logger.info("[飞书回调] IM消息事件触发!")
            try:
                if _main_loop and _main_loop.is_running():
                    future = asyncio.run_coroutine_threadsafe(handle_im_message(data), _main_loop)
                    future.result(timeout=30)
                else:
                    logger.error(f"[飞书回调] main loop not running! _main_loop={_main_loop}")
            except Exception as e:
                logger.error(f"[飞书回调] 处理IM消息异常: {e}", exc_info=True)

        builder.register_p2_im_message_receive_v1(_on_im_message)

        builder.register_p1_customized_event("*", handle_any_event)
        builder.register_p2_customized_event("*", handle_any_event)

        handler = builder.build()

        client = FeishuWSClient(
            app_id=config.feishu_app_id,
            app_secret=config.feishu_app_secret,
            event_handler=handler,
        )

        logger.info("[飞书] 正在建立 WS 长连接...")
        loop.run_until_complete(client.start())
        logger.info("[飞书] WS 长连接已建立，等待消息...")

        loop.run_forever()
    except Exception as e:
        logger.error(f"[飞书] WS 连接异常: {e}")
    finally:
        loop.close()
        _feishu_loop = None


# 主事件循环引用（由 main.py 设置）
_main_loop: Optional[asyncio.AbstractEventLoop] = None


def start_feishu_thread(main_loop: asyncio.AbstractEventLoop):
    """启动飞书 WS 线程"""
    global _main_loop, _feishu_thread
    _main_loop = main_loop

    if not config.feishu_app_id or not config.feishu_app_secret:
        logger.warning("[飞书] 未配置 FEISHU_APP_ID/FEISHU_APP_SECRET，跳过飞书 WS 连接")
        return

    _feishu_thread = threading.Thread(target=run_feishu_sync, name="feishu-ws", daemon=True)
    _feishu_thread.start()
    logger.info("[飞书] WS 线程已启动")
