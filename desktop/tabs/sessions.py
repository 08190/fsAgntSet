"""会话列表标签页 — 查看 session 状态"""

import threading
import customtkinter as ctk


class SessionsTab:

    def __init__(self, parent: ctk.CTkFrame, bridge):
        self.bridge = bridge
        self._sessions: list[dict] = []

        # ── 工具栏 ──
        toolbar = ctk.CTkFrame(parent, fg_color="transparent")
        toolbar.pack(fill="x", padx=16, pady=(12, 4))

        ctk.CTkButton(
            toolbar, text="刷新", width=80,
            command=self._on_refresh,
        ).pack(side="left")

        self._count_label = ctk.CTkLabel(
            toolbar, text="", font=("Microsoft YaHei UI", 12), text_color="gray",
        )
        self._count_label.pack(side="left", padx=(12, 0))

        # ── 列表区域 ──
        self._list_frame = ctk.CTkScrollableFrame(parent)
        self._list_frame.pack(fill="both", expand=True, padx=16, pady=(4, 8))

        # ── 详情弹窗 ──
        self._detail_window = None

        self._on_refresh()

    def _on_refresh(self):
        self._count_label.configure(text="加载中...")
        threading.Thread(target=self._do_refresh, daemon=True).start()

    def _do_refresh(self):
        sessions = self.bridge.list_sessions()
        sessions.sort(key=lambda s: s.get("created_at", ""), reverse=True)
        self._sessions = sessions
        self._list_frame.after(0, self._render_list)

    def _render_list(self):
        for widget in self._list_frame.winfo_children():
            widget.destroy()

        self._count_label.configure(text=f"共 {len(self._sessions)} 个会话")

        if not self._sessions:
            ctk.CTkLabel(
                self._list_frame, text="暂无会话记录",
                font=("Microsoft YaHei UI", 13), text_color="gray",
            ).pack(pady=20)
            return

        for s in self._sessions[:50]:
            self._render_row(s)

    def _render_row(self, session: dict):
        status = session.get("status", "?")
        color_map = {
            "done": "#2ecc71", "running": "#3498db",
            "pending": "#f39c12", "failed": "#e74c3c",
        }
        dot_color = color_map.get(status, "gray")

        row = ctk.CTkFrame(self._list_frame, corner_radius=6, height=44)
        row.pack(fill="x", pady=2)
        row.pack_propagate(False)

        ctk.CTkLabel(row, text="⬤", text_color=dot_color, width=20,
                      font=("", 10)).pack(side="left", padx=(8, 4))

        sid = session.get("session_id", "?")
        short_sid = sid[:35] + "..." if len(sid) > 35 else sid
        ctk.CTkLabel(row, text=short_sid, font=("Consolas", 11),
                      anchor="w", width=280).pack(side="left")

        ctk.CTkLabel(row, text=session.get("project_key", ""),
                      font=("Microsoft YaHei UI", 11), width=120,
                      anchor="w").pack(side="left", padx=(8, 0))

        ctk.CTkLabel(row, text=status, font=("Consolas", 11),
                      text_color=dot_color, width=60).pack(side="left", padx=(8, 0))

        created = session.get("created_at", "")[:19]
        ctk.CTkLabel(row, text=created, font=("Consolas", 10),
                      text_color="gray", width=140).pack(side="left", padx=(8, 0))

        ctk.CTkButton(
            row, text="详情", width=50, height=26,
            font=("Microsoft YaHei UI", 11),
            command=lambda s=session: self._show_detail(s),
        ).pack(side="right", padx=8)

    def _show_detail(self, session: dict):
        if self._detail_window and self._detail_window.winfo_exists():
            self._detail_window.destroy()

        win = ctk.CTkToplevel()
        win.title(f"会话详情 — {session.get('session_id', '?')}")
        win.geometry("600x400")
        self._detail_window = win

        info_lines = [
            f"Session ID:  {session.get('session_id', '')}",
            f"项目:        {session.get('project_key', '')}",
            f"来源:        {session.get('source', '')}",
            f"状态:        {session.get('status', '')}",
            f"退出码:      {session.get('exit_code', '')}",
            f"创建时间:    {session.get('created_at', '')}",
            f"完成时间:    {session.get('finished_at', '') or '进行中'}",
            "",
            f"任务:",
            session.get("task", "(无)"),
        ]

        text = ctk.CTkTextbox(win, font=("Consolas", 12))
        text.pack(fill="both", expand=True, padx=12, pady=12)
        text.insert("1.0", "\n".join(info_lines))
        text.configure(state="disabled")
