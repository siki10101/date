"""导出标准 .ics 日历文件（F6），纯本地实现，不依赖第三方库。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List

try:
    from src.storage import Task
except ImportError:  # 直接运行 python src/cli.py 时
    from storage import Task

DEFAULT_DURATION_MIN = 30


def escape_text(value: str) -> str:
    """RFC 5545 文本转义：反斜杠、分号、逗号、换行。"""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def fold_line(line: str, limit: int = 75) -> str:
    """按 UTF-8 字节数折行，续行以单个空格开头，避免截断中文字符。"""
    chunks, current, size = [], [], 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > limit and current:
            chunks.append("".join(current))
            current, size = [" "], 1
        current.append(ch)
        size += n
    chunks.append("".join(current))
    return "\r\n".join(chunks)


def event_lines(task: Task, uid_domain: str = "todo.local") -> List[str]:
    """把单条任务转成 VEVENT 的行列表。"""
    uid = f"todo-{task.id}@{uid_domain}"
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{stamp}",
    ]
    if task.due_date:
        d = date.fromisoformat(task.due_date)
        if task.due_time:
            start = datetime.combine(d, datetime.strptime(task.due_time, "%H:%M").time())
            end = start + timedelta(minutes=DEFAULT_DURATION_MIN)
            lines.append(f"DTSTART:{start.strftime('%Y%m%dT%H%M%S')}")
            lines.append(f"DTEND:{end.strftime('%Y%m%dT%H%M%S')}")
        else:
            lines.append(f"DTSTART;VALUE=DATE:{d.strftime('%Y%m%d')}")
    lines.append(f"SUMMARY:{escape_text(task.title)}")
    lines.append(f"DESCRIPTION:{escape_text(','.join(task.tags))}")
    lines.append("END:VEVENT")
    return lines


def build_ics(tasks: List[Task]) -> str:
    """生成完整 .ics 文本，行尾用 CRLF。"""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//my-assistant//todo//ZH",
        "CALSCALE:GREGORIAN",
    ]
    for task in tasks:
        lines.extend(event_lines(task))
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold_line(line) for line in lines) + "\r\n"
