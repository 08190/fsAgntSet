"""Session 对话查看器 HTML 页面"""

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Claude Bridge — Session 查看器</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
         background: #1e1e2e; color: #cdd6f4; max-width: 960px; margin: 0 auto; padding: 20px; }
  h1 { font-size: 18px; color: #cba6f7; margin-bottom: 12px; }
  .toolbar { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; flex-wrap: wrap; }
  .toolbar button { padding: 6px 14px; border: 1px solid #585b70; border-radius: 6px;
    background: #313244; color: #cdd6f4; cursor: pointer; font-size: 12px; transition: .15s; }
  .toolbar button:hover { background: #45475a; }
  .toolbar button.danger { border-color: #f38ba8; color: #f38ba8; }
  .toolbar button.danger:hover { background: #f38ba8; color: #1e1e2e; }
  .toolbar .info { font-size: 12px; color: #6c7086; }
  .session-list { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 20px; }
  .session-card { background: #313244; border-radius: 8px; padding: 12px 16px; cursor: pointer;
                  border: 2px solid transparent; transition: .15s; min-width: 220px;
                  display: flex; align-items: flex-start; gap: 10px; position: relative; }
  .session-card:hover { border-color: #cba6f7; }
  .session-card.active { border-color: #a6e3a1; }
  .session-card input[type=checkbox] { margin-top: 2px; accent-color: #cba6f7; cursor: pointer; }
  .session-card .body { flex: 1; }
  .session-card .id { font-family: monospace; font-size: 12px; color: #a6adc8; }
  .session-card .task { font-size: 14px; margin: 4px 0; word-break: break-all; }
  .session-card .meta { font-size: 11px; color: #6c7086; }
  .session-card .del-btn { position: absolute; top: 6px; right: 8px; background: none;
    border: none; color: #6c7086; cursor: pointer; font-size: 16px; line-height: 1; padding: 2px 6px;
    border-radius: 4px; transition: .15s; }
  .session-card .del-btn:hover { color: #f38ba8; background: rgba(243,139,168,.15); }
  .status { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px; }
  .status.pending { background: #f9e2af; color: #1e1e2e; }
  .status.running { background: #f9e2af; color: #1e1e2e; }
  .status.done { background: #a6e3a1; color: #1e1e2e; }
  .status.failed { background: #f38ba8; color: #1e1e2e; }
  .conversation { background: #181825; border-radius: 8px; padding: 0; margin-bottom: 20px; }
  .msg { padding: 16px 20px; border-bottom: 1px solid #313244; }
  .msg:last-child { border-bottom: none; }
  .msg.assistant { background: #1e1e2e; }
  .msg.tool { background: #11111b; }
  .msg.system { background: #11111b; font-size: 12px; color: #6c7086; }
  .msg .role { font-size: 11px; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 6px; }
  .msg.assistant .role { color: #89b4fa; }
  .msg.tool .role { color: #a6e3a1; }
  .msg.system .role { color: #f9e2af; }
  .msg .content { line-height: 1.6; white-space: pre-wrap; }
  .msg .content code { background: #313244; padding: 2px 6px; border-radius: 4px; font-family: monospace; }
  .msg .content pre { background: #11111b; padding: 12px 16px; border-radius: 6px; overflow-x: auto; margin: 8px 0; }
  .refresh { font-size: 12px; color: #6c7086; text-align: center; margin-top: 16px; }
  .refresh a { color: #89b4fa; text-decoration: none; }
  .toast { position: fixed; bottom: 20px; right: 20px; padding: 10px 20px; border-radius: 8px;
    font-size: 13px; color: #fff; z-index: 999; opacity: 0; transition: opacity .3s; }
  .toast.show { opacity: 1; }
  .toast.ok { background: #a6e3a1; color: #1e1e2e; }
  .toast.err { background: #f38ba8; color: #1e1e2e; }
</style>
</head>
<body>
<h1>Claude Bridge — 对话查看器</h1>

<div class="toolbar">
  <button onclick="selectAll()">全选</button>
  <button onclick="clearSel()">取消选择</button>
  <button class="danger" onclick="batchDelete()">删除选中</button>
  <span class="info" id="selCount">已选 0</span>
</div>

<div class="session-list">
{% for s in sessions %}
  <div class="session-card {% if s.session_id == active_id %}active{% endif %}" id="card-{{ loop.index }}">
    <input type="checkbox" data-sid="{{ s.session_id }}" onclick="event.stopPropagation(); updateCount();">
    <span class="del-btn" title="删除此对话" onclick="event.stopPropagation(); deleteOne('{{ s.session_id }}', this.closest('.session-card'))">&times;</span>
    <div class="body" onclick="location.href='/view/{{ s.session_id }}'">
      <div class="id">{{ s.session_id[:19] }}...</div>
      <div class="task">{{ s.task[:60] }}{% if s.task|length > 60 %}...{% endif %}</div>
      <div class="meta">
        {{ s.project_key }} &middot; {{ s.source }}
        &middot; <span class="status {{ s.status }}">{{ s.status }}</span>
        {% if s.exit_code is not none and s.exit_code != 0 %}(exit={{ s.exit_code }}){% endif %}
      </div>
    </div>
  </div>
{% endfor %}
</div>

{% if messages %}
<div class="conversation">
{% for msg in messages %}
  <div class="msg {{ msg.role }}">
    <div class="role">{{ msg.role }}{% if msg.subtitle %} — {{ msg.subtitle }}{% endif %}</div>
    <div class="content">{{ msg.content }}</div>
  </div>
{% endfor %}
</div>
{% if is_running %}
<div class="refresh">任务执行中... <a href="?">刷新</a></div>
{% endif %}
{% else %}
<p style="color: #6c7086">选择一个 session 查看对话内容。</p>
{% endif %}

<div id="toast" class="toast"></div>

<script>
function updateCount() {
  var c = document.querySelectorAll('input[type=checkbox]:checked').length;
  document.getElementById('selCount').textContent = '已选 ' + c;
}
function selectAll() {
  document.querySelectorAll('input[type=checkbox]').forEach(cb => { cb.checked = true; });
  updateCount();
}
function clearSel() {
  document.querySelectorAll('input[type=checkbox]').forEach(cb => { cb.checked = false; });
  updateCount();
}
function toast(msg, ok) {
  var t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast ' + (ok ? 'ok' : 'err') + ' show';
  setTimeout(function(){ t.className = 'toast'; }, 2500);
}
function deleteOne(sid, card) {
  if (!confirm('删除对话 ' + sid.slice(0,19) + '... ?')) return;
  fetch('/view/delete/' + sid, { method: 'POST' })
    .then(r => r.json()).then(d => {
      if (d.ok) { card.remove(); toast('已删除', true); } else { toast('删除失败: ' + d.error, false); }
    }).catch(e => { toast('请求失败', false); });
}
function batchDelete() {
  var sids = [];
  document.querySelectorAll('input[type=checkbox]:checked').forEach(cb => sids.push(cb.dataset.sid));
  if (!sids.length) { toast('请先勾选要删除的对话', false); return; }
  if (!confirm('确认删除 ' + sids.length + ' 个对话？此操作不可恢复。')) return;
  fetch('/view/batch-delete', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({session_ids: sids}) })
    .then(r => r.json()).then(d => {
      if (d.ok) {
        sids.forEach(sid => { var c = document.querySelector('input[data-sid="' + sid + '"]'); if (c) c.closest('.session-card').remove(); });
        toast('已删除 ' + d.deleted + ' 个对话', true);
        updateCount();
      } else { toast('删除失败: ' + d.error, false); }
    }).catch(e => { toast('请求失败', false); });
}
</script>
</body>
</html>"""


def extract_messages(log_path: str) -> list[dict]:
    """从 JSONL 日志提取人类可读的消息列表"""
    import json

    messages: list[dict] = []
    current_text = ""
    current_tool = ""

    try:
        with open(log_path, encoding="utf-8") as f:
            raw_lines = f.readlines()
    except FileNotFoundError:
        return [{"role": "system", "content": "日志文件未找到", "subtitle": ""}]

    for line in raw_lines:
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue

        tp = entry.get("type", "")

        if tp == "runner_stdout":
            content_str = entry.get("content", "")
            if not content_str:
                continue
            try:
                inner = json.loads(content_str)
            except json.JSONDecodeError:
                continue

            inner_type = inner.get("type", "")

            if inner_type == "system":
                subtype = inner.get("subtype", "")
                if subtype == "init":
                    messages.append({
                        "role": "system",
                        "subtitle": "init",
                        "content": f"工作目录: {inner.get('cwd', '?')}\n模型: {inner.get('model', '?')}",
                    })
                elif subtype == "api_retry":
                    pass  # skip retries

            elif inner_type == "assistant":
                msg = inner.get("message", {})
                for block in msg.get("content", []):
                    block_type = block.get("type", "")
                    if block_type == "text" and block.get("text"):
                        current_text += block["text"]
                    elif block_type == "thinking":
                        pass  # skip thinking blocks
                    elif block_type == "tool_use":
                        name = block.get("name", "?")
                        inp = block.get("input", {})
                        cmd = inp.get("command", inp.get("description", json.dumps(inp, ensure_ascii=False)[:200]))
                        messages.append({
                            "role": "tool",
                            "subtitle": f"调用工具: {name}",
                            "content": str(cmd)[:2000],
                        })
                        current_tool = block.get("id", "")

            elif inner_type == "user":
                msg = inner.get("message", {})
                for block in msg.get("content", []):
                    if block.get("type") == "tool_result":
                        content = block.get("content", "")
                        is_error = block.get("is_error", False)
                        lbl = "工具结果 (error)" if is_error else "工具结果"
                        if isinstance(content, dict):
                            content = json.dumps(content, ensure_ascii=False, indent=2)
                        messages.append({
                            "role": "tool",
                            "subtitle": lbl,
                            "content": str(content)[:3000],
                        })
                        current_tool = ""

            elif inner_type == "result":
                sub = inner.get("subtype", "")
                result_text = inner.get("result", "")
                if sub == "success" and not inner.get("is_error"):
                    if result_text and result_text != current_text.strip():
                        messages.append({
                            "role": "assistant",
                            "subtitle": "最终结果",
                            "content": result_text[:5000],
                        })
                elif inner.get("is_error"):
                    messages.append({
                        "role": "system",
                        "subtitle": "error",
                        "content": result_text[:5000],
                    })

        elif tp == "session_created":
            messages.append({
                "role": "system",
                "subtitle": "",
                "content": f"任务: {entry.get('task', '?')}\n项目: {entry.get('project_key', '?')}",
            })

        elif tp == "session_finished":
            status = entry.get("status", "?")
            code = entry.get("exit_code", "?")
            messages.append({
                "role": "system",
                "subtitle": "",
                "content": f"任务结束 — 状态: {status}, exit_code: {code}",
            })

    # flush remaining text
    if current_text.strip():
        found = False
        for m in messages:
            if m.get("role") == "assistant" and m.get("content") == current_text.strip():
                found = True
                break
        if not found:
            messages.append({"role": "assistant", "subtitle": "", "content": current_text.strip()})

    return messages
