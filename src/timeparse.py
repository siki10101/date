"""相对时间解析：把时间短语按注入的 today 换算成具体日期与时间。

纯本地确定性计算，不调用大模型；解析不出返回 (None, None)，由调用方提示补录。
支持的表达：今天 / 明天 / 后天 / 周X / 下周三 / N 天后 / HH:MM。
"""

from __future__ import annotations

import re
from datetime import date, timedelta

WEEKDAYS = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
CLOCK_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)")
DAYS_RE = re.compile(r"(\d{1,3})\s*天后")
WEEK_RE = re.compile(r"(下)?\s*周([一二三四五六日天])")


def parse_time_expr(expr, today: date):
    """返回 (due_date: str|None, due_time: str|None)。"""
    if not isinstance(expr, str):
        return None, None
    text = expr.strip()
    if not text:
        return None, None

    due = None

    # 1) 先抽时钟，如 19:00、9:30；抽不到就是 None
    m_clock = CLOCK_RE.search(text)
    clock = f"{int(m_clock.group(1)):02d}:{m_clock.group(2)}" if m_clock else None

    # 2) 抽日期，按明确程度从高到低匹配
    if "今天" in text or "今日" in text:
        due = today
    elif "明天" in text or "明日" in text:
        due = today + timedelta(days=1)
    elif "后天" in text:
        due = today + timedelta(days=2)
    elif (m_days := DAYS_RE.search(text)) is not None:
        n = int(m_days.group(1))
        if 0 <= n <= 365:
            due = today + timedelta(days=n)
    elif (m_week := WEEK_RE.search(text)) is not None:
        target = WEEKDAYS[m_week.group(2)]
        if m_week.group(1):  # "下周三"：下周的周三
            monday_this_week = today - timedelta(days=today.weekday())
            due = monday_this_week + timedelta(days=7 + target)
        else:  # "周三"：从今天起最近的一个周三（含今天）
            delta = (target - today.weekday()) % 7
            due = today + timedelta(days=delta)

    if due is None or due < today:
        return None, None
    return due.isoformat(), clock
