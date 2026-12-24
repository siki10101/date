"""网页演示面板的 API 测试：起真实本地服务，复用同一套业务逻辑。"""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.ai_client import AIUnavailable
from src.web import TodoHandler


class TestWebDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fd, cls.db = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        os.remove(cls.db)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), TodoHandler)
        cls.server.db_path = cls.db
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        if os.path.exists(cls.db):
            os.remove(cls.db)

    def setUp(self):
        if os.path.exists(self.db):
            os.remove(self.db)

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as r:
            return r.status, r.read(), r.headers

    def post(self, path, payload):
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_index_page(self):
        code, body, headers = self.get("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("一句话记待办", body.decode("utf-8"))

    def test_manual_add_list_done_rm(self):
        code, res = self.post("/api/add", {
            "mode": "manual", "title": "交实验报告", "due_date": "2026-12-30",
            "due_time": "19:00", "priority": "high", "tags": "课程,紧急"
        })
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(res["task"]["id"], 1)

        _, body, _ = self.get("/api/state?today=2026-12-24")
        state = json.loads(body.decode("utf-8"))
        self.assertEqual(len(state["tasks"]), 1)
        self.assertEqual(state["tasks"][0]["label"], "即将")
        self.assertIsInstance(state["ai_available"], bool)

        code, res = self.post("/api/done", {"id": 1})
        self.assertEqual(code, 200)
        code, res = self.post("/api/done", {"id": 1})
        self.assertEqual(code, 400)
        code, res = self.post("/api/rm", {"id": 99})
        self.assertEqual(code, 400)

    def test_invalid_manual_input(self):
        code, res = self.post("/api/add", {"mode": "manual", "title": "", "due_date": "2026-02-30"})
        self.assertEqual(code, 400)
        self.assertFalse(res["ok"])
        self.assertFalse(os.path.exists(self.db))

    def test_conflicts_and_export_ics(self):
        self.post("/api/add", {"mode": "manual", "title": "交报告,挺急的;别忘了",
                               "due_date": "2026-12-30", "due_time": "19:00"})
        self.post("/api/add", {"mode": "manual", "title": "和小李吃饭",
                               "due_date": "2026-12-30", "due_time": "19:00"})
        _, body, _ = self.get("/api/conflicts")
        groups = json.loads(body.decode("utf-8"))["groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["items"]), 2)

        code, body, headers = self.get("/api/export-ics")
        self.assertEqual(code, 200)
        self.assertIn("text/calendar", headers["Content-Type"])
        text = body.decode("utf-8")
        self.assertIn("SUMMARY:交报告\\,挺急的\\;别忘了", text)
        self.assertIn("\r\n", text)

    def test_ai_fallback_when_unavailable(self):
        with patch("src.web.extract_draft", side_effect=AIUnavailable("未设置 LLM_API_KEY")):
            code, res = self.post("/api/add", {"mode": "ai", "text": "周五前交实验报告"})
        self.assertEqual(code, 200)
        self.assertTrue(res["fallback"])
        self.assertFalse(res["ok"])
        self.assertFalse(os.path.exists(self.db))

    def test_ai_draft_confirm_and_local_date(self):
        draft = {"title": "交实验报告", "priority": "high", "tags": ["课程"], "time_expr": "周五前"}
        today = date.today()
        # 下一个周五（含今天），与 timeparse 的「周X」规则一致
        expected = today + timedelta(days=(4 - today.weekday()) % 7)
        with patch("src.web.extract_draft", return_value=draft):
            code, res = self.post("/api/add", {"mode": "ai", "text": "周五前交实验报告", "confirmed": False})
            self.assertEqual(code, 200)
            self.assertTrue(res["need_confirm"])
            self.assertEqual(res["draft"]["due_date"], expected.isoformat())
            self.assertFalse(os.path.exists(self.db))

            code, res = self.post("/api/add", {"mode": "ai", "text": "周五前交实验报告", "confirmed": True})
        self.assertTrue(res["ok"])
        self.assertEqual(res["task"]["due_date"], expected.isoformat())
        self.assertEqual(res["task"]["title"], "交实验报告")

    def test_ai_absolute_date_in_draft(self):
        draft = {"title": "交实验报告", "priority": "high", "tags": ["课程"], "time_expr": "1月8号"}
        today = date.today()
        expected = date(today.year if today <= date(today.year, 1, 8) else today.year + 1, 1, 8)
        with patch("src.web.extract_draft", return_value=draft):
            code, res = self.post("/api/add", {"mode": "ai", "text": "1月8号交实验报告", "confirmed": False})
        self.assertEqual(code, 200)
        self.assertEqual(res["draft"]["due_date"], expected.isoformat())

    def test_fallback_returns_prefilled_partial(self):
        with patch("src.web.extract_draft", side_effect=AIUnavailable("未设置 LLM_API_KEY")):
            code, res = self.post("/api/add", {"mode": "ai", "text": "1月8号交实验报告"})
        self.assertEqual(code, 200)
        self.assertTrue(res["fallback"])
        self.assertEqual(res["partial"]["title"], "交实验报告")
        self.assertEqual(res["partial"]["due_date"],
                         date(date.today().year + 1, 1, 8).isoformat())
        self.assertIn("截止时间", res["partial"]["uncertain"])
        self.assertFalse(os.path.exists(self.db))

    def test_edit_api(self):
        self.post("/api/add", {"mode": "manual", "title": "买洗衣液", "due_date": "2026-12-30"})
        code, res = self.post("/api/edit", {"id": 1, "title": "买洗衣液和柔顺剂", "priority": "high"})
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(res["task"]["title"], "买洗衣液和柔顺剂")
        self.assertEqual(res["task"]["due_date"], "2026-12-30")
        self.assertEqual(res["task"]["priority"], "high")

        code, res = self.post("/api/edit", {"id": 1, "title": ""})
        self.assertEqual(code, 400)
        code, res = self.post("/api/edit", {"id": 99, "title": "不存在"})
        self.assertEqual(code, 400)

    def test_ai_priority_computed_locally(self):
        draft = {"title": "吃饭", "priority": "high", "tags": [], "time_expr": "下周三 19:00"}
        with patch("src.web.extract_draft", return_value=draft):
            code, res = self.post("/api/add", {"mode": "ai", "text": "下周三 19:00 和小李吃饭", "confirmed": True})
        self.assertEqual(code, 200)
        self.assertEqual(res["task"]["priority"], "medium")  # 忽略模型给的 high，本地规则判定
        self.assertIn("本地规则", res["draft"]["priority_reason"])


if __name__ == "__main__":
    unittest.main()
