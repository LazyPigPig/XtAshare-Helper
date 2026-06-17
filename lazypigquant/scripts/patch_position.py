"""Patch position_view.py: bar charts show only top4 green + top4 red."""
import re

path = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\position_view.py"
with open(path, "r", encoding="utf-8") as f:
    content = f.read()

# ---------------------------------------------------------------
# Step 1: After chg_js line, add top8 computation for bar charts
# ---------------------------------------------------------------
old_js = (
    "    chg_js = json.dumps([r['mv_change'] for r in records])\n"
    "\n"
    "    pnl_cls ="
)

new_js = (
    "    chg_js = json.dumps([r['mv_change'] for r in records])\n"
    "\n"
    "    # ---- 柱状图只取前4大盈利(绿) + 前4大亏损(红) ----\n"
    "    # 持仓盈亏 top8\n"
    "    pnl_sorted = sorted(records, key=lambda x: x['hold_pnl'], reverse=True)\n"
    "    pnl_top_green = [r for r in pnl_sorted if r['hold_pnl'] >= 0][:4]\n"
    "    pnl_top_red   = sorted([r for r in pnl_sorted if r['hold_pnl'] < 0], key=lambda x: x['hold_pnl'])[:4]\n"
    "    pnl_top_records = pnl_top_green + pnl_top_red\n"
    "    pnl_top_records.sort(key=lambda x: x['hold_pnl'])\n"
    "    pnl_top_labels = json.dumps([r['name'] for r in pnl_top_records], ensure_ascii=False)\n"
    "    pnl_top_data   = json.dumps([r['hold_pnl'] for r in pnl_top_records])\n"
    "\n"
    "    # 日市值变化 top8\n"
    "    chg_sorted = sorted(records, key=lambda x: x['mv_change'], reverse=True)\n"
    "    chg_top_green = [r for r in chg_sorted if r['mv_change'] >= 0][:4]\n"
    "    chg_top_red   = sorted([r for r in chg_sorted if r['mv_change'] < 0], key=lambda x: x['mv_change'])[:4]\n"
    "    chg_top_records = chg_top_green + chg_top_red\n"
    "    chg_top_records.sort(key=lambda x: x['mv_change'])\n"
    "    chg_top_labels = json.dumps([r['name'] for r in chg_top_records], ensure_ascii=False)\n"
    "    chg_top_data   = json.dumps([r['mv_change'] for r in chg_top_records])\n"
    "\n"
    "    pnl_cls ="
)
content = content.replace(old_js, new_js, 1)

# ---------------------------------------------------------------
# Step 2: Update pie_height comment (pie chart uses all records, height unchanged)
# No change needed - pie chart still uses all records
# ---------------------------------------------------------------

# ---------------------------------------------------------------
# Step 3: Update JS block - pnlChart and chgChart use top8 data
# ---------------------------------------------------------------
old_pnl_js = (
    "// ---- 持仓盈亏分布 ----\n"
    "new Chart(document.getElementById('pnlChart'), {\n"
    "    type:'bar',\n"
    "    data:{\n"
    "        labels: labels,\n"
    "        datasets:[{\n"
    "            label:'持仓盈亏',\n"
    "            data: pnlData,"
)

new_pnl_js = (
    "// ---- 持仓盈亏分布（只展示前4绿+前4红）----\n"
    "new Chart(document.getElementById('pnlChart'), {\n"
    "    type:'bar',\n"
    "    data:{\n"
    "        labels: pnlTopLabels,\n"
    "        datasets:[{\n"
    "            label:'持仓盈亏',\n"
    "            data: pnlTopData,"
)
content = content.replace(old_pnl_js, new_pnl_js, 1)

old_chg_js = (
    "// ---- 日市值变化分布 ----\n"
    "new Chart(document.getElementById('chgChart'), {\n"
    "    type:'bar',\n"
    "    data:{\n"
    "        labels: labels,\n"
    "        datasets:[{\n"
    "            label:'日市值变化',\n"
    "            data: chgData,"
)

new_chg_js = (
    "// ---- 日市值变化分布（只展示前4绿+前4红）----\n"
    "new Chart(document.getElementById('chgChart'), {\n"
    "    type:'bar',\n"
    "    data:{\n"
    "        labels: chgTopLabels,\n"
    "        datasets:[{\n"
    "            label:'日市值变化',\n"
    "            data: chgTopData,"
)
content = content.replace(old_chg_js, new_chg_js, 1)

# ---------------------------------------------------------------
# Step 4: Add top8 JS variables to the JS block header
# ---------------------------------------------------------------
old_js_header = (
    "const labels = " + " + labels_js + " + "'';\n"
    "const mvData = " + " + mv_js + " + "'';\n"
    "const pnlData = " + " + pnl_js + " + "'';\n"
    "const chgData = " + " + chg_js + " + "'';\n"
)

new_js_header = (
    "const labels = " + " + labels_js + " + "'';\n"
    "const mvData = " + " + mv_js + " + "'';\n"
    "const pnlData = " + " + pnl_js + " + "'';\n"
    "const chgData = " + " + chg_js + " + "'';\n"
    "const pnlTopLabels = " + " + pnl_top_labels + " + "'';\n"
    "const pnlTopData   = " + " + pnl_top_data + " + "'';\n"
    "const chgTopLabels = " + " + chg_top_labels + " + "'';\n"
    "const chgTopData   = " + " + chg_top_data + " + "'';\n"
)
content = content.replace(old_js_header, new_js_header, 1)

# ---------------------------------------------------------------
# Step 5: Adjust bar chart height dynamically based on top8 (max 8 bars)
# ---------------------------------------------------------------
# Find the pnlChart container height and chgChart container height
# Change from fixed 380px to dynamic based on top8 count
old_pnl_height = "style=\"height:380px;\"><canvas id=\"pnlChart\""
new_pnl_height = "style=\"height:\' + Math.max(250, (pnlTopData.length||8)*35 + 40) + \'px;\"><canvas id=\"pnlChart\""
# Actually this is in the HTML part, not JS. Let me find the right spot.
# The HTML is built with parts.append, so the height is hardcoded as 380px
# Let me replace those directly

content = content.replace(
    "'<div class=\"chart-container\" style=\"height:380px;\"><canvas id=\"pnlChart\"></canvas></div>'",
    "'<div class=\"chart-container\" style=\"height:\' + Math.max(250, len(pnl_top_records)*35 + 40) + \'px;\"><canvas id=\"pnlChart\"></canvas></div>'",
    1
)
content = content.replace(
    "'<div class=\"chart-container\" style=\"height:380px;\"><canvas id=\"chgChart\"></canvas></div>'",
    "'<div class=\"chart-container\" style=\"height:\' + Math.max(250, len(chg_top_records)*35 + 40) + \'px;\"><canvas id=\"chgChart\"></canvas></div>'",
    1
)

with open(path, "w", encoding="utf-8") as f:
    f.write(content)

print("Done patching position_view.py")
