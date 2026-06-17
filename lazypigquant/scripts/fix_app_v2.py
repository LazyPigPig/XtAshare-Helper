#!/usr/bin/env python3
# fix_app.py - programmatically fix app.py
import re

with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Step 1: Remove duplicate "from flask import Flask, jsonify, abort"
# Keep the one BEFORE sys.path.insert, remove the one AFTER it
new_lines = []
seen_sys_insert = False
skip_next = False
i = 0
while i < len(lines):
    line = lines[i]
    stripped = line.strip()
    
    if stripped.startswith('sys.path.insert'):
        seen_sys_insert = True
        new_lines.append(line)
        i += 1
        continue
    
    if seen_sys_insert and stripped == 'from flask import Flask, jsonify, abort':
        # This is the duplicate - skip it, and skip following blank line
        i += 1
        # skip following blank line too
        if i < len(lines) and lines[i].strip() == '':
            i += 1
        seen_sys_insert = False
        continue
    
    new_lines.append(line)
    i += 1

# Step 2: Add "from pnl_engine import calc_daily_pnl_by_stock" 
# right before "app = Flask(__name__)"
content = ''.join(new_lines)
insert_marker = 'sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n\n'
import_line = 'from pnl_engine import calc_daily_pnl_by_stock\n\n'

if 'calc_daily_pnl_by_stock' not in content:
    content = content.replace(
        "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n\napp = Flask",
        "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n\n" + import_line + "app = Flask",
        1
    )

# Step 3: Add per-stock PnL table in build_index_html()
# Insert after "today_section = (...\n        )\n    else:\n        today_section = \"\""
# We need to add the pnl_by_stock table HTML

# First, find where today_section body ends (before "else:")
# We'll insert the table HTML right before the "\n    else:\n        today_section = \"\""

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
            "<td style='text-align:left;padding:6px 10px;'>" + r['name'] + "</td>"
            "<td style='text-align:right;padding:6px 10px;' class=" + hc + ">" + f"{h:+,.0f}" + "</td>"
            "<td style='text-align:right;padding:6px 10px;' class=" + tc + ">" + f"{t:+,.0f}" + "</td>"
            "<td style='text-align:right;padding:6px 10px;' class=" + fc + ">" + f"{f:+,.2f}" + "</td>"
            "</tr>\n"
        )
    
    pnl_table_html = (
        '<div style="margin-top:20px;padding:16px 0;border-top:1px solid var(--border);">\n'
        '  <div style="font-size:13px;color:var(--text-dim);margin-bottom:12px;">'
        '按标的 PnL 明细（持仓盈亏 / 交易盈亏 / 手续费）</div>\n'
        '  <table style="width:100%;border-collapse:collapse;font-size:12px;">\n'
        '    <thead><tr style="background:#161922;">\n'
        '      <th style="padding:6px 10px;text-align:left;color:var(--text-dim);">名称</th>\n'
        '      <th style="padding:6px 10px;text-align:right;color:var(--text-dim);">持仓盈亏</th>\n'
        '      <th style="padding:6px 10px;text-align:right;color:var(--text-dim);">交易盈亏</th>\n'
        '      <th style="padding:6px 10px;text-align:right;color:var(--text-dim);">手续费</th>\n'
        '    </tr></thead>\n'
        '    <tbody>\n' + pnl_table_rows +
        '    </tbody>\n'
        '  </table>\n'
        '</div>\n'
    )
'''

# Insert pnl_table_code into build_index_html, right before "today_section = \"\"\n    \n    # 拼接 HTML"
# Actually, let's insert it right after the today_section body closes
# Find: "            '</div>\\n'        )\n    else:\n        today_section = \"\""
# Replace: add pnl_table_html after the today_section body

old_marker = "            '</div>\\n'        )\n    else:\n        today_section = \"\""
new_block = "            '</div>\\n'        )\n" + pnl_table_html + "    else:\n        today_section = \"\""

# Try the replacement
if old_marker in content and 'pnl_by_stock' not in content:
    content = content.replace(old_marker, new_block, 1)
    print("Step 3: Inserted per-stock PnL table")
else:
    print("Step 3: SKIP - marker not found or already done")
    # Try alternate approach - search for the actual content
    if 'today_section = (' in content and 'pnl_by_stock' not in content:
        print("  Trying alternate approach...")
        # Find the position and do a more targeted replacement
        pass

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Done! Lines:", len(content.split('\n')))
