"""
fix_app.py - 一次性完成所有修改
1. 修复重复 import
2. 添加 pnl_engine import
3. 在今日表现 section 后添加按标的 PnL 明细表格
"""
import re

with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# ============================================================
# Step 1: 找到重复行并修复
# ============================================================
# 找到所有 "from flask import Flask, jsonify, abort" 的行号
flask_lines = [i for i, l in enumerate(lines) if l.strip() == 'from flask import Flask, jsonify, abort']

# 如果有重复，删掉第二个（保留第一个，它在 sys.path.insert 之前）
if len(flask_lines) >= 2:
    # 删掉第二个
    del lines[flask_lines[1]]
    print(f"Step1: 删掉重复 import（行 {flask_lines[1]+1}）")

# ============================================================
# Step 2: 在 sys.path.insert 之后添加 pnl_engine import
# ============================================================
for i, line in enumerate(lines):
    if 'sys.path.insert' in line:
        # 在下一行（应该是空行）之后插入
        # 找下一个非空行
        j = i + 1
        while j < len(lines) and lines[j].strip() == '':
            j += 1
        # j 现在指向 "app = Flask(...)" 或 "BASE_DIR = ..."
        # 在 j 之前插入 import
        indent = ''
        lines.insert(j, '\nfrom pnl_engine import calc_daily_pnl_by_stock\n')
        print(f"Step2: 插入 import 在行 {j+1}")
        break

# ============================================================
# Step 3: 在今日表现 section 后添加按标的 PnL 明细表格
# ============================================================
# 找到 today_section = "" 的位置，在它之后、html = """!DOCTYPE 之前插入表格
content = ''.join(lines)

# 构建表格 HTML
table_html = (
    '\n    # ---- 按标的 PnL 明细 ----\n'
    '    pnl_by_stock = calc_daily_pnl_by_stock(t_date.replace("-", ""), None)\n'
    '    pnl_table_rows = ""\n'
    '    for r in pnl_by_stock:\n'
    '        h = r["hold_pnl"]\n'
    '        t = r["trade_pnl"]\n'
    '        f = r["trade_fee"]\n'
    '        hc = "positive" if h >= 0 else "negative"\n'
    '        tc = "positive" if t >= 0 else "negative"\n'
    '        fc = "positive" if f >= 0 else "negative"\n'
    '        pnl_table_rows += (\n'
    '            "<tr>"\n'
    '            "<td>" + str(r["SecurityID"]) + "</td>"\n'
    '            "<td style=\\"text-align:left;\\">" + r["name"] + "</td>"\n'
    '            "<td class=\\'' + hc + '\\'>" + f"{h:+,.0f}" + "</td>"\n'
    '            "<td class=\\'' + tc + '\\'>" + f"{t:+,.0f}" + "</td>"\n'
    '            "<td class=\\'' + fc + '\\'>" + f"{f:+,.2f}" + "</td>"\n'
    '            "</tr>\\n"\n'
    '        )\n'
    '    today_section += (\n'
    '        \'<!-- 按标的 PnL 明细 -->\\n\'\n'
    '        \'<div style="margin-top:20px;padding:16px 0;border-top:1px solid var(--border);">\\n\'\n'
    '        \'  <div style="font-size:13px;color:var(--text-dim);margin-bottom:12px;">按标的 PnL 明细（持仓盈亏 / 交易盈亏 / 手续费）</div>\\n\'\n'
    '        \'  <table style="width:100%;border-collapse:collapse;font-size:12px;">\\n\'\n'
    '        \'    <thead><tr style="background:#161922;">\\n\'\n'
    '        \'      <th style="padding:8px 10px;text-align:left;color:var(--text-dim);">代码</th>\\n\'\n'
    '        \'      <th style="padding:8px 10px;text-align:left;color:var(--text-dim);">名称</th>\\n\'\n'
    '        \'      <th style="padding:8px 10px;text-align:right;color:var(--text-dim);">持仓盈亏</th>\\n\'\n'
    '        \'      <th style="padding:8px 10px;text-align:right;color:var(--text-dim);">交易盈亏</th>\\n\'\n'
    '        \'      <th style="padding:8px 10px;text-align:right;color:var(--text-dim);">手续费</th>\\n\'\n'
    '        \'    </tr></thead>\\n\'\n'
    '        \'    <tbody>\' + pnl_table_rows + \'</tbody>\\n\'\n'
    '        \'  </table>\\n\'\n'
    '        \'</div>\\n\'\n'
    '    )\n'
)

# 插入到 today_section = "" 之后
marker = '        today_section = ""\n'
if marker in content and 'pnl_by_stock' not in content:
    idx = content.index(marker) + len(marker)
    content = content[:idx] + table_html + content[idx:]
    print("Step3: 插入按标的 PnL 明细表格")
else:
    print("Step3: SKIP - 未找到插入点或已存在")

# 写回
with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("\n完成！请检查 app.py")
