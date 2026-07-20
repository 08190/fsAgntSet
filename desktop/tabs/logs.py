"""日志标签页 — 查看服务日志"""

import threading
import customtkinter as ctk


class LogsTab:

    def __init__(self, parent: ctk.CTkFrame, bridge):
        self.bridge = bridge
        self._auto_refresh_on = False

        # ── 工具栏 ──
        toolbar = ctk.CTkFrame(parent, fg_color="transparent")
        toolbar.pack(fill="x", padx=16, pady=(12, 4))

        ctk.CTkButton(
            toolbar, text="刷新", width=80,
            command=self._on_refresh,
        ).pack(side="left")

        ctk.CTkLabel(toolbar, text="行数:", font=("Microsoft YaHei UI", 12)).pack(
            side="left", padx=(16, 4),
        )
        self._lines_var = ctk.StringVar(value="50")
        ctk.CTkOptionMenu(
            toolbar, values=["50", "100", "200", "500"],
            variable=self._lines_var, width=80,
            font=("Microsoft YaHei UI", 11),
        ).pack(side="left")

        self._auto_switch = ctk.CTkSwitch(
            toolbar, text="自动刷新",
            font=("Microsoft YaHei UI", 12),
            command=self._toggle_auto,
        )
        self._auto_switch.pack(side="left", padx=(16, 0))

        self._status_label = ctk.CTkLabel(
            toolbar, text="", font=("Microsoft YaHei UI", 11), text_color="gray",
        )
        self._status_label.pack(side="right", padx=8)

        # ── 日志文本区 ──
        self._log_text = ctk.CTkTextbox(parent, font=("Consolas", 11))
        self._log_text.pack(fill="both", expand=True, padx=16, pady=(4, 8))

        self._on_refresh()

    def _on_refresh(self):
        self._status_label.configure(text="加载中...")
        threading.Thread(target=self._do_refresh, daemon=True).start()

    def _do_refresh(self):
        lines = int(self._lines_var.get())
        output = self.bridge.get_logs(lines)
        self._log_text.after(0, self._set_log, output)

    def _set_log(self, text: str):
        self._log_text.configure(state="normal")
        self._log_text.delete("1.0", "end")
        self._log_text.insert("1.0", text or "无法获取日志（服务未运行？）")
        self._log_text.configure(state="disabled")
        self._log_text.see("end")
        self._status_label.configure(text="已更新")

    def _toggle_auto(self):
        self._auto_refresh_on = self._auto_switch.get() == 1
        if self._auto_refresh_on:
            self._auto_tick()

    def _auto_tick(self):
        if not self._auto_refresh_on:
            return
        self._on_refresh()
        self._log_text.after(10000, self._auto_tick)
