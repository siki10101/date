"""本地浏览器演示面板：复用 src/ 现有业务逻辑，零第三方依赖。

启动：python src/web.py  →  浏览器打开 http://127.0.0.1:8765
只监听 127.0.0.1，不对外开放；所有功能调用的都是 cli/storage 等同一套函数。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

try:
    from src.ai_client import AIUnavailable, extract_draft, load_dotenv
    from src.cli import classify, filter_and_sort, find_conflicts
    from src.ics import build_ics
    from src.partial import suggest_manual
    from src.priority import infer_priority, priority_reason
    from src.storage import add_task, load_tasks, mark_done, remove_task, update_task
    from src.timeparse import parse_time_expr
    from src.validator import DraftError
except ImportError:  # 直接运行 python src/web.py 时
    from ai_client import AIUnavailable, extract_draft, load_dotenv
    from cli import classify, filter_and_sort, find_conflicts
    from ics import build_ics
    from partial import suggest_manual
    from priority import infer_priority, priority_reason
    from storage import add_task, load_tasks, mark_done, remove_task, update_task
    from timeparse import parse_time_expr
    from validator import DraftError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, "tasks.json")
INDEX_HTML = os.path.join(ROOT, "web", "index.html")
MAX_BODY_BYTES = 64 * 1024


def today_from(query: dict) -> date:
    raw = (query.get("today") or [None])[0]
    if raw:
        return date.fromisoformat(raw)
    return date.today()


def ai_available() -> bool:
    """只检查密钥是否存在，绝不把密钥内容返回给前端。"""
    load_dotenv(os.path.join(ROOT, ".env"))
    return bool(os.environ.get("LLM_API_KEY"))


class TodoHandler(BaseHTTPRequestHandler):
    server_version = "TodoDemo/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[web] " + (fmt % args) + "\n")

    def _send(self, code: int, body: bytes, content_type: str, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data: dict):
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY_BYTES:
            raise ValueError("请求体过大（上限 64 KB）")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("请求体须为 JSON 对象")
        return data

    def _tasks_payload(self, today: date, query: dict) -> dict:
        tasks = load_tasks(self.server.db_path)
        rows = filter_and_sort(
            tasks, today,
            scope=(query.get("scope") or [None])[0] or None,
            tag=(query.get("tag") or [None])[0] or None,
            priority=(query.get("priority") or [None])[0] or None,
        )
        return {
            "today": today.isoformat(),
            "ai_available": ai_available(),
            "total": len(tasks),
            "active": len([t for t in tasks if not t.done]),
            "done": len([t for t in tasks if t.done]),
            "tasks": [
                {**t.to_dict(), "label": classify(t, today)} for t in rows
            ],
        }

    def do_GET(self):
        parsed = urlparse(self.path)
        path, query = parsed.path, parse_qs(parsed.query)
        try:
            if path in ("/", "/index.html"):
                if not os.path.exists(INDEX_HTML):
                    self._json(500, {"error": f"缺少页面文件：{INDEX_HTML}"})
                    return
                with open(INDEX_HTML, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
                return
            if path == "/api/state":
                self._json(200, self._tasks_payload(today_from(query), query))
                return
            if path == "/api/conflicts":
                found = find_conflicts(load_tasks(self.server.db_path))
                self._json(200, {
                    "groups": [
                        {"date": day, "items": [
                            {"id": t.id, "time": t.due_time, "title": t.title}
                            for t in items
                        ]}
                        for day, items in found
                    ]
                })
                return
            if path == "/api/export-ics":
                tasks = [t for t in load_tasks(self.server.db_path) if not t.done]
                content = build_ics(tasks).encode("utf-8")
                self._send(200, content, "text/calendar; charset=utf-8",
                           {"Content-Disposition": 'attachment; filename="todo.ics"'})
                return
            self._json(404, {"error": "页面不存在"})
        except (ValueError, KeyError) as exc:
            self._json(400, {"error": str(exc)})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self._body()
            if path == "/api/add":
                self._handle_add(data)
                return
            if path == "/api/done":
                ok = mark_done(self.server.db_path, int(data["id"]))
                self._json(200 if ok else 400, {"ok": ok,
                           "message": "已标记完成" if ok else "该任务不存在或已完成"})
                return
            if path == "/api/rm":
                ok = remove_task(self.server.db_path, int(data["id"]))
                self._json(200 if ok else 400, {"ok": ok,
                           "message": "已删除" if ok else "该任务不存在"})
                return
            if path == "/api/edit":
                self._handle_edit(data)
                return
            self._json(404, {"error": "接口不存在"})
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self._json(400, {"ok": False, "error": str(exc)})

    def _handle_add(self, data: dict):
        """两种录入入口，与 cli.py 的 cmd_add 完全同一套校验与降级逻辑。"""
        mode = data.get("mode", "manual")
        today = date.fromisoformat(data["base_date"]) if data.get("base_date") else date.today()

        if mode == "manual":
            tags = data.get("tags") or []
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",") if t.strip()]
            task = add_task(
                self.server.db_path,
                title=data.get("title", ""),
                due_date=data.get("due_date") or None,
                due_time=data.get("due_time") or None,
                priority=data.get("priority", "medium"),
                tags=tags,
            )
            self._json(200, {"ok": True, "task": task.to_dict(), "message": f"已添加 #{task.id}"})
            return

        if mode != "ai":
            raise ValueError("mode 只能是 ai 或 manual")

        text = data.get("text", "")
        try:
            draft = extract_draft(text)
        except (AIUnavailable, DraftError) as exc:
            self._json(200, {
                "ok": False, "fallback": True,
                "message": f"AI 录入不可用（{exc}）；已自动切换到固定格式并预填可确定字段，数据未改变",
                "partial": suggest_manual(text, today),
            })
            return

        due_date, due_time = parse_time_expr(draft["time_expr"], today)
        priority = infer_priority(text, due_date, due_time, today)
        preview = {
            **draft,
            "priority": priority,
            "priority_reason": priority_reason(priority),
            "due_date": due_date,
            "due_time": due_time,
            "notice": ("时间「%s」无法解析，已置空，可用固定格式补录" % draft["time_expr"]
                       if draft["time_expr"] and not due_date and not due_time else ""),
        }
        if not data.get("confirmed"):
            self._json(200, {"ok": True, "need_confirm": True, "draft": preview})
            return

        task = add_task(
            self.server.db_path,
            title=draft["title"],
            due_date=due_date,
            due_time=due_time,
            priority=priority,
            tags=draft["tags"],
        )
        self._json(200, {"ok": True, "draft": preview, "task": task.to_dict(),
                         "message": f"已添加 #{task.id}"})

    def _handle_edit(self, data: dict):
        """编辑已写入的待办，只更新传入字段。"""
        changes = {}
        for key in ("title", "due_date", "due_time", "priority", "tags"):
            if key not in data:
                continue
            value = data[key]
            if key in ("due_date", "due_time"):
                value = value or None
            elif key == "tags" and isinstance(value, str):
                value = [t.strip() for t in value.split(",") if t.strip()]
            changes[key] = value
        task = update_task(self.server.db_path, int(data["id"]), **changes)
        if task is None:
            self._json(400, {"ok": False, "error": "该任务不存在"})
            return
        self._json(200, {"ok": True, "task": task.to_dict(), "message": f"已更新 #{task.id}"})


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="一句话记待办 — 本地网页演示面板")
    parser.add_argument("--port", type=int, default=8765, help="端口，默认 8765")
    parser.add_argument("--db", default=DEFAULT_DB, help="任务数据文件路径")
    args = parser.parse_args(argv)

    server = ThreadingHTTPServer(("127.0.0.1", args.port), TodoHandler)
    server.db_path = args.db
    print(f"演示面板已启动：http://127.0.0.1:{args.port}")
    print(f"数据文件：{args.db}")
    print("按 Ctrl+C 停止")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
