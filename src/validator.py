"""F1 AI 草稿校验层：模型输出必须先过本闸门，才能进入本地存储。"""

from __future__ import annotations

import json
from typing import Any, Dict

ALLOWED_KEYS = frozenset({"title", "priority", "tags", "time_expr"})
MAX_INPUT_LEN = 200
MAX_TITLE_LEN = 80
MAX_TAGS = 5
PRIORITIES = ("low", "medium", "high")


class DraftError(ValueError):
    """模型草稿不符合规则，需拒收并降级。"""


def parse_draft(raw: str, original_input: str) -> Dict[str, Any]:
    """把模型返回的 JSON 文本解析并校验为合法草稿；不合格抛 DraftError。"""
    if not isinstance(original_input, str) or not (1 <= len(original_input.strip()) <= MAX_INPUT_LEN):
        raise DraftError("输入须为 1~200 字")
    if not isinstance(raw, str):
        raise DraftError("模型输出须为字符串")
    try:
        data = json.loads(raw.strip())
    except json.JSONDecodeError as exc:
        raise DraftError(f"模型输出不是合法 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise DraftError("模型输出顶层须为 JSON 对象")
    if set(data.keys()) != ALLOWED_KEYS:
        raise DraftError("字段须恰好为 title / priority / tags / time_expr")

    title, priority = data["title"], data["priority"]
    tags, time_expr = data["tags"], data["time_expr"]

    if not isinstance(title, str) or not (1 <= len(title.strip()) <= MAX_TITLE_LEN):
        raise DraftError("标题长度须为 1~80 字")
    if priority not in PRIORITIES:
        raise DraftError("优先级只能是 low / medium / high")
    if (not isinstance(tags, list) or len(tags) > MAX_TAGS
            or not all(isinstance(t, str) and 1 <= len(t.strip()) <= 20 for t in tags)):
        raise DraftError("tags 须为不超过 5 项的 1~20 字字符串数组")
    if not isinstance(time_expr, str):
        raise DraftError("time_expr 须为字符串")
    if time_expr and time_expr not in original_input:
        raise DraftError("time_expr 必须是输入原文的子串，禁止编造日期")

    return {
        "title": title.strip(),
        "priority": priority,
        "tags": [t.strip() for t in tags],
        "time_expr": time_expr.strip(),
    }
