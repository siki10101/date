"""F1 完整链路测试：口语 → 假模型 → 校验 → 时间解析 → 落盘 / 降级。"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import main
from src.storage import load_tasks


class F1ChainCase(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(prefix="todo-f1-", suffix=".json")
        os.close(fd)
        os.remove(self.db)

    def tearDown(self):
        if os.path.exists(self.db):
            os.remove(self.db)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = main(["--db", self.db, *argv])
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, out.getvalue(), err.getvalue()

    def test_f1_valid_draft_writes_task(self):
        raw = json.dumps({
            "title": "交实验报告", "priority": "high", "tags": ["课程"], "time_expr": "周五前"
        }, ensure_ascii=False)
        with patch("src.ai_client.call_model", return_value=raw):
            code, out, _ = self.run_cli("add", "周五前交实验报告，挺急的", "--yes", "--base-date", "2026-12-24")
        self.assertEqual(code, 0)
        self.assertIn("草稿：", out)
        tasks = load_tasks(self.db)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].title, "交实验报告")
        self.assertEqual(tasks[0].due_date, "2026-12-25")  # 本地解析周五，不靠模型

    def test_f1_bad_draft_or_no_key_falls_back(self):
        for side_effect in ["坏 JSON", None]:
            with self.subTest(side_effect=side_effect):
                with patch("src.ai_client.call_model", side_effect=side_effect):
                    if side_effect is None:
                        with patch.dict(os.environ, {}, clear=True):
                            code, _, err = self.run_cli("add", "随便一句话", "--yes")
                    else:
                        code, _, err = self.run_cli("add", "随便一句话", "--yes")
                self.assertEqual(code, 1)
                self.assertIn("固定格式", err)
                self.assertEqual(load_tasks(self.db), [])

    def test_f1_unparsable_time_leaves_due_null(self):
        raw = json.dumps({
            "title": "买东西", "priority": "low", "tags": [], "time_expr": "改天"
        }, ensure_ascii=False)
        with patch("src.ai_client.call_model", return_value=raw):
            code, out, _ = self.run_cli("add", "改天买东西", "--yes", "--base-date", "2026-12-24")
        self.assertEqual(code, 0)
        self.assertIn("无法解析", out)
        self.assertIsNone(load_tasks(self.db)[0].due_date)


if __name__ == "__main__":
    unittest.main()
