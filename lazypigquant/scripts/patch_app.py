"""Patch app.py to add per-stock PnL table and fix duplicate import."""
import re

path = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\app.py"
with open(path, "r", encoding="utf-8") as f:
    content = f.read()

lines = content.split("\n")

# 1. Remove duplicate import at line 21 (0-indexed: line 20)
# We look for the pattern: blank line, then "from flask import Flask, jsonify, abort"
# right before "BASE_DIR = ..."
new_lines = []
skip_next = False
for i, line in enumerate(lines):
    if skip_next:
        skip_next = False
        continue
    # Line is "from flask import Flask, jsonify, abort" 
    # and the next meaningful line is "BASE_DIR"
    if (line.strip() == "from flask import Flask, jsonify, abort" and
        i + 2 < len(lines) and
        lines[i+1].strip() == "" and
        lines[i+2].strip().startswith("BASE_DIR")):
        # This is the duplicate - skip it and the following blank line
        skip_next = True  # skip the blank line
        continue
    new_lines.append(line)

content = "\n".join(new_lines)

# 2. Add import for calc_daily_pnl_by_stock
# Find: "from flask import Flask, jsonify, abort\n\nimport os"
# Actually, let me just find "from flask import Flask, jsonify, abort"
# and add the import right after the sys.path.insert line
old_import = "from flask import Flask, jsonify, abort"
new_import = "from flask import Flask, jsonify, abort\n\nfrom pnl_engine import calc_daily_pnl_by_stock, shorten_name"
if old_import in content and new_import not in content:
    content = content.replace(old_import, new_import, 1)

# 3. Add per-stock PnL table in today_section
# Find the closing of today_section before the else branch
# Pattern: "            '</div>\n'\n        )\n    else:"
# We need to insert the per-stock table between the last </div> and the closing paren

# Build the per-stock table HTML
per_stock_code = """        # 每股票 PnL 明细
        per_stock = calc_daily_pnl_by_stock(t_date, None)
        if per_stock:
            rows_html = ""
            for s in per_stock:
                sid = str(s.get('SecurityID', ''))
                name = s.get('name', '')
                hp = s.get('hold_pnl', 0)
                tp = s.get('trade_pnl', 0)
                tf = s.get('trade_fee', 0)
                hp_cls = "positive" if hp >= 0 else "negative"
                tp_cls = "positive" if tp >= 0 else "negative"
                rows_html += (
                    '<tr>'
                    '<td style="padding:6px 8px;font-size:13px;">' + sid + '</td>'
                    '<td style="padding:6px 8px;font-size:13px;">' + name + '</td>'
                    '<td style="padding:6px 8px;font-size:13px;text-align:right;" class="' + hp_cls + '">'
                    + _fmt_int(hp) + '</td>'
                    '<td style="padding:6px 8px;font-size:13px;text-align:right;" class="' + tp_cls + '">'
                    + _fmt_int(tp) + '</td>'
                    '<td style="padding:6px 8px;font-size:13px;text-align:right;color:var(--orange);">'
                    + _fmt_int(tf) + '</td>'
                    '</tr>'
                )
            stock_table = (
                '<div style="margin-top:20px;border-top:1px solid var(--border);padding-top:16px;">'
                '<div style="font-size:13px;color:var(--text-dim);margin-bottom:10px;">'
                '各标的 PnL 明细</div>'
                '<table style="width:100%;border-collapse:collapse;">'
                '<thead><tr style="border-bottom:1px solid var(--border);">'
                '<th style="text-align:left;padding:6px 8px;font-size:12px;color:var(--text-dim);">代码</th>'
                '<th style="text-align:left;padding:6px 8px;font-size:12px;color:var(--text-dim);">名称</th>'
                '<th style="text-align:right;padding:6px 8px;font-size:12px;color:var(--text-dim);">持仓盈亏</th>'
                '<th style="text-align:right;padding:6px 8px;font-size:12px;color:var(--text-dim);">交易盈亏</th>'
                '<th style="text-align:right;padding:6px 8px;font-size:12px;color:var(--text-dim);">手续费</th>'
                '</tr></thead><tbody>'
                + rows_html +
                '</tbody></table></div>'
            )
            today_section += stock_table"""

# Find the today_section closing pattern
# "            today_section += stock_table" should be inserted before:
# "        )\n    else:"
old_closing = "            '    </div>\\n'\n            '  </div>\\n'\n            '</div>\\n'\n        )\n    else:"
new_closing = "            '    </div>\\n'\n            '  </div>\\n'\n            '</div>\\n'\n" + per_stock_code + "\n        )\n    else:"

if old_closing in content and "per_stock" not in content:
    content = content.replace(old_closing, new_closing, 1)

with open(path, "w", encoding="utf-8") as f:
    f.write(content)

print("Done patching app.py")
