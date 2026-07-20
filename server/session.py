"""
Session 管理器。

管理所有 session 的生命周期：创建、状态跟踪、日志追加、持久化。
"""

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from config import config


class Session:
    """单个 session 的状态"""

    def __init__(self, session_id: str, project_key: str, task: str, source: str = "unknown"):
        self.session_id = session_id
        self.project_key = project_key
        self.task = task
        self.source = source  # "feishu" | "local"
        self.status = "pending"  # pending → running → done / failed
        self.created_at = datetime.now().isoformat()
        self.finished_at: Optional[str] = None
        self.exit_code: Optional[int] = None
        self.result_text: str = ""
        self.log_path = os.path.join(config.bridge_root, "sessions", f"{session_id}.jsonl")

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "project_key": self.project_key,
            "task": self.task,
            "source": self.source,
            "status": self.status,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
            "exit_code": self.exit_code,
        }


class SessionManager:
    """Session 生命周期管理器"""

    def __init__(self):
        self._sessions: dict[str, Session] = {}
        self._running: dict[str, str] = {}  # project_key → session_id
        self._lock = threading.Lock()
        self._restore_from_disk()

    def _restore_from_disk(self):
        """从磁盘 JSONL 文件恢复历史 sessions"""
        sessions_dir = os.path.join(config.bridge_root, "sessions")
        if not os.path.isdir(sessions_dir):
            return
        for fname in sorted(os.listdir(sessions_dir), reverse=True):
            fpath = os.path.join(sessions_dir, fname)
            if not os.path.isfile(fpath):
                continue
            try:
                with open(fpath, encoding="utf-8") as f:
                    lines = [l.strip() for l in f.readlines() if l.strip()]
                if not lines:
                    continue
                first = json.loads(lines[0])
                if first.get("type") != "session_created":
                    continue
                sid = first["session_id"]
                session = Session(
                    sid, first["project_key"],
                    first.get("task", ""), first.get("source", "unknown")
                )
                session.created_at = first.get("time", session.created_at)
                # 最后一行取得最终状态
                if len(lines) > 1:
                    last = json.loads(lines[-1])
                    if last.get("type") == "session_finished":
                        session.status = last.get("status", session.status)
                        session.exit_code = last.get("exit_code")
                        session.finished_at = last.get("time", session.finished_at)
                self._sessions[sid] = session
            except (OSError, json.JSONDecodeError, KeyError):
                continue

    def create(self, project_key: str, task: str, source: str = "unknown") -> Session:
        """创建新 session"""
        from uuid import uuid4

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        session_id = f"{ts}-{project_key}-{uuid4().hex[:8]}"

        session = Session(session_id, project_key, task, source)
        os.makedirs(os.path.dirname(session.log_path), exist_ok=True)

        with self._lock:
            self._sessions[session_id] = session

        self._write_log(session, {"type": "session_created", "session_id": session_id, "project_key": project_key, "task": task, "source": source})
        return session

    def get(self, session_id: str) -> Optional[Session]:
        with self._lock:
            return self._sessions.get(session_id)

    def list_all(self) -> list[dict]:
        with self._lock:
            return [s.to_dict() for s in self._sessions.values()]

    # ---- 幂等锁 ----

    def is_project_running(self, project_key: str) -> bool:
        with self._lock:
            return project_key in self._running

    def acquire(self, project_key: str, session_id: str) -> bool:
        with self._lock:
            if project_key in self._running:
                return False
            self._running[project_key] = session_id
            return True

    def release(self, project_key: str):
        with self._lock:
            self._running.pop(project_key, None)

    def get_running_session(self, project_key: str) -> Optional[str]:
        with self._lock:
            return self._running.get(project_key)

    # ---- 状态更新 ----

    def set_running(self, session_id: str):
        session = self.get(session_id)
        if session:
            session.status = "running"
            self._write_log(session, {"type": "session_running"})

    def set_done(self, session_id: str, exit_code: int):
        session = self.get(session_id)
        if session:
            session.status = "done" if exit_code == 0 else "failed"
            session.exit_code = exit_code
            session.finished_at = datetime.now().isoformat()
            self.release(session.project_key)
            self._write_log(session, {"type": "session_finished", "exit_code": exit_code, "status": session.status})

    # ---- 日志 ----

    def append_log(self, session_id: str, entry: dict):
        """追加一条日志到 session JSONL 文件"""
        session = self.get(session_id)
        if session:
            self._write_log(session, entry)

    def _write_log(self, session: Session, entry: dict):
        """写入 JSONL 日志（线程安全）"""
        entry.setdefault("time", datetime.now().isoformat())
        try:
            with open(session.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass  # 日志写入失败不应中断主流程

    def get_logs(self, session_id: str) -> list[dict]:
        """读取 session 的 JSONL 日志"""
        session = self.get(session_id)
        if not session or not os.path.exists(session.log_path):
            return []
        entries = []
        with open(session.log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        entries.append({"raw": line})
        return entries

    def delete(self, session_id: str) -> bool:
        """删除单个 session（从内存和磁盘）"""
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is None:
            return False
        if session.project_key in self._running and self._running.get(session.project_key) == session_id:
            self.release(session.project_key)
        try:
            if os.path.exists(session.log_path):
                os.remove(session.log_path)
        except OSError:
            return False
        return True

    def delete_batch(self, session_ids: list[str]) -> int:
        """批量删除 sessions，返回成功删除数"""
        count = 0
        for sid in session_ids:
            if self.delete(sid):
                count += 1
        return count


session_mgr = SessionManager()
