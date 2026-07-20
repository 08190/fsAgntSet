"""设置标签页 — 模型/API/飞书凭证配置"""

import threading
import customtkinter as ctk


class SettingsTab:

    def __init__(self, parent: ctk.CTkFrame, bridge):
        self.bridge = bridge
        self._entries: dict[str, ctk.CTkEntry] = {}
        self._show_states: dict[str, bool] = {}

        scroll = ctk.CTkScrollableFrame(parent)
        scroll.pack(fill="both", expand=True, padx=8, pady=8)

        # ── 模型说明 ──
        self._section(scroll, "模型配置")
        hint = ctk.CTkLabel(
            scroll,
            text="模型已自动继承本机 Claude Code 配置，无需在此设置。",
            font=("Microsoft YaHei UI", 12),
            text_color="gray",
        )
        hint.pack(anchor="w", padx=4, pady=(0, 8))

        # ── 飞书配置 ──
        self._section(scroll, "飞书配置")
        self._text_row(scroll, "FEISHU_APP_ID", "App ID")
        self._secret_row(scroll, "FEISHU_APP_SECRET", "App Secret")
        self._secret_row(scroll, "FEISHU_ENCRYPT_KEY", "Encrypt Key")
        self._secret_row(scroll, "FEISHU_VERIFICATION_TOKEN", "Verification Token")

        # ── Web 查看器 ──
        self._section(scroll, "Web 查看器")
        self._text_row(scroll, "VIEW_USERNAME", "用户名")
        self._secret_row(scroll, "VIEW_PASSWORD", "密码")

        # ── 其他 ──
        self._section(scroll, "其他")
        self._secret_row(scroll, "BRIDGE_LOCAL_TOKEN", "本地 Token")
        self._text_row(scroll, "PIP_INDEX_URL", "pip 镜像源")

        # ── 按钮 ──
        btn_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        btn_frame.pack(fill="x", padx=0, pady=(16, 8))

        self._btn_save = ctk.CTkButton(
            btn_frame, text="保存并重启服务", width=180,
            fg_color="#27ae60", hover_color="#2ecc71",
            command=self._on_save,
        )
        self._btn_save.pack(side="left", padx=(0, 8))

        self._btn_reload = ctk.CTkButton(
            btn_frame, text="从服务器重新加载", width=180,
            command=self._on_load,
        )
        self._btn_reload.pack(side="left")

        self._msg_label = ctk.CTkLabel(
            scroll, text="", font=("Microsoft YaHei UI", 12), text_color="gray",
        )
        self._msg_label.pack(anchor="w", pady=(4, 0))

        # 初始加载
        self._on_load()

    def _section(self, parent, title: str):
        ctk.CTkLabel(
            parent, text=title,
            font=("Microsoft YaHei UI", 14, "bold"),
        ).pack(anchor="w", padx=4, pady=(16, 6))

    def _text_row(self, parent, key: str, label: str):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=4, pady=3)
        ctk.CTkLabel(row, text=label, width=160, anchor="w",
                      font=("Microsoft YaHei UI", 12)).pack(side="left")
        entry = ctk.CTkEntry(row, font=("Consolas", 12))
        entry.pack(side="left", fill="x", expand=True)
        self._entries[key] = entry

    def _secret_row(self, parent, key: str, label: str):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=4, pady=3)
        ctk.CTkLabel(row, text=label, width=160, anchor="w",
                      font=("Microsoft YaHei UI", 12)).pack(side="left")
        entry = ctk.CTkEntry(row, show="*", font=("Consolas", 12))
        entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._entries[key] = entry
        self._show_states[key] = False

        btn = ctk.CTkButton(
            row, text="显示", width=50, height=28,
            font=("Microsoft YaHei UI", 11),
            command=lambda k=key, b=None: self._toggle_show(k, b),
        )
        btn.pack(side="left")
        # 把按钮引用存到 lambda 里
        btn.configure(command=lambda k=key, b=btn: self._toggle_show(k, b))

    def _toggle_show(self, key: str, btn: ctk.CTkButton | None):
        self._show_states[key] = not self._show_states[key]
        entry = self._entries[key]
        if self._show_states[key]:
            entry.configure(show="")
            if btn:
                btn.configure(text="隐藏")
        else:
            entry.configure(show="*")
            if btn:
                btn.configure(text="显示")

    def _on_load(self):
        self._msg_label.configure(text="正在加载...", text_color="gray")
        threading.Thread(target=self._do_load, daemon=True).start()

    def _do_load(self):
        data = self.bridge.read_secrets()
        self._msg_label.after(0, self._fill_entries, data)

    def _fill_entries(self, data: dict[str, str]):
        for key, entry in self._entries.items():
            entry.delete(0, "end")
            val = data.get(key, "")
            if val:
                entry.insert(0, val)
        if data:
            self._msg_label.configure(text="已从服务器加载配置", text_color="#2ecc71")
        else:
            self._msg_label.configure(text="无法读取配置", text_color="#e74c3c")

    def _on_save(self):
        self._btn_save.configure(state="disabled")
        self._msg_label.configure(text="正在保存...", text_color="gray")
        data = {}
        for key, entry in self._entries.items():
            val = entry.get().strip()
            if val:
                data[key] = val
        threading.Thread(target=self._do_save, args=(data,), daemon=True).start()

    def _do_save(self, data: dict[str, str]):
        ok, msg = self.bridge.write_secrets(data)
        if ok:
            self.bridge.restart_service()
            msg += "，服务已重启"
        color = "#2ecc71" if ok else "#e74c3c"
        self._msg_label.after(0, lambda: self._msg_label.configure(text=msg, text_color=color))
        self._btn_save.after(0, lambda: self._btn_save.configure(state="normal"))
