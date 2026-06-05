# QMT 量化交易策略框架

基于 xtquant 对接国金证券 QMT 的 Python 量化交易框架，支持实盘交易和回测。

## 前提条件

### 1. 国金证券 QMT 交易端

- 已安装 **国金证券 QMT 交易端**（路径: `C:\国金证券QMT交易端\`）
- 已登录并保持运行中（进程: `XtItClient.exe`）

### 2. Python 环境

- Python 3.10+，推荐使用 conda 虚拟环境
- 安装 xtquant（迅投官方量化接口）:

```bash
pip install xtquant -i https://pypi.xtquant.com/simple
```

- 当前环境: `C:\ProgramData\miniconda3\envs\ashare`

### 3. 行情服务（miniquote）

`xtdata` 模块通过 RPC 连接 `miniquote.exe:58610` 获取行情数据。
QMT 客户端启动后会自动拉起该服务，无需手动操作。

验证行情服务是否正常:

```bash
netstat -ano | findstr 58610
# 应看到 LISTENING 状态
```

## 项目结构

```
├── common/                          # 公共模块
│   ├── config.py                    # 策略参数、账号配置
│   ├── data_loader.py               # 历史行情下载/CSV导出（也可命令行使用）
│   └── strategy/
│       ├── base.py                  # 策略基类
│       └── demo.py                  # 日内反T策略（先卖后买，保持满仓）
│
├── realtime/                        # 实盘交易
│   ├── callback.py                  # QMT 推送事件回调
│   ├── trader.py                    # 交易接口封装（下单/撤单/查询）
│   ├── market.py                    # 行情订阅（xtdata 实时 K 线）
│   ├── order_manager.py             # 委托状态管理
│   ├── position_manager.py          # 持仓状态管理
│   ├── asset_manager.py             # 资金状态管理
│   └── main.py                      # 实盘入口
│
├── backtest/                        # 回测
│   ├── engine.py                    # 回测引擎（模拟撮合、逐日回放）
│   └── main.py                      # 回测入口
│
└── data/                            # 历史行情 CSV
    ├── 510500.SH_1m.csv
    ├── 510500.SH_5m.csv
    └── 510500.SH_1d.csv
```

## 使用方法

### 下载历史数据

```bash
# 切换到项目目录
cd C:\FileExportQMT\xtquant

# 下载 510500.SH 最近 5 天的 1 分钟数据
C:\ProgramData\miniconda3\envs\ashare\python.exe common/data_loader.py 510500.SH

# 指定日期范围
C:\ProgramData\miniconda3\envs\ashare\python.exe common/data_loader.py 510500.SH -p 1m -s 20250528 -e 20260529

# 下载多个周期
C:\ProgramData\miniconda3\envs\ashare\python.exe common/data_loader.py 510500.SH -p 1d -s 20160529 -e 20260529
```

参数说明:
- `stock_codes` — 股票代码列表（必填）
- `-p / --period` — K线周期: `tick`, `1m`, `5m`, `15m`, `30m`, `1h`, `1d`（默认 1m）
- `-s / --start-date` — 起始日期 YYYYMMDD
- `-e / --end-date` — 结束日期 YYYYMMDD（默认今天）
- `-d / --days-back` — 下载最近 N 天（未指定 start-date 时生效）
- `-o / --output-dir` — 输出目录（默认 data/）

### 运行回测

```bash
cd C:\FileExportQMT\xtquant
C:\ProgramData\miniconda3\envs\ashare\python.exe backtest/main.py
```

回测流程:
1. 加载 `data/` 目录下的历史 CSV 数据
2. 按交易日逐日回放 1 分钟 K 线
3. 调用策略 `on_bar()` 驱动交易信号
4. 模拟撮合（按 bar.close 成交，含佣金+滑点）
5. 输出结果到 `backtest/{时间戳}/`

输出文件:
- `trades.csv` — 逐笔成交明细（日期、时间、方向、价格、数量）
- `daily.csv` — 每交易日日终快照（现金、持仓、市值、总资产）

### 运行实盘

**注意: 实盘会真实下单！请先在模拟环境验证策略。**

```bash
cd C:\FileExportQMT\xtquant
C:\ProgramData\miniconda3\envs\ashare\python.exe realtime/main.py
```

启动流程:
1. 连接 QMT 交易端（通过 userdata_mini 目录）
2. 订阅账号推送（资产、持仓、委托、成交）
3. 加载历史行情预热 SMA 缓冲区
4. 订阅 1 分钟 K 线实时行情
5. 每根新 K 线触发策略 `on_bar()`，产生交易信号后通过 QMT 报单

## 策略说明（日内反T）

标的: **510500.SH**（中证500ETF）
周期: **1 分钟 K 线**

策略逻辑:
1. 开盘满仓持有 510500.SH
2. 每根 K 线计算 SMA(20) 及价格偏离度
3. 价格偏离 > +0.3% → 卖出 1/3 仓位（偏高锁利）
4. 价格偏离 < -0.3% → 买回 1/3 仓位（偏低回补）
5. 14:50 收盘前强制买回至满仓

关键参数（在 `common/config.py` 中配置）:

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `SMA_PERIOD` | 20 | 均线周期 |
| `SELL_THRESHOLD` | 0.003 | 卖出阈值 (+0.3%) |
| `BUY_THRESHOLD` | -0.003 | 买入阈值 (-0.3%) |
| `TRADE_VOLUME_RATIO` | 1/3 | 单次交易比例 |
| `CLOSE_TIME` | "145000" | 收盘平仓时间 |

## 架构说明

### 数据流

```
实盘:
  miniquote.exe (行情引擎)
    → xtdata.subscribe_quote()
      → market.py → strategy.on_bar()
        → trader.buy/sell()
          → XtQuantTrader → QMT 报单

回测:
  CSV 文件
    → BacktestEngine 逐日加载
      → 逐 bar 调用 strategy.on_bar()
        → SimulatedTrader 记录委托
          → 按 bar.close 撮合 → 更新现金/持仓
```

### 每日生命周期

```
on_day_start(YYYYMMDD)
  ├─ 回测: 从引擎读取前一日结算的 position/cash
  └─ 实盘: 从 position_mgr/asset_mgr 读取 QMT 推送数据
      → _sold_today = 0
      → _base_volume = 当日持仓

on_bar(bar)  × ~240 次/天
  ├─ 追加 close 到 _price_buffer
  ├─ 计算 SMA(20) + 偏离度
  ├─ 价格偏高 → 卖出
  ├─ 价格偏低 → 买回
  └─ 14:50后 → 强制平回满仓
```
