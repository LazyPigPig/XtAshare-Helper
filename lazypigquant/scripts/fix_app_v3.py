#!/usr/bin/env python3
# fix_app_v3.py - programmatically fix app.py
import re

with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# ============================================================
# Step 1: Remove duplicate "from flask import Flask, jsonify, abort"
# Keep the one BEFORE sys.path.insert, remove the one AFTER
# ============================================================
flask_import_indices = [i for i, l in enumerate(lines) if l.strip() == 'from flask import Flask, jsonify, abort']

if len(flask_import_indices) >= 2:
    # Keep the first one, remove the second one
    del lines[flask_import_indices[1]]
    print(f"Step 1: Removed duplicate flask import at line {flask_import_indices[1]+1}")

# ============================================================
# Step 2: Add "from pnl_engine import calc_daily_pnl_by_stock"
# Insert after "sys.path.insert(...)" line
# ============================================================
content = ''.join(lines)
insert_marker = 'sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n'

if 'calc_daily_pnl_by_stock' not in content:
    # Find the marker and insert after it
    idx = content.index(insert_marker) + len(insert_marker)
    content = content[:idx] + '\nfrom pnl_engine import calc_daily_pnl_by_stock\n' + content[idx:]
    print("Step 2: Added pnl_engine import")

# ============================================================
# Step 3: Add per-stock PnL detail table to 今日表现 section
# Insert after the today_section body closes
# ============================================================

# Build the pnl_by_stock table HTML
pnl_table_code = '''
    # ---- 按标的 PnL 明细 ----
    pnl_by_stock = calc_daily_pnl_by_stock(t_date.replace("-", ""), None)
    pnl_table_rows = ""
    for r in pnl_by_stock:
        h = r['hold_pnl']
        t = r['trade_pnl']
        f = r['trade_fee']
        hc = '"positive"' if h >= 0 else '"negative"'
        tc = '"positive"' if t >= 0 else '"negative"'
        fc = '"positive"' if f >= 0 else '"negative"'
        pnl_table_rows += (
            "<tr>"
            "<td style='padding:6px 10px;text-align:left;'>" + str(r['SecurityID']) + "</td>"
            "<td style='padding:6px 10px;text-align:left;'>" + r['name'] + "</td>"
            "<td style='padding:6px 10px;text-align:right;' class=" + hc + ">" + f"{h:+,.0f}" + "</td>"
            "<td style='padding:6px 10px;text-align:right;' class=" + tc + ">" + f"{t:+,.0f}" + "</td>"
            "<td style='padding:6px 10px;text-align:right;' class=" + fc + ">" + f"{f:+,.2f}" + "</td>"
            "</tr>\\n"
        )
    pnl_table_html = (
        '<div style="margin-top:20px;padding:16px 0;border-top:1px solid var(--border);">'
        '<div style="font-size:13px;color:var(--text-dim);margin-bottom:12px;">'
        '按标的 PnL 明细（持仓盈亏 / 交易盈亏 / 手续费）</div>'
        '<table style="width:100%;border-collapse:collapse;font-size:12px;">'
        '<thead><tr style="background:#161922;">'
        '  <th style="padding:6px 10px;text-align:left;color:var(--text-dim);">代码</th>'
        '  <th style="padding:6px 10px;text-align:left;color:var(--text-dim);">名称</th>'
        '  <th style="padding:6px 10px;text-align:right;color:var(--text-dim);">持仓盈亏</th>'
        '  <th style="padding:6px 10px;text-align:right;color:var(--text-dim);">交易盈亏</th>'
        '  <th style="padding:6px 10px;text-align:right;color:var(--text-dim);">手续费</th>'
        '</tr></thead>'
        '<tbody>' + pnl_table_rows + '</tbody>'
        '</table></div>'
    )
'''

# Insert pnl_table_code into today_section, before the closing '</div>\\n        )'
# The today_section ends with: '  </div>\\n'        ')</div>\\n'
# We want to insert pnl_table_html before the last '</div>\\n        )'

if 'pnl_by_stock' not in content:
    # Find the end of today_section body
    # It ends with: '  </div>\\n        )'
    # We insert the table HTML before that closing )
    marker = "            '  </div>\\n'        ')</div>\\n'        '  </div>\\n'            '</div>\\n'        )"
    if marker in content:
        idx = content.index(marker)
        content = content[:idx] + pnl_table_code + "        today_section += pnl_table_html + '\\n'\n" + content[idx:]
        print("Step 3: Added per-stock PnL table to 今日表现")
    else:
        print("Step 3: SKIP - marker not found")

# ============================================================
# Write back
# ============================================================
with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Done! File written.")
print("Lines:", len(content.split('\n')))
