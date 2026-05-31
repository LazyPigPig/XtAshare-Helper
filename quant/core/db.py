"""
数据库连接与数据加载模块
"""
import pymysql
import pandas as pd


DB_CONFIG = dict(
    host="localhost",
    port=3306,
    user="root",
    password="root123",
    database="qmt_history",
    charset="utf8mb4",
)


def get_conn():
    return pymysql.connect(**DB_CONFIG)


def load_index_price(codes: list[str] | None = None,
                     start: str | None = None,
                     end: str | None = None) -> pd.DataFrame:
    """
    从 index_price 表读取行情数据。
    返回 DataFrame，index 为 (code, timetag)。
    """
    conditions = []
    if codes:
        placeholders = ",".join(["%s"] * len(codes))
        conditions.append(f"code IN ({placeholders})")
    if start:
        conditions.append(f"timetag >= '{start}'")
    if end:
        conditions.append(f"timetag <= '{end}'")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    sql = f"""
        SELECT code, timetag, open, high, low, close, volumn AS volume, amount
        FROM index_price
        {where}
        ORDER BY code, timetag
    """
    with get_conn() as conn:
        params = codes if codes else []
        df = pd.read_sql(sql, conn, params=params, parse_dates=["timetag"])

    df.set_index(["code", "timetag"], inplace=True)
    df = df.astype(float)
    return df


def load_all_codes() -> list[str]:
    sql = "SELECT DISTINCT code FROM index_price ORDER BY code"
    with get_conn() as conn:
        df = pd.read_sql(sql, conn)
    return df["code"].tolist()
