import pymysql

conn = pymysql.connect(
    host="localhost", port=3306,
    user="root", password="root123",
    database="qmt_history", charset="utf8mb4"
)
cur = conn.cursor()

sqls = [
    """CREATE TABLE IF NOT EXISTS `stock_price` (
        `code` VARCHAR(20) NOT NULL,
        `timetag` DATE NOT NULL,
        `open` DECIMAL(16,4), `high` DECIMAL(16,4),
        `low` DECIMAL(16,4), `close` DECIMAL(16,4),
        `volumn` DECIMAL(20,2), `amount` DECIMAL(24,2),
        PRIMARY KEY (`code`, `timetag`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    """CREATE TABLE IF NOT EXISTS `index_price` (
        `code` VARCHAR(20) NOT NULL,
        `timetag` DATE NOT NULL,
        `open` DECIMAL(16,4), `high` DECIMAL(16,4),
        `low` DECIMAL(16,4), `close` DECIMAL(16,4),
        `volumn` DECIMAL(20,2), `amount` DECIMAL(24,2),
        PRIMARY KEY (`code`, `timetag`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",

    """CREATE TABLE IF NOT EXISTS `fund_price` (
        `code` VARCHAR(20) NOT NULL,
        `timetag` DATE NOT NULL,
        `open` DECIMAL(16,4), `high` DECIMAL(16,4),
        `low` DECIMAL(16,4), `close` DECIMAL(16,4),
        `volumn` DECIMAL(20,2), `amount` DECIMAL(24,2),
        PRIMARY KEY (`code`, `timetag`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

for sql in sqls:
    cur.execute(sql)
    print("OK:", sql[:60])

conn.commit()

# 验证
cur.execute("SHOW TABLES")
print("\n当前表:", cur.fetchall())

conn.close()
