"""
报告生成模块 —— 输出 HTML 可视化报告
"""
import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import base64
from io import BytesIO


def _setup_chinese_font():
    """自动寻找并设置系统中文字体"""
    candidates = [
        "Microsoft YaHei", "SimHei", "SimSun", "FangSong",
        "STHeiti", "PingFang SC", "WenQuanYi Micro Hei",
    ]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            matplotlib.rcParams["font.family"] = name
            matplotlib.rcParams["axes.unicode_minus"] = False
            return
    for f in fm.fontManager.ttflist:
        if any(k in f.name for k in ["Hei", "Song", "Kai", "YaHei", "Gothic"]):
            matplotlib.rcParams["font.family"] = f.name
            matplotlib.rcParams["axes.unicode_minus"] = False
            return

_setup_chinese_font()


def _fig_to_b64(fig) -> str:
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode()
    plt.close(fig)
    return b64


def plot_nav(nav_port: pd.Series, nav_bench: pd.Series) -> str:
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(nav_port.index, nav_port.values, label="多因子组合", color="#e84393", linewidth=1.5)
    ax.plot(nav_bench.index, nav_bench.values, label="基准（等权）", color="#4a90d9",
            linewidth=1.2, linestyle="--", alpha=0.8)
    ax.set_title("净值曲线对比", fontsize=13)
    ax.legend()
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=6))
    plt.xticks(rotation=30)
    ax.grid(alpha=0.3)
    return _fig_to_b64(fig)


def plot_drawdown(nav_port: pd.Series) -> str:
    dd = nav_port / nav_port.cummax() - 1
    fig, ax = plt.subplots(figsize=(12, 3))
    ax.fill_between(dd.index, dd.values, 0, color="#e84393", alpha=0.4, label="回撤")
    ax.plot(dd.index, dd.values, color="#e84393", linewidth=0.8)
    ax.set_title("组合回撤", fontsize=13)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=6))
    plt.xticks(rotation=30)
    ax.grid(alpha=0.3)
    return _fig_to_b64(fig)


def plot_monthly_excess(monthly_excess: pd.Series) -> str:
    colors = ["#27ae60" if v >= 0 else "#e74c3c" for v in monthly_excess.values]
    fig, ax = plt.subplots(figsize=(12, 3))
    ax.bar(monthly_excess.index, monthly_excess.values, color=colors,
           width=20, edgecolor="white", linewidth=0.5)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_title("月度超额收益", fontsize=13)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=6))
    plt.xticks(rotation=30)
    ax.grid(alpha=0.3, axis="y")
    return _fig_to_b64(fig)


def plot_factor_corr(factor_df: pd.DataFrame) -> str:
    if factor_df.empty or factor_df.shape[1] == 0:
        # 无因子数据时返回空白图
        fig, ax = plt.subplots(figsize=(6, 3))
        ax.text(0.5, 0.5, "暂无因子相关性数据", ha="center", va="center",
                fontsize=13, transform=ax.transAxes)
        ax.axis("off")
        return _fig_to_b64(fig)
    sample = factor_df.dropna().sample(min(5000, len(factor_df)), random_state=42)
    corr = sample.corr()
    fig, ax = plt.subplots(figsize=(8, 6))
    im = ax.imshow(corr, cmap="RdYlGn", vmin=-1, vmax=1)
    plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    ax.set_xticks(range(len(corr.columns)))
    ax.set_yticks(range(len(corr.columns)))
    ax.set_xticklabels(corr.columns, rotation=45, ha="right", fontsize=9)
    ax.set_yticklabels(corr.columns, fontsize=9)
    ax.set_title("因子相关性热图", fontsize=13)
    for i in range(len(corr)):
        for j in range(len(corr)):
            ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center",
                    fontsize=7, color="black")
    return _fig_to_b64(fig)


def generate_report(metrics: dict,
                    selection_df: pd.DataFrame,
                    factor_df: pd.DataFrame,
                    config: dict,
                    output_path: str) -> None:

    img_nav  = plot_nav(metrics["nav_port"], metrics["nav_bench"])
    img_dd   = plot_drawdown(metrics["nav_port"])
    img_me   = plot_monthly_excess(metrics["monthly_excess"])
    img_corr = plot_factor_corr(factor_df.droplevel("code"))

    # 最新一期选股结果
    latest_date = selection_df["timetag"].max()
    latest = selection_df[
        (selection_df["timetag"] == latest_date) & selection_df["selected"]
    ][["code", "score", "rank"]].sort_values("rank")
    latest_html = latest.to_html(index=False, float_format="{:.4f}".format,
                                  classes="table", border=0)

    metrics_rows = ""
    labels = {
        "ann_return_port":    ("组合年化收益", True),
        "ann_return_bench":   ("基准年化收益", True),
        "ann_vol_port":       ("组合年化波动", False),
        "sharpe_port":        ("组合夏普比率", True),
        "sharpe_bench":       ("基准夏普比率", True),
        "max_drawdown_port":  ("组合最大回撤", False),
        "max_drawdown_bench": ("基准最大回撤", False),
        "calmar_port":        ("组合卡玛比率", True),
        "win_rate_daily":     ("日胜率",        True),
    }
    for k, (label, good_high) in labels.items():
        val = metrics.get(k, "—")
        if isinstance(val, float):
            display = f"{val*100:.2f}%" if "return" in k or "drawdown" in k or "rate" in k else f"{val:.4f}"
        else:
            display = str(val)
        color = ""
        if isinstance(val, float):
            if good_high:
                color = "color:#27ae60" if val > 0 else "color:#e74c3c"
            else:
                color = "color:#e74c3c" if val < -0.1 else "color:#27ae60"
        metrics_rows += f"<tr><td>{label}</td><td style='{color};font-weight:600'>{display}</td></tr>\n"

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>多因子选股回测报告</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #f4f6fb; color: #2c3e50; }}
  header {{ background: linear-gradient(135deg,#1a1a2e,#16213e); color: #fff; padding: 28px 40px; }}
  header h1 {{ font-size: 24px; letter-spacing: 2px; }}
  header p  {{ margin-top: 6px; opacity: .7; font-size: 13px; }}
  .container {{ max-width: 1100px; margin: 30px auto; padding: 0 20px; }}
  .card {{ background: #fff; border-radius: 12px; padding: 24px; margin-bottom: 24px;
           box-shadow: 0 2px 12px rgba(0,0,0,.07); }}
  .card h2 {{ font-size: 16px; color: #1a1a2e; border-left: 4px solid #e84393;
              padding-left: 10px; margin-bottom: 16px; }}
  .metrics-grid {{ display: grid; grid-template-columns: repeat(3,1fr); gap: 16px; }}
  .metric-item {{ background: #f8f9fc; border-radius: 8px; padding: 14px 18px; }}
  .metric-item .label {{ font-size: 12px; color: #7f8c8d; margin-bottom: 4px; }}
  .metric-item .value {{ font-size: 22px; font-weight: 700; }}
  table.table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  table.table th {{ background: #1a1a2e; color: #fff; padding: 8px 12px; text-align: center; }}
  table.table td {{ padding: 7px 12px; text-align: center; border-bottom: 1px solid #f0f0f0; }}
  table.table tr:hover td {{ background: #fdf0f7; }}
  img {{ width: 100%; border-radius: 6px; }}
  .config-list {{ display: flex; flex-wrap: wrap; gap: 12px; }}
  .config-item {{ background: #f0f4ff; border-radius: 6px; padding: 6px 14px; font-size: 13px; }}
  .config-item b {{ color: #1a1a2e; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
  @media(max-width:700px) {{ .metrics-grid,.two-col{{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<header>
  <h1>📊 多因子选股回测报告</h1>
  <p>基于 qmt_history.index_price | 生成时间：{pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</p>
</header>
<div class="container">

  <!-- 配置信息 -->
  <div class="card">
    <h2>策略配置</h2>
    <div class="config-list">
      <div class="config-item"><b>回测区间：</b>{config.get('start','—')} ~ {config.get('end','—')}</div>
      <div class="config-item"><b>调仓频率：</b>{config.get('rebalance_freq','月末')}</div>
      <div class="config-item"><b>选股数量：</b>Top {config.get('topn',10)}</div>
      <div class="config-item"><b>标的数量：</b>{config.get('n_codes','—')} 个指数</div>
      <div class="config-item"><b>因子数量：</b>{config.get('n_factors','—')} 个</div>
    </div>
  </div>

  <!-- 绩效指标 -->
  <div class="card">
    <h2>核心绩效指标</h2>
    <div class="metrics-grid">
      <div class="metric-item">
        <div class="label">组合年化收益</div>
        <div class="value" style="color:#e84393">{metrics['ann_return_port']*100:.2f}%</div>
      </div>
      <div class="metric-item">
        <div class="label">基准年化收益</div>
        <div class="value" style="color:#4a90d9">{metrics['ann_return_bench']*100:.2f}%</div>
      </div>
      <div class="metric-item">
        <div class="label">夏普比率</div>
        <div class="value">{metrics['sharpe_port']:.3f}</div>
      </div>
      <div class="metric-item">
        <div class="label">最大回撤</div>
        <div class="value" style="color:#e74c3c">{metrics['max_drawdown_port']*100:.2f}%</div>
      </div>
      <div class="metric-item">
        <div class="label">卡玛比率</div>
        <div class="value">{metrics['calmar_port']:.3f}</div>
      </div>
      <div class="metric-item">
        <div class="label">日胜率</div>
        <div class="value">{metrics['win_rate_daily']*100:.1f}%</div>
      </div>
    </div>
  </div>

  <!-- 净值曲线 -->
  <div class="card">
    <h2>净值曲线</h2>
    <img src="data:image/png;base64,{img_nav}" alt="净值曲线">
  </div>

  <!-- 回撤 + 月度超额 -->
  <div class="two-col">
    <div class="card">
      <h2>组合回撤</h2>
      <img src="data:image/png;base64,{img_dd}" alt="回撤">
    </div>
    <div class="card">
      <h2>月度超额收益</h2>
      <img src="data:image/png;base64,{img_me}" alt="月度超额">
    </div>
  </div>

  <!-- 因子相关性 -->
  <div class="card">
    <h2>因子相关性热图</h2>
    <img src="data:image/png;base64,{img_corr}" alt="因子相关性">
  </div>

  <!-- 最新选股 -->
  <div class="card">
    <h2>最新一期选股结果（{pd.Timestamp(latest_date).strftime('%Y-%m-%d')}）</h2>
    {latest_html}
  </div>

</div>
</body>
</html>
"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"[报告] 已生成：{output_path}")
