# 每日日志生成脚本
# 路径: Claw/logs/generate_log.py
# 触发: 每天 22:00（由 Windows 任务计划程序调用）
# 功能: 读取当天的 WorkBuddy memory 日志，整理并写入 logs/daily/YYYY-MM-DD.md

import os
import sys
import re
from datetime import datetime

# ===== 配置 =====
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_DIR = os.path.join(os.path.expanduser("~"), "WorkBuddy", "Claw", ".workbuddy", "memory")
OUTPUT_DIR = os.path.join(BASE_DIR, "daily")


def read_memory_today(date_str: str) -> str:
    """读取今天的 WorkBuddy daily memory 文件"""
    path = os.path.join(MEMORY_DIR, f"{date_str}.md")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def read_memory_long() -> str:
    """读取长期记忆 MEMORY.md（用于上下文）"""
    path = os.path.join(MEMORY_DIR, "MEMORY.md")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def generate_log(date_str: str, daily_content: str) -> str:
    """
    根据当天 memory 内容生成 Markdown 日志。
    如果 daily_content 非空，直接以它为基础整理格式；
    否则生成"暂无记录"模板。
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    if not daily_content:
        return f"""# {date_str} 日志

> 生成时间：{now}

今日暂无记录。
"""

    # 直接将当天 memory 内容作为日志主体，加上标题和生成时间
    return f"""# {date_str} 日志

> 生成时间：{now}

---

{daily_content}

---

*本日志由每日定时任务自动生成*
"""


def main():
    date_str = datetime.now().strftime("%Y-%m-%d")

    # 支持命令行手动指定日期，如 python generate_log.py 2026-03-28
    if len(sys.argv) > 1:
        date_str = sys.argv[1]
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            print(f"日期格式错误: {date_str}，应为 YYYY-MM-DD")
            sys.exit(1)

    print(f"[{datetime.now().strftime('%H:%M:%S')}] 开始生成 {date_str} 日志...")

    daily_content = read_memory_today(date_str)
    if daily_content:
        print(f"  读取到当天记忆，长度: {len(daily_content)} 字符")
    else:
        print(f"  当天暂无记忆文件，生成空白模板")

    log_md = generate_log(date_str, daily_content)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, f"{date_str}.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(log_md)

    print(f"  日志已写入: {out_path}")
    print(f"  可访问: http://43.142.141.249:9000/log/{date_str}")


if __name__ == "__main__":
    main()
