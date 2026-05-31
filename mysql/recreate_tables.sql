-- 重建三张行情表
USE qmt_history;

CREATE TABLE IF NOT EXISTS `stock_price` (
    `code`    VARCHAR(20)    NOT NULL,
    `timetag` DATE           NOT NULL,
    `open`    DECIMAL(16,4),
    `high`    DECIMAL(16,4),
    `low`     DECIMAL(16,4),
    `close`   DECIMAL(16,4),
    `volumn`  DECIMAL(20,2),
    `amount`  DECIMAL(24,2),
    PRIMARY KEY (`code`, `timetag`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `index_price` (
    `code`    VARCHAR(20)    NOT NULL,
    `timetag` DATE           NOT NULL,
    `open`    DECIMAL(16,4),
    `high`    DECIMAL(16,4),
    `low`     DECIMAL(16,4),
    `close`   DECIMAL(16,4),
    `volumn`  DECIMAL(20,2),
    `amount`  DECIMAL(24,2),
    PRIMARY KEY (`code`, `timetag`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fund_price` (
    `code`    VARCHAR(20)    NOT NULL,
    `timetag` DATE           NOT NULL,
    `open`    DECIMAL(16,4),
    `high`    DECIMAL(16,4),
    `low`     DECIMAL(16,4),
    `close`   DECIMAL(16,4),
    `volumn`  DECIMAL(20,2),
    `amount`  DECIMAL(24,2),
    PRIMARY KEY (`code`, `timetag`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
