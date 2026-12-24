"""本地时间解析：把时间短语按注入的 today 换算成具体日期与时间。

纯本地确定性计算，不调用大模型；解析不出返回 (None, None)，由调用方提示补录。
支持的表达：今天 / 明天 / 后天 / 周X / 下周三 / N 天后 / 1月8号 / 2027年1月8号 /
2027-01-08 / HH:MM，以及它们的组合（如「1月8号 19:00」）。

规则：无年份的「M月D日」若今年已过则顺延到明年；带年份的过去日期一律拒绝，不猜。
"""

from __future__ import annotations

import re
from datetime import date, timedelta

WEEKDAYS = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
CLOCK_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)")
DAYS_RE = re.compile(r"(\d{1,3})\s*天后")
WEEK_RE = re.compile(r"(下)?\s*周([一二三四五六日天])")
ISO_DATE_RE = re.compile(r"(?<!\d)(\d{4})-(1[0-2]|0?[1-9])-(3[01]|[12]\d|0?[1-9])(?!\d)")
CN_DATE_RE = re.compile(
    r"(?:(?P<y>\d{4})\s*年)?\s*(?P<m>1[0-2]|0?[1-9])\s*月\s*(?P<d>3[01]|[12]\d|0?[1-9])\s*[日号]"
)


def _absolute_date(text: str, today: date):
    """优先匹配明确的年月日；返回 date 或 None，非法日期（如 2月30日）返回 None。"""
    m = ISO_DATE_RE.search(text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = CN_DATE_RE.search(text)
    if not m:
        return None
    year = int(m.group("y")) if m.group("y") else today.year
    month, day = int(m.group("m")), int(m.group("d"))
    try:
        due = date(year, month, day)
    except ValueError:
        return None
    if year == today.year and not m.group("y") and due < today:
        # 无年份且今年已过：顺延到明年（如 12 月说「1 月 8 号」）
        try:
            due = date(year + 1, month, day)
        except ValueError:
            return None
    return due


def parse_time_expr(expr, today: date):
    """返回 (due_date: str|None, due_time: str|None)。"""
    if not isinstance(expr, str):
        return None, None
    text = expr.strip()
    if not text:
        return None, None

    # 1) 先抽时钟，如 19:00、9:30；抽不到就是 None
    m_clock = CLOCK_RE.search(text)
    clock = f"{int(m_clock.group(1)):02d}:{m_clock.group(2)}" if m_clock else None

    # 2) 抽日期，按明确程度从高到低匹配
    due = _absolute_date(text, today)
    if due is None:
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


def strip_time_expr(text: str) -> str:
    """从原句中去掉已识别的时间片段，用于给固定格式表单预填标题。"""
    result = text
    for pattern in (ISO_DATE_RE, CN_DATE_RE, CLOCK_RE, DAYS_RE, WEEK_RE):
        result = pattern.sub(" ", result)
    for word in ("今天", "今日", "明天", "明日", "后天", "前", "之前", "以前", "的时候", "帮我", "记得"):
        result = result.replace(word, " ")
    result = re.sub(r"[\s,，。、；;：:!！?？]+", " ", result).strip()
    return result
