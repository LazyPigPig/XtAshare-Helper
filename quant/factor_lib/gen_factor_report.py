"""生成因子库可视化 HTML 报告"""
import json, os
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import base64
from io import BytesIO

FACTOR_DB_PATH = os.path.join(os.path.dirname(__file__), "factor_library.json")
OUTPUT_PATH    = os.path.join(os.path.dirname(__file__), "factor_library_report.html")

def setup_font():
    for name in ["Microsoft YaHei","SimHei","SimSun"]:
        if any(f.name == name for f in fm.fontManager.ttflist):
            matplotlib.rcParams["font.family"] = name
            matplotlib.rcParams["axes.unicode_minus"] = False
            return
setup_font()

def fig_b64(fig):
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode()
    plt.close(fig)
    return b64

# 加载因子库
with open(FACTOR_DB_PATH, "r", encoding="utf-8") as f:
    library = json.load(f)

df = pd.DataFrame(library)
df["abs_icir"] = df["icir"].abs()
df = df.sort_values("abs_icir", ascending=False).reset_index(drop=True)
df.index += 1

# ── 图1: ICIR 条形图 ──
fig1, ax1 = plt.subplots(figsize=(12, max(4, len(df)*0.32)))
colors = ["#e84393" if v > 0 else "#4a90d9" for v in df["icir"]]
bars = ax1.barh(range(len(df)), df["icir"].values, color=colors, edgecolor="white", linewidth=0.4)
ax1.axvline(0, color="black", linewidth=0.8)
ax1.set_yticks(range(len(df)))
ax1.set_yticklabels([f"F{i+1}" for i in range(len(df))], fontsize=8)
ax1.set_xlabel("ICIR")
ax1.set_title("因子 ICIR 排名（粉色=正向，蓝色=反向）")
ax1.grid(alpha=0.3, axis="x")
for i, v in enumerate(df["icir"].values):
    ax1.text(v + (0.005 if v >= 0 else -0.005), i,
             f"{v:+.3f}", va="center", ha="left" if v >= 0 else "right", fontsize=7)
img1 = fig_b64(fig1)

# ── 图2: IC均值 vs 胜率散点图 ──
fig2, ax2 = plt.subplots(figsize=(8, 5))
sc = ax2.scatter(df["ic_mean"], df["win_rate"],
                 c=df["icir"], cmap="RdYlGn", s=80,
                 vmin=-0.5, vmax=0.5, edgecolors="gray", linewidths=0.4)
plt.colorbar(sc, ax=ax2, label="ICIR")
ax2.axhline(0.5, color="gray", linestyle="--", linewidth=0.8, alpha=0.6)
ax2.axvline(0,   color="gray", linestyle="--", linewidth=0.8, alpha=0.6)
ax2.set_xlabel("IC 均值")
ax2.set_ylabel("胜率")
ax2.set_title("因子 IC均值 vs 胜率")
for i, row in df.iterrows():
    ax2.annotate(f"F{i}", (row["ic_mean"], row["win_rate"]),
                 fontsize=7, ha="left", xytext=(3,3), textcoords="offset points")
ax2.grid(alpha=0.2)
img2 = fig_b64(fig2)

# ── 图3: 训练时间分布 ──
fig3, ax3 = plt.subplots(figsize=(10, 3))
dates = pd.to_datetime(df["train_label"])
ax3.scatter(dates, df["abs_icir"], c=df["icir"]>0,
            cmap="RdYlGn", s=60, edgecolors="gray", linewidths=0.4)
ax3.set_xlabel("挖掘时间")
ax3.set_ylabel("|ICIR|")
ax3.set_title("因子挖掘时间分布")
ax3.grid(alpha=0.3)
img3 = fig_b64(fig3)

# ── 表格 HTML ──
def row_html(i, row):
    icir_c = "#e84393" if row["icir"] > 0 else "#4a90d9"
    wr_c   = "#27ae60" if row["win_rate"] > 0.55 else ("#e74c3c" if row["win_rate"] < 0.45 else "#666")
    expr   = row["expression"]
    short  = (expr[:80] + "...") if len(expr) > 80 else expr
    return f"""<tr>
      <td style="color:#999;font-size:12px">{i}</td>
      <td style="color:{icir_c};font-weight:700">{row['icir']:+.4f}</td>
      <td>{row['ic_mean']:+.5f}</td>
      <td style="color:{wr_c}">{row['win_rate']:.3f}</td>
      <td style="font-size:11px;font-family:monospace" title="{expr}">{short}</td>
      <td style="font-size:11px;color:#999">{row['train_label']}</td>
    </tr>"""

rows_html = "\n".join(row_html(i, row) for i, row in df.iterrows())

# 统计摘要
n_pos = (df["icir"] > 0).sum()
n_neg = (df["icir"] < 0).sum()
best  = df.iloc[0]

html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>GP量价因子库报告</title>
<style>
  *{{ box-sizing:border-box;margin:0;padding:0; }}
  body{{ font-family:'Segoe UI',Arial,sans-serif;background:#f4f6fb;color:#2c3e50; }}
  header{{ background:linear-gradient(135deg,#1a1a2e,#16213e);color:#fff;padding:28px 40px; }}
  header h1{{ font-size:22px;letter-spacing:2px; }}
  header p{{ margin-top:6px;opacity:.7;font-size:13px; }}
  .container{{ max-width:1200px;margin:28px auto;padding:0 20px; }}
  .card{{ background:#fff;border-radius:12px;padding:22px 26px;margin-bottom:22px;
          box-shadow:0 2px 12px rgba(0,0,0,.07); }}
  .card h2{{ font-size:15px;color:#1a1a2e;border-left:4px solid #e84393;
             padding-left:10px;margin-bottom:16px; }}
  .stat-grid{{ display:grid;grid-template-columns:repeat(4,1fr);gap:14px; }}
  .stat{{ background:#f8f9fc;border-radius:8px;padding:14px 16px; }}
  .stat .lbl{{ font-size:11px;color:#7f8c8d;margin-bottom:4px; }}
  .stat .val{{ font-size:22px;font-weight:700; }}
  img{{ width:100%;border-radius:6px; }}
  .two-col{{ display:grid;grid-template-columns:1fr 1fr;gap:18px; }}
  table{{ width:100%;border-collapse:collapse;font-size:13px; }}
  th{{ background:#1a1a2e;color:#fff;padding:9px 12px;text-align:center; }}
  td{{ padding:7px 12px;text-align:center;border-bottom:1px solid #f0f0f0;vertical-align:middle; }}
  tr:hover td{{ background:#fdf0f7; }}
  td:nth-child(5){{ text-align:left; }}
  .badge{{ display:inline-block;padding:2px 8px;border-radius:10px;
           font-size:11px;font-weight:600; }}
  .pos{{ background:#fde8f3;color:#e84393; }}
  .neg{{ background:#e8f0fd;color:#4a90d9; }}
  @media(max-width:700px){{ .stat-grid,.two-col{{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<header>
  <h1>GP 量价因子库报告</h1>
  <p>基于 qmt_history.index_price | 2020-01-01 ~ 2026-02-13 | 生成时间：{pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</p>
</header>
<div class="container">

  <!-- 摘要 -->
  <div class="card">
    <h2>因子库摘要</h2>
    <div class="stat-grid">
      <div class="stat">
        <div class="lbl">入库因子总数</div>
        <div class="val" style="color:#e84393">{len(df)}</div>
      </div>
      <div class="stat">
        <div class="lbl">正向因子（ICIR&gt;0）</div>
        <div class="val" style="color:#27ae60">{n_pos}</div>
      </div>
      <div class="stat">
        <div class="lbl">反向因子（ICIR&lt;0）</div>
        <div class="val" style="color:#4a90d9">{n_neg}</div>
      </div>
      <div class="stat">
        <div class="lbl">最高 |ICIR|</div>
        <div class="val">{best['abs_icir']:.4f}</div>
      </div>
    </div>
  </div>

  <!-- 最强因子 -->
  <div class="card">
    <h2>Top 5 因子（按 |ICIR| 排序）</h2>
    <table>
      <tr><th>#</th><th>ICIR</th><th>IC均值</th><th>胜率</th><th>表达式</th><th>挖掘日期</th></tr>
      {"".join(row_html(i,row) for i,row in df.head(5).iterrows())}
    </table>
  </div>

  <!-- ICIR图 -->
  <div class="card">
    <h2>全部因子 ICIR 排名</h2>
    <img src="data:image/png;base64,{img1}" alt="ICIR">
  </div>

  <!-- 散点 + 时间 -->
  <div class="two-col">
    <div class="card">
      <h2>IC均值 vs 胜率</h2>
      <img src="data:image/png;base64,{img2}" alt="scatter">
    </div>
    <div class="card">
      <h2>挖掘时间分布</h2>
      <img src="data:image/png;base64,{img3}" alt="timeline">
    </div>
  </div>

  <!-- 完整因子表 -->
  <div class="card">
    <h2>完整因子列表</h2>
    <table>
      <tr><th>#</th><th>ICIR</th><th>IC均值</th><th>胜率</th><th>表达式</th><th>挖掘日期</th></tr>
      {rows_html}
    </table>
  </div>

</div>
</body>
</html>
"""

with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
    f.write(html)
print(f"报告已生成：{OUTPUT_PATH}")
