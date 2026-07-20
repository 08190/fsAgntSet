"""
Session Server 入口。

FastAPI 应用，提供：
- 飞书 WS 集成（独立线程）
- Session 管理 API
- VSCode WebSocket 推送
- 本地触发 API (/local/run)
"""

import asyncio
import json
import logging
import os
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from config import config
from session import session_mgr
from runner import runner_mgr

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(config.bridge_root, "server.log"), encoding="utf-8"),
    ],
)
logger = logging.getLogger("main")

app = FastAPI(title="Claude Bridge Session Server", version="2.0")


# ---------- Pydantic models ----------

class LocalRunRequest(BaseModel):
    project_key: str
    task: str


class BatchDeleteRequest(BaseModel):
    session_ids: list[str]


# ---------- WebSocket 连接管理 ----------

class WebSocketManager:

    def __init__(self):
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._connections.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self._connections:
            self._connections.remove(ws)

    async def broadcast(self, data: dict):
        dead: list[WebSocket] = []
        for ws in self._connections:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


session_ws_mgr = WebSocketManager()


# ---------- 核心任务执行 ----------

async def execute_cc_task(session_id: str, project_key: str, task: str, feishu_open_id: Optional[str] = None) -> bool:
    """执行 Claude Code 任务 — 直接在项目目录中运行"""
    session = session_mgr.get(session_id)
    if not session:
        logger.error(f"Session 不存在: {session_id}")
        return False

    session_mgr.set_running(session_id)
    project_root = config.get_project_root(project_key)

    if not os.path.isdir(project_root):
        logger.error(f"项目目录不存在: {project_root}")
        session_mgr.set_done(session_id, -1)
        return False

    runner_mgr.start(session_id, project_key, project_root, task)

    logger.info(f"开始执行任务: session={session_id} project={project_key} dir={project_root}")
    result_text = ""
    assistant_texts = []
    try:
        async for line in runner_mgr.read_output(session_id):
            session_mgr.append_log(session_id, {"type": "runner_stdout", "content": line})

            try:
                parsed = json.loads(line)
                await session_ws_mgr.broadcast({
                    "type": "runner_output",
                    "session_id": session_id,
                    "data": parsed,
                })

                evt_type = parsed.get("type", "")
                if evt_type == "result" and parsed.get("result"):
                    result_text = parsed["result"]
                elif evt_type == "assistant":
                    msg = parsed.get("message", {})
                    for block in msg.get("content", []):
                        if block.get("type") == "text" and block.get("text"):
                            assistant_texts.append(block["text"])
            except json.JSONDecodeError:
                await session_ws_mgr.broadcast({
                    "type": "runner_output",
                    "session_id": session_id,
                    "data": {"type": "raw", "content": line},
                })
    except Exception as e:
        logger.error(f"Runner 执行异常: {e}")
        session_mgr.append_log(session_id, {"type": "error", "content": str(e)})

    final_text = result_text or (assistant_texts[-1] if assistant_texts else "")
    session_obj = session_mgr.get(session_id)
    if session_obj and final_text:
        session_obj.result_text = final_text

    exit_code = await runner_mgr.wait(session_id)
    logger.info(f"Runner 完成: session={session_id} exit_code={exit_code}")

    session_mgr.set_done(session_id, exit_code)
    return exit_code == 0


# ---------- API 路由 ----------

@app.get("/health")
async def health():
    return {"status": "ok", "version": "2.0"}


@app.get("/sessions")
async def list_sessions():
    return {"sessions": session_mgr.list_all()}


@app.get("/sessions/{session_id}")
async def get_session(session_id: str):
    session = session_mgr.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="session not found")
    logs = session_mgr.get_logs(session_id)
    return {"session": session.to_dict(), "logs": logs}


@app.post("/local/run")
async def local_run(req: LocalRunRequest, x_bridge_token: Optional[str] = Header(default=None)):
    if not config.bridge_local_token:
        raise HTTPException(status_code=500, detail="BRIDGE_LOCAL_TOKEN not configured")
    if x_bridge_token != config.bridge_local_token:
        raise HTTPException(status_code=403, detail="invalid local token")
    if not config.is_project_allowed(req.project_key):
        raise HTTPException(status_code=403, detail="unknown project")
    if session_mgr.is_project_running(req.project_key):
        raise HTTPException(status_code=409, detail="project has running session")

    session = session_mgr.create(project_key=req.project_key, task=req.task, source="local")
    session_mgr.acquire(req.project_key, session.session_id)

    asyncio.create_task(execute_cc_task(session.session_id, req.project_key, req.task, None))

    return {"session_id": session.session_id, "status": "started"}


@app.websocket("/vscode/ws")
async def vscode_websocket(ws: WebSocket):
    token = ws.query_params.get("token", "")
    if token != config.bridge_local_token:
        await ws.close(code=1008)
        return

    await session_ws_mgr.connect(ws)
    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            cmd = msg.get("command", "")
            if cmd == "ping":
                await ws.send_json({"type": "pong"})
            elif cmd == "cancel":
                sid = msg.get("session_id", "")
                await runner_mgr.cancel(sid)
                await ws.send_json({"type": "cancelled", "session_id": sid})
    except WebSocketDisconnect:
        session_ws_mgr.disconnect(ws)


# ---------- Web 对话查看器（密码保护）----------

from fastapi import Cookie, Form
from jinja2 import Template
from web_view import HTML_TEMPLATE, extract_messages
import hashlib


def _make_token() -> str:
    raw = f"{config.view_username}:{config.view_password}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _check_view_auth(view_token: str = Cookie(default="")) -> bool:
    if not config.view_password:
        return True
    return view_token == _make_token()


LOGIN_HTML = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Claude Bridge</title>
<style>*{box-sizing:border-box;margin:0;padding:0}body{font-family:system-ui;background:#1e1e2e;color:#cdd6f4;
display:flex;justify-content:center;align-items:center;height:100vh}
.card{background:#313244;border-radius:12px;padding:40px;width:320px;text-align:center}
h2{color:#cba6f7;margin-bottom:20px}input{width:100%;padding:10px;border:1px solid #585b70;
border-radius:6px;background:#1e1e2e;color:#cdd6f4;margin:10px 0;font-size:14px}
button{width:100%;padding:10px;border:none;border-radius:6px;background:#cba6f7;color:#1e1e2e;
font-size:14px;cursor:pointer;margin-top:10px}button:hover{background:#b4befe}
.err{color:#f38ba8;font-size:12px;margin-top:8px}</style></head>
<body><div class="card"><h2>Claude Bridge</h2>
<form method="post" action="/view/login">
<input type="text" name="username" placeholder="用户名" autofocus>
<input type="password" name="password" placeholder="密码">
<button type="submit">登录</button>
{% if error %}<p class="err">{{ error }}</p>{% endif %}
</form></div></body></html>"""


@app.post("/view/login")
async def view_login(username: str = Form(...), password: str = Form(...)):
    if username == config.view_username and password == config.view_password:
        resp = RedirectResponse(url="/view", status_code=303)
        resp.set_cookie(key="view_token", value=_make_token(), httponly=True, max_age=86400 * 7)
        return resp
    return HTMLResponse(Template(LOGIN_HTML).render(error="用户名或密码错误"), status_code=401)


@app.get("/view", response_class=HTMLResponse)
@app.get("/view/", response_class=HTMLResponse)
async def view_sessions(view_token: str = Cookie(default="")):
    if not _check_view_auth(view_token):
        return HTMLResponse(Template(LOGIN_HTML).render(error=None))

    sessions = session_mgr.list_all()
    sessions.sort(key=lambda s: s.get("created_at", ""), reverse=True)
    return Template(HTML_TEMPLATE).render(
        sessions=sessions, active_id=None, messages=None, is_running=False
    )


@app.get("/view/{session_id}", response_class=HTMLResponse)
async def view_session_detail(session_id: str, view_token: str = Cookie(default="")):
    if not _check_view_auth(view_token):
        return HTMLResponse(Template(LOGIN_HTML).render(error=None))

    session = session_mgr.get(session_id)
    if not session:
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse("session not found", status_code=404)

    sessions = session_mgr.list_all()
    sessions.sort(key=lambda s: s.get("created_at", ""), reverse=True)

    log_file = os.path.join(
        config.bridge_root, "sessions", f"{session_id}.jsonl"
    )
    messages = []
    if os.path.exists(log_file):
        messages = extract_messages(log_file)

    is_running = session.status in ("pending", "running")

    return Template(HTML_TEMPLATE).render(
        sessions=sessions, active_id=session_id,
        messages=messages, is_running=is_running
    )


# ---------- Session 删除 ----------

@app.post("/view/delete/{session_id}")
async def view_delete_session(session_id: str, view_token: str = Cookie(default="")):
    if not _check_view_auth(view_token):
        return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
    ok = session_mgr.delete(session_id)
    return {"ok": ok, "error": "" if ok else "session not found"}


@app.post("/view/batch-delete")
async def view_batch_delete(req: BatchDeleteRequest, view_token: str = Cookie(default="")):
    if not _check_view_auth(view_token):
        return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
    count = session_mgr.delete_batch(req.session_ids)
    return {"ok": True, "deleted": count}


# ---------- 启动 ----------

@app.on_event("startup")
async def startup_event():
    import feishu
    loop = asyncio.get_running_loop()
    feishu.start_feishu_thread(loop)
    logger.info("[startup] 飞书 WS 线程已就绪")


def main():
    import uvicorn

    logger.info(f"Session Server 启动: http://{config.host}:{config.port}")
    uvicorn.run(app, host=config.host, port=config.port, log_level="info")


if __name__ == "__main__":
    main()
