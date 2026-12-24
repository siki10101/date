"""任务数据模型与本地 JSON 存储（不依赖大模型）。"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import List, Optional

PRIORITIES = ("low", "medium", "high")
MAX_TITLE_LEN = 80
MAX_TAGS = 5


@dataclass
class Task:
    id: int
    title: str
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    priority: str = "medium"
    tags: List[str] = field(default_factory=list)
    done: bool = False
    created_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Task":
        return cls(
            id=int(data["id"]),
            title=str(data["title"]),
            due_date=data.get("due_date"),
            due_time=data.get("due_time"),
            priority=data.get("priority", "medium"),
            tags=list(data.get("tags", [])),
            done=bool(data.get("done", False)),
            created_at=data.get("created_at", ""),
        )


def validate_fields(title, due_date, due_time, priority, tags) -> None:
    """F2 录入与 F1 草稿共用的字段校验；不合格抛 ValueError。"""
    if not isinstance(title, str) or not (1 <= len(title.strip()) <= MAX_TITLE_LEN):
        raise ValueError("标题长度须为 1~80 字")
    if priority not in PRIORITIES:
        raise ValueError("优先级只能是 low / medium / high")
    if due_date is not None:
        if not isinstance(due_date, str):
            raise ValueError("due_date 须为 YYYY-MM-DD 字符串")
        date.fromisoformat(due_date)  # 非法日期会抛 ValueError
    if due_time is not None:
        if not isinstance(due_time, str):
            raise ValueError("due_time 须为 HH:MM 字符串")
        datetime.strptime(due_time, "%H:%M")
    if not isinstance(tags, list) or len(tags) > MAX_TAGS:
        raise ValueError("tags 须为数组且不超过 5 项")
    if not all(isinstance(t, str) and 1 <= len(t.strip()) <= 20 for t in tags):
        raise ValueError("每个标签须为 1~20 字的字符串")


def load_tasks(path: str) -> List[Task]:
    """读取任务列表；文件不存在时返回空列表。"""
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, list):
        raise ValueError("任务文件顶层须为数组")
    return [Task.from_dict(item) for item in raw]


def save_tasks(path: str, tasks: List[Task]) -> None:
    """原子写入，避免中途失败破坏原数据。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".tasks-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump([t.to_dict() for t in tasks], f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def next_id(tasks: List[Task]) -> int:
    return max((t.id for t in tasks), default=0) + 1


def add_task(path: str, title: str, due_date=None, due_time=None,
             priority: str = "medium", tags=None, *, now=None) -> Task:
    """校验后追加一条任务并持久化；返回新任务。"""
    tags = tags or []
    validate_fields(title, due_date, due_time, priority, tags)
    tasks = load_tasks(path)
    task = Task(
        id=next_id(tasks),
        title=title.strip(),
        due_date=due_date,
        due_time=due_time,
        priority=priority,
        tags=[t.strip() for t in tags],
        created_at=(now or datetime.now()).isoformat(timespec="seconds"),
    )
    tasks.append(task)
    save_tasks(path, tasks)
    return task


def find_task(tasks: List[Task], task_id: int) -> Optional[Task]:
    return next((t for t in tasks if t.id == task_id), None)


def mark_done(path: str, task_id: int) -> bool:
    tasks = load_tasks(path)
    task = find_task(tasks, task_id)
    if task is None or task.done:
        return False
    task.done = True
    save_tasks(path, tasks)
    return True


def remove_task(path: str, task_id: int) -> bool:
    tasks = load_tasks(path)
    task = find_task(tasks, task_id)
    if task is None:
        return False
    tasks.remove(task)
    save_tasks(path, tasks)
    return True


def update_task(path: str, task_id: int, **changes) -> Optional[Task]:
    """只更新传入的字段，校验后原子保存；任务不存在返回 None。"""
    allowed = {"title", "due_date", "due_time", "priority", "tags"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValueError("不支持修改字段：" + ", ".join(sorted(unknown)))
    tasks = load_tasks(path)
    task = find_task(tasks, task_id)
    if task is None:
        return None
    merged = task.to_dict()
    for key, value in changes.items():
        merged[key] = value
    validate_fields(merged["title"], merged["due_date"], merged["due_time"],
                    merged["priority"], merged["tags"])
    task.title = str(merged["title"]).strip()
    task.due_date = merged["due_date"] or None
    task.due_time = merged["due_time"] or None
    task.priority = merged["priority"]
    task.tags = [str(t).strip() for t in (merged["tags"] or [])]
    save_tasks(path, tasks)
    return task
