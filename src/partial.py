"""降级预填：AI 不可用或说不清时，本地尽量把能确定的字段先填好。

纯确定性逻辑，不调用任何模型；只填能从原文可靠解析出的字段，
其余（优先级、标签）保留默认值并明确提示用户确认，绝不猜。
"""

from __future__ import annotations

from datetime import date

try:
    from src.priority import infer_priority
    from src.timeparse import parse_time_expr, strip_time_expr
except ImportError:  # 直接运行 python src/cli.py 时
    from priority import infer_priority
    from timeparse import parse_time_expr, strip_time_expr

MAX_TITLE_LEN = 80


def suggest_manual(text, today: date | None = None) -> dict:
    """返回固定格式表单的预填建议与未能确定的字段列表。"""
    today = today or date.today()
    raw = (text or "").strip()
    if not raw:
        return {
            "title": "", "due_date": None, "due_time": None,
            "priority": "medium", "tags": [], "uncertain": ["标题", "截止日期"],
        }

    due_date, due_time = parse_time_expr(raw, today)
    title = (strip_time_expr(raw) or raw).strip()[:MAX_TITLE_LEN]
    uncertain = []
    if not title:
        uncertain.append("标题")
    if not due_date:
        uncertain.append("截止日期")
    if not due_time:
        uncertain.append("截止时间")

    return {
        "title": title,
        "due_date": due_date,
        "due_time": due_time,
        "priority": infer_priority(raw, due_date, due_time, today),
        "tags": [],
        "uncertain": uncertain,
    }


def format_suggestion_command(suggestion: dict) -> str:
    """把预填建议拼成一条可直接复制的固定格式命令。"""
    parts = ["add", "--title", f'"{suggestion["title"]}"']
    if suggestion.get("due_date"):
        parts += ["--due", suggestion["due_date"]]
    if suggestion.get("due_time"):
        parts += ["--time", suggestion["due_time"]]
    return " ".join(parts)
