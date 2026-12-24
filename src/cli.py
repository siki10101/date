"""一句话记待办 — 命令行入口（F2 固定格式录入 / F3 列表）。"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta

try:
    from src.ai_client import AIUnavailable, extract_draft
    from src.ics import build_ics
    from src.partial import format_suggestion_command, suggest_manual
    from src.priority import infer_priority, priority_reason
    from src.storage import Task, add_task, load_tasks, mark_done, remove_task, update_task
    from src.timeparse import parse_time_expr
    from src.validator import DraftError
except ImportError:  # 直接运行 python src/cli.py 时
    from ai_client import AIUnavailable, extract_draft
    from ics import build_ics
    from partial import format_suggestion_command, suggest_manual
    from priority import infer_priority, priority_reason
    from storage import Task, add_task, load_tasks, mark_done, remove_task, update_task
    from timeparse import parse_time_expr
    from validator import DraftError

DEFAULT_DB = "tasks.json"


def db_path(args) -> str:
    return getattr(args, "db", None) or os.environ.get("TASKS_FILE") or DEFAULT_DB


def classify(task: Task, today: date) -> str:
    """返回任务的相对时间标签；纯本地计算，不依赖模型。"""
    if task.due_date is None:
        return "未设截止"
    due = date.fromisoformat(task.due_date)
    if due < today:
        return "已逾期"
    if due == today:
        return "今天"
    if due <= today + timedelta(days=7):
        return "即将"
    return ""


def sort_key(task: Task):
    """按 due_date, due_time 升序，null 排最后。"""
    return (task.due_date is None, task.due_date or "", task.due_time is None, task.due_time or "")


def filter_and_sort(tasks: list[Task], today: date, *, scope=None, tag=None, priority=None) -> list[Task]:
    visible = [t for t in tasks if not t.done]
    if scope == "today":
        visible = [t for t in visible if t.due_date == today.isoformat()]
    elif scope == "week":
        end = (today + timedelta(days=7)).isoformat()
        visible = [t for t in visible if t.due_date is not None and today.isoformat() <= t.due_date <= end]
    if tag:
        visible = [t for t in visible if tag in t.tags]
    if priority:
        visible = [t for t in visible if t.priority == priority]
    return sorted(visible, key=sort_key)


def cmd_add(args) -> int:
    """两种入口：带 --title 走固定格式；带位置参数 text 走 AI 抽取 + 校验。"""
    if args.title:
        tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else []
        try:
            task = add_task(
                db_path(args),
                title=args.title,
                due_date=args.due or None,
                due_time=args.time or None,
                priority=args.priority,
                tags=tags,
            )
        except ValueError as exc:
            print(f"录入失败：{exc}", file=sys.stderr)
            return 1
        print(f"已添加 #{task.id} {task.title}")
        return 0

    today = date.fromisoformat(args.base_date) if args.base_date else date.today()
    try:
        draft = extract_draft(args.text)
    except (AIUnavailable, DraftError) as exc:
        suggestion = suggest_manual(args.text, today)
        print(f"AI 录入不可用（{exc}）；请改用固定格式，已帮你预填可确定字段：", file=sys.stderr)
        print(f"  {format_suggestion_command(suggestion)}", file=sys.stderr)
        if suggestion["uncertain"]:
            print(f"  还需确认：{'、'.join(suggestion['uncertain'])}", file=sys.stderr)
        return 1

    due_date, due_time = parse_time_expr(draft["time_expr"], today)
    priority = infer_priority(args.text, due_date, due_time, today)
    print(f"草稿：{draft['title']} | {due_date or '未设截止'} {due_time or ''} | "
          f"{priority} | 标签:{','.join(draft['tags']) or '-'}")
    print(f"优先级依据：{priority_reason(priority)}")
    if draft["time_expr"] and due_date is None and due_time is None:
        print(f"提示：时间「{draft['time_expr']}」无法解析，已置空，可用 --due 补录")
    if not args.yes:
        try:
            answer = input("确认写入？[y/N] ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            print("已取消")
            return 0

    task = add_task(
        db_path(args),
        title=draft["title"],
        due_date=due_date,
        due_time=due_time,
        priority=priority,
        tags=draft["tags"],
    )
    print(f"已添加 #{task.id} {task.title}")
    return 0


def cmd_list(args) -> int:
    today = date.fromisoformat(args.today) if args.today else date.today()
    tasks = load_tasks(db_path(args))
    rows = filter_and_sort(tasks, today, scope=args.scope, tag=args.tag, priority=args.priority)
    if not rows:
        print("暂无待办")
        return 0
    for t in rows:
        label = classify(t, today)
        due = t.due_date or "----------"
        clock = t.due_time or "--:--"
        tag_str = ",".join(t.tags) if t.tags else "-"
        suffix = f" [{label}]" if label else ""
        print(f"#{t.id:<3} {due} {clock}  [{t.priority:<6}]  {t.title}  (标签:{tag_str}){suffix}")
    return 0


def cmd_done(args) -> int:
    if mark_done(db_path(args), args.id):
        print(f"已完成 #{args.id}")
        return 0
    print(f"操作失败：#{args.id} 不存在或已完成", file=sys.stderr)
    return 1


def cmd_rm(args) -> int:
    if remove_task(db_path(args), args.id):
        print(f"已删除 #{args.id}")
        return 0
    print(f"操作失败：#{args.id} 不存在", file=sys.stderr)
    return 1


def cmd_edit(args) -> int:
    """只更新显式传入的字段；未传的字段保持原值。"""
    changes = {}
    if args.title is not None:
        changes["title"] = args.title
    if args.due is not None:
        changes["due_date"] = args.due or None
    if args.time is not None:
        changes["due_time"] = args.time or None
    if args.priority is not None:
        changes["priority"] = args.priority
    if args.tags is not None:
        changes["tags"] = [t.strip() for t in args.tags.split(",") if t.strip()]
    try:
        task = update_task(db_path(args), args.id, **changes)
    except ValueError as exc:
        print(f"修改失败：{exc}", file=sys.stderr)
        return 1
    if task is None:
        print(f"操作失败：#{args.id} 不存在", file=sys.stderr)
        return 1
    print(f"已更新 #{task.id} {task.title}")
    return 0


def find_conflicts(tasks: list[Task]) -> list[tuple[str, list[Task]]]:
    """找出同一天且都带钟点的未完成待办，按天分组；命令行与网页共用。"""
    active = [t for t in tasks if not t.done and t.due_date and t.due_time]
    groups = {}
    for t in sorted(active, key=sort_key):
        groups.setdefault(t.due_date, []).append(t)
    return [(day, items) for day, items in groups.items() if len(items) > 1]


def cmd_conflicts(args) -> int:
    found = find_conflicts(load_tasks(db_path(args)))
    if not found:
        print("无时间冲突")
        return 0
    for day, items in found:
        print(f"{day} 有 {len(items)} 项时间冲突：")
        for t in items:
            print(f"  #{t.id} {t.due_time} {t.title}")
    return 0


def cmd_export_ics(args) -> int:
    tasks = [t for t in load_tasks(db_path(args)) if not t.done]
    output = args.output or "todo.ics"
    with open(output, "w", encoding="utf-8", newline="") as f:
        f.write(build_ics(tasks))
    print(f"已导出 {len(tasks)} 项到 {output}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="todo", description="一句话记待办")
    parser.add_argument("--db", help="任务数据文件路径，默认 tasks.json")
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="录入待办：口语走 AI，或用 --title 固定格式")
    p_add.add_argument("text", nargs="?", help="口语待办，如「周五前交实验报告」")
    p_add.add_argument("--title", help="固定格式标题，1~80 字（无模型可用）")
    p_add.add_argument("--due", help="截止日期 YYYY-MM-DD")
    p_add.add_argument("--time", help="截止时间 HH:MM")
    p_add.add_argument("--priority", default="medium", choices=("low", "medium", "high"))
    p_add.add_argument("--tags", help="标签，逗号分隔，最多 5 个")
    p_add.add_argument("--yes", action="store_true", help="跳过草稿人工确认")
    p_add.add_argument("--base-date", dest="base_date", help="基准日期 YYYY-MM-DD（测试用）")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", help="按截止时间查看未完成待办")
    p_list.add_argument("--today", "--scope", dest="scope", choices=("today", "week"))
    p_list.add_argument("--tag", help="按标签筛选")
    p_list.add_argument("--priority", choices=("low", "medium", "high"))
    p_list.add_argument("--base-date", dest="today", help="基准日期 YYYY-MM-DD（测试用）")
    p_list.set_defaults(func=cmd_list)

    p_done = sub.add_parser("done", help="标记待办为已完成")
    p_done.add_argument("id", type=int, help="任务编号")
    p_done.set_defaults(func=cmd_done)

    p_rm = sub.add_parser("rm", help="删除待办")
    p_rm.add_argument("id", type=int, help="任务编号")
    p_rm.set_defaults(func=cmd_rm)

    p_edit = sub.add_parser("edit", help="编辑已写入的待办（只改传入的字段）")
    p_edit.add_argument("id", type=int, help="任务编号")
    p_edit.add_argument("--title", help="新标题，1~80 字")
    p_edit.add_argument("--due", help="新截止日期 YYYY-MM-DD（传空串表示清除）")
    p_edit.add_argument("--time", help="新截止时间 HH:MM（传空串表示清除）")
    p_edit.add_argument("--priority", choices=("low", "medium", "high"))
    p_edit.add_argument("--tags", help="新标签，逗号分隔，最多 5 个")
    p_edit.set_defaults(func=cmd_edit)

    p_conf = sub.add_parser("conflicts", help="检查同一天同一时段的待办冲突")
    p_conf.set_defaults(func=cmd_conflicts)

    p_ics = sub.add_parser("export-ics", help="导出未完成待办为 .ics 日历")
    p_ics.add_argument("output", nargs="?", help="输出路径，默认 todo.ics")
    p_ics.set_defaults(func=cmd_export_ics)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
