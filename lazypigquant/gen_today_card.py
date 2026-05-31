"""
生成今日表现数据卡片图片
"""
from PIL import Image, ImageDraw, ImageFont
import os

# ── 数据 ──────────────────────────────────────────────────
date       = "2026-05-27"
total_pnl  = -2673.37
daily_ret  = -0.5094112857074231
hold_pnl   = -2686.8
trade_pnl  = 18.9
fee        = -5.4717
trade_cnt  = 29

# ── 颜色 ──────────────────────────────────────────────────
BG        = (15, 17, 23)       # #0f1117
CARD_BG   = (26, 29, 39)      # #1a1d27
BORDER    = (42, 46, 59)       # #2a2e3b
TEXT      = (224, 224, 224)     # #e0e0e0
TEXT_DIM  = (136, 136, 136)    # #888
GREEN     = (34, 197, 94)      # #22c55e
RED       = (239, 68, 68)      # #ef4444
ORANGE    = (245, 158, 11)     # #f59e0b
PURPLE    = (168, 85, 247)     # #a855f7
BLUE      = (59, 130, 246)     # #3b82f6
WHITE     = (255, 255, 255)

def color(v):
    return GREEN if v >= 0 else RED

def fmt_pnl(v):
    return f"{v:+,.0f}"

def fmt_pct(v):
    return f"{v:+.2f}%"

# ── 布局参数 ──────────────────────────────────────────────
PAD_X  = 48
PAD_Y  = 36
CARD_GAP = 20        # 卡片之间的间距
CORNER  = 14

# 尝试加载字体
def font(size):
    paths = [
        "C:/Windows/Fonts/msyh.ttc",      # 微软雅黑
        "C:/Windows/Fonts/simhei.ttf",    # 黑体
        "C:/Windows/Fonts/simsun.ttc",    # 宋体
    ]
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()

# ── 计算尺寸 ──────────────────────────────────────────────
# 标题区高度
title_h = 80

# 6 个指标卡片：3 列 × 2 行
card_w = 240
card_h = 110
grid_cols = 3
grid_rows = 2
grid_gap_x = 24
grid_gap_y = 20

grid_total_w = grid_cols * card_w + (grid_cols - 1) * grid_gap_x
grid_total_h = grid_rows * card_h + (grid_rows - 1) * grid_gap_y

total_w = grid_total_w + PAD_X * 2
total_h = title_h + grid_total_h + PAD_Y * 2

# ── 创建画布 ──────────────────────────────────────────────
img  = Image.new("RGB", (total_w, total_h), BG)
d    = ImageDraw.Draw(img)

# ── 标题 ──────────────────────────────────────────────────
title_font  = font(22)
label_font   = font(12)
value_font   = font(28)
sub_font     = font(11)

# 图标（用文字代替）
d.text((PAD_X, 24), "📅", font=font(20), fill=TEXT_DIM)
d.text((PAD_X + 28, 24), f"今日表现（{date}）", font=title_font, fill=WHITE)

# ── 绘制卡片 ──────────────────────────────────────────────
metrics = [
    ("当日盈亏",  total_pnl,  fmt_pnl(total_pnl),  None),
    ("当日收益率", daily_ret,  fmt_pct(daily_ret),  None),
    ("持仓盈亏",  hold_pnl,   fmt_pnl(hold_pnl),   None),
    ("交易盈亏",  trade_pnl,  fmt_pnl(trade_pnl),  None),
    ("手续费",    fee,        f"{fee:,.0f}",        "orange"),
    ("成交笔数",  trade_cnt,  f"{trade_cnt} 笔",    "blue"),
]

for idx, (label, val, val_str, mode) in enumerate(metrics):
    row = idx // grid_cols
    col = idx % grid_cols
    x0  = PAD_X + col * (card_w + grid_gap_x)
    y0  = title_h + row * (card_h + grid_gap_y)

    # 卡片背景 + 圆角边框
    d.rounded_rectangle(
        [x0, y0, x0 + card_w, y0 + card_h],
        radius=CORNER,
        fill=CARD_BG,
        outline=BORDER,
        width=1,
    )

    # 标签（顶部居中）
    lb = d.textbbox((0, 0), label, font=label_font)
    lw = lb[2] - lb[0]
    lx = x0 + (card_w - lw) // 2
    d.text((lx, y0 + 16), label, font=label_font, fill=TEXT_DIM)

    # 数值（居中）
    if mode == "orange":
        vc = ORANGE
    elif mode == "blue":
        vc = BLUE
    else:
        vc = color(val)

    # 数值可能带 +/-
    vtxt = val_str
    vb = d.textbbox((0, 0), vtxt, font=value_font)
    vw = vb[2] - vb[0]
    vx = x0 + (card_w - vw) // 2
    d.text((vx, y0 + 40), vtxt, font=value_font, fill=vc)

# ── 保存 ──────────────────────────────────────────────────
out = r"C:\Users\Administrator\WorkBuddy\Claw\lazypigquant\today_performance.png"
img.save(out, "PNG")
print(f"✅ 已保存: {out}")
print(f"   尺寸: {total_w}×{total_h}")
