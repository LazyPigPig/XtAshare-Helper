# -*- coding: utf-8 -*-
"""
QMT 策略配置
"""

# 账号配置
ACCOUNT_ID = "8884316669"
ACCOUNT_TYPE = "STOCK"  # 普通证券账户

# QMT 连接路径（userdata_mini 目录）
QMT_PATH = r"C:\国金证券QMT交易端\userdata_mini"
SESSION_ID = "xtquant_session_001"

# 行情配置
STOCK_POOL = ["510500.SH"]  # 中证500ETF
DATA_PERIOD = "1m"           # 1分钟K线

# 策略名称
STRATEGY_NAME = "intraday_reverse_t"

# 日内反T策略参数
SMA_PERIOD = 20            # 均线周期
SELL_THRESHOLD = 0.003     # 卖出阈值（+0.3%）
BUY_THRESHOLD = -0.003     # 买入阈值（-0.3%）
TRADE_VOLUME_RATIO = 1/3   # 单次交易占持仓比例
CLOSE_TIME = "145000"      # 收盘平仓时间（14:50）
