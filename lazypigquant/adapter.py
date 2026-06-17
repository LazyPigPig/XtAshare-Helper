# -*- coding: utf-8 -*-
"""
适配器页面 —— 管理 SELECTIVE_START_DATE 配置
"""
import json
import os

SELECTIVE_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selective_config.json")


def load_config():
    """读取现有配置"""
    try:
        with open(SELECTIVE_CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"_start_pnl": 0}


def save_config(config):
    """保存配置"""
    # 确保 _start_pnl 始终存在
    if "_start_pnl" not in config:
        config["_start_pnl"] = 0
    with open(SELECTIVE_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    return True


def build_adapter_html(message=""):
    """生成适配器页面 HTML"""
    config = load_config()
    from realized_pnl import get_universe

    css = """
    <style>
        :root {
            --bg: #0f1117; --card-bg: #1a1d27; --border: #2a2e3b;
            --text: #e0e0e0; --text-dim: #888;
            --green: #22c55e; --red: #ef4444; --blue: #3b82f6; --orange: #f59e0b;
        }
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, 'Segoe UI', sans-serif; background: var(--bg); color: var(--text); padding: 24px; }
        .page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
        .page-subtitle { color: var(--text-dim); font-size: 13px; margin-bottom: 24px; }
        .nav-link { display: inline-block; margin-bottom: 16px; color: var(--blue); text-decoration: none; font-size: 13px; }
        .nav-link:hover { text-decoration: underline; }
        .card { background: var(--card-bg); border: 1px solid var(--border); border-radius: 10px; padding: 20px; margin-bottom: 24px; }
        .section-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; }
        .data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
        .data-table th { background: #1a1d27; color: var(--text-dim); padding: 10px 12px; text-align: left; font-weight: 500; border-bottom: 1px solid var(--border); }
        .data-table td { padding: 8px 12px; border-bottom: 1px solid #1a1d27; vertical-align: middle; }
        .data-table tr:hover { background: rgba(59,130,246,0.05); }
        input, select { background: #0f1117; border: 1px solid var(--border); color: var(--text); padding: 6px 10px; border-radius: 6px; font-size: 13px; width: 100%; }
        input:focus { outline: none; border-color: var(--blue); }
        .btn { display: inline-block; padding: 8px 16px; border-radius: 6px; font-size: 13px; font-weight: 500; cursor: pointer; border: none; }
        .btn-primary { background: var(--blue); color: #fff; }
        .btn-danger { background: var(--red); color: #fff; }
        .btn-success { background: var(--green); color: #fff; }
        .btn:hover { opacity: 0.85; }
        .msg { padding: 10px 14px; border-radius: 8px; margin-bottom: 16px; font-size: 13px; }
        .msg-success { background: rgba(34,197,94,0.1); border: 1px solid rgba(34,197,94,0.3); color: var(--green); }
        .msg-error { background: rgba(239,68,68,0.1); border: 1px solid rgba(239,68,68,0.3); color: var(--red); }
        .form-row { display: flex; gap: 8px; align-items: center; }
        .form-row input { flex: 1; }
        .form-row select { flex: 1; }
        .form-row .btn { flex-shrink: 0; }
        .badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px; background: rgba(59,130,246,0.15); color: var(--blue); }
        .action-cell { display: flex; gap: 6px; }
    </style>"""

    nav = '<a href="/" class="nav-link">← 返回首页</a>'
    title = '<div class="page-title">适配器</div>'
    subtitle = '<div class="page-subtitle">管理选择性回溯配置（SELECTIVE_START_DATE）</div>'

    # 消息提示
    msg_html = ""
    if message:
        msg_type = "msg-success" if "成功" in message or "已" in message else "msg-error"
        msg_html = f'<div class="{msg_type}">{message}</div>'

    # 起始 PnL 配置
    start_pnl = config.get("_start_pnl", 0)
    start_pnl_section = f"""
    <div class="card">
        <div class="section-title">起始 PnL</div>
        <div class="form-row">
            <input type="text" id="start_pnl_input" value="{start_pnl}" style="flex:0.5;" placeholder="累积盈亏起始基数">
            <button class="btn btn-primary" onclick="updateStartPnl()">更新</button>
        </div>
        <div style="color:var(--text-dim);font-size:12px;margin-top:8px;">
            该数值将作为累积盈亏曲线的起始基数。例如设为 100000，则曲线从 +100,000 开始。
        </div>
    </div>"""

    # 配置表格（跳过 _start_pnl）
    rows = ""
    for sid_str, date_str in sorted(config.items()):
        if sid_str == "_start_pnl":
            continue
        sid = int(sid_str)
        sname = ""
        try:
            uni = get_universe()
            import csv
            pos_dir = r"C:\fileexportqmt\position"
            import os
            files = [f for f in os.listdir(pos_dir) if f.endswith("_position.csv")]
            if files:
                latest = sorted(files)[-1]
                fpath = os.path.join(pos_dir, latest)
                with open(fpath, "r", encoding="utf-8-sig") as f:
                    for row in csv.DictReader(f):
                        if int(row.get("SecurityID", 0)) == sid:
                            name = row.get("SecurityName", str(sid))
                            import re
                            sname = re.sub(r'LOF$', '', name).strip()
                            m = re.search(r'ETF', sname)
                            if m: sname = sname[:m.start()].strip()
                            break
        except:
            pass
        if not sname:
            sname = str(sid)
        rows += f"""<tr>
            <td>{sname} <span class="badge">{sid_str}</span></td>
            <td><input type="text" value="{date_str}" id="date_{sid_str}" style="width:120px;" placeholder="YYYYMMDD"></td>
            <td>
                <div class="action-cell">
                    <button class="btn btn-primary" onclick="updateStock('{sid_str}')">更新</button>
                    <button class="btn btn-danger" onclick="removeStock('{sid_str}')">删除</button>
                </div>
            </td>
        </tr>"""

    table = f"""
    <div class="card">
        <div class="section-title">当前配置</div>
        <table class="data-table">
            <thead><tr><th>标的</th><th>起始日期</th><th>操作</th></tr></thead>
            <tbody>{rows if rows else '<tr><td colspan="3" style="text-align:center;color:var(--text-dim);padding:20px;">暂无配置</td></tr>'}</tbody>
        </table>
    </div>"""

    # 新增表单
    add_form = """
    <div class="card">
        <div class="section-title">新增标的</div>
        <div class="form-row">
            <input type="text" id="new_sid" placeholder="SecurityID (如 159869)" style="flex:0.5;">
            <input type="text" id="new_date" value="20260601" style="width:120px;flex:0.3;" placeholder="YYYYMMDD">
            <button class="btn btn-success" onclick="addStock()">添加</button>
        </div>
    </div>"""

    # 表单提交隐藏表单
    hidden_form = """
    <form id="actionForm" method="post" style="display:none;">
        <input type="hidden" name="action" id="actionInput">
        <input type="hidden" name="sid" id="sidInput">
        <input type="hidden" name="date" id="dateInput">
        <input type="hidden" name="pnl" id="pnlInput">
    </form>"""

    # JS
    js = """
    <script>
    function updateStock(sid) {
        var date = document.getElementById('date_' + sid).value;
        if (!/^\\d{8}$/.test(date)) { alert('日期格式错误，应为 YYYYMMDD'); return; }
        document.getElementById('actionInput').value = 'update';
        document.getElementById('sidInput').value = sid;
        document.getElementById('dateInput').value = date;
        document.getElementById('actionForm').submit();
    }
    function removeStock(sid) {
        if (!confirm('确定删除 ' + sid + ' ？')) return;
        document.getElementById('actionInput').value = 'remove';
        document.getElementById('sidInput').value = sid;
        document.getElementById('actionForm').submit();
    }
    function addStock() {
        var sid = document.getElementById('new_sid').value.trim();
        var date = document.getElementById('new_date').value.trim();
        if (!sid) { alert('请输入 SecurityID'); return; }
        if (!/^\\d{6}$/.test(sid)) { alert('SecurityID 应为6位数字'); return; }
        if (!/^\\d{8}$/.test(date)) { alert('日期格式错误，应为 YYYYMMDD'); return; }
        document.getElementById('actionInput').value = 'add';
        document.getElementById('sidInput').value = sid;
        document.getElementById('dateInput').value = date;
        document.getElementById('actionForm').submit();
    }
    function updateStartPnl() {
        var pnl = document.getElementById('start_pnl_input').value.trim();
        if (pnl === '' || isNaN(parseFloat(pnl))) { alert('请输入有效数字'); return; }
        document.getElementById('actionInput').value = 'start_pnl';
        document.getElementById('pnlInput').value = pnl;
        document.getElementById('actionForm').submit();
    }
    </script>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>适配器</title>
{css}</head><body>
{nav}{title}{subtitle}
{msg_html}
{start_pnl_section}
{table}
{add_form}
{hidden_form}
{js}
</body></html>"""
