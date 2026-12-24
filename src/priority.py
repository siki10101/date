"""本地优先级判定：按原句信号与本地解析出的日期确定性计算，不让模型猜。

规则（冲突时按 high > low > medium 覆盖）：
- high：出现紧急/硬截止关键词，或截止日期是今天/明天且带钟点；
- low ：出现不急/无约束关键词，或没有截止日期；
- medium：其余情况——有明确截止日期、但不临近也不紧急的普通待办。
"""

from __future__ import annotations

from datetime import date, timedelta

HIGH_WORDS = (
    "紧急", "挺急", "很急", "着急", "急用", "急事", "加急", "赶紧", "尽快",
    "马上", "立刻", "立即", "必须", "截止", "deadline", "重要",
    "别忘了", "别忘", "务必", "火急",
)
LOW_WORDS = (
    "不急", "有空", "随便", "改天", "以后", "顺手", "有机会",
    "闲了", "不赶", "慢慢", "再说", "有空再",
)


def infer_priority(text: str, due_date: str | None = None,
                   due_time: str | None = None, today: date | None = None) -> str:
    """返回 low / medium / high；纯本地确定性计算。"""
    raw = (text or "").lower()
    today = today or date.today()

    # 1) 明确的紧急/临近信号
    if any(word in raw for word in HIGH_WORDS):
        return "high"
    if due_date and due_time and due_date in (
        today.isoformat(), (today + timedelta(days=1)).isoformat()
    ):
        return "high"

    # 2) 明确的不急/无约束信号
    if any(word in raw for word in LOW_WORDS):
        return "low"
    if not due_date:
        return "low"

    # 3) 有明确日期、不临近、无紧急/松弛词：普通安排
    return "medium"


def priority_reason(priority: str) -> str:
    """给前端/命令行展示的简短依据，便于答辩解释。"""
    return {
        "high": "本地规则：含紧急关键词或今明临近且带钟点",
        "low": "本地规则：含不急/无约束词或无截止日期",
        "medium": "本地规则：有明确日期、不临近也不紧急",
    }.get(priority, "手动指定")
