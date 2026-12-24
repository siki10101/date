"""F2~F6 验收标准与边界用例（标准库 unittest，零第三方依赖）。"""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import main
from src.ics import build_ics, fold_line
from src.storage import Task, load_tasks


class CliCase(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(prefix="todo-test-", suffix=".json")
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
            except SystemExit as exc:  # argparse 参数错误会直接退出
                code = exc.code if isinstance(exc.code, int) else 1
        return code, out.getvalue(), err.getvalue()

    # --- F7 编辑已写入的待办 ---
    def test_f7_edit_partial_fields(self):
        self.run_cli("add", "--title", "交实验报告", "--due", "2026-12-30",
                     "--time", "19:00", "--priority", "high", "--tags", "课程")
        code, out, _ = self.run_cli("edit", "1", "--title", "交实验报告终版", "--due", "2027-01-08")
        self.assertEqual(code, 0)
        t = load_tasks(self.db)[0]
        self.assertEqual(t.title, "交实验报告终版")
        self.assertEqual(t.due_date, "2027-01-08")
        self.assertEqual(t.due_time, "19:00")       # 未传则保持
        self.assertEqual(t.priority, "high")        # 未传则保持
        self.assertEqual(t.tags, ["课程"])           # 未传则保持

    def test_f7_edit_invalid_and_missing(self):
        self.run_cli("add", "--title", "买洗衣液")
        code, _, err = self.run_cli("edit", "1", "--title", "")
        self.assertEqual(code, 1)
        self.assertTrue(err.strip())
        self.assertEqual(load_tasks(self.db)[0].title, "买洗衣液")  # 非法修改不污染数据
        code, _, err = self.run_cli("edit", "99", "--title", "不存在")
        self.assertEqual(code, 1)
        self.assertIn("不存在", err)

    # --- F2 固定格式录入 ---
    def test_f2_add_and_fields(self):
        code, out, _ = self.run_cli("add", "--title", "交实验报告", "--due", "2026-12-30",
                                    "--time", "19:00", "--priority", "high", "--tags", "课程,紧急")
        self.assertEqual(code, 0)
        tasks = load_tasks(self.db)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].title, "交实验报告")
        self.assertEqual(tasks[0].due_date, "2026-12-30")
        self.assertEqual(tasks[0].priority, "high")
        self.assertEqual(tasks[0].tags, ["课程", "紧急"])

    # --- F3 列表排序与筛选 ---
    def test_f3_sort_null_last_and_labels(self):
        self.run_cli("add", "--title", "无日期", "--due", "")
        self.run_cli("add", "--title", "已逾期", "--due", "2026-12-20")
        self.run_cli("add", "--title", "今天", "--due", "2026-12-24")
        self.run_cli("add", "--title", "即将", "--due", "2026-12-28")
        code, out, _ = self.run_cli("list", "--base-date", "2026-12-24")
        self.assertEqual(code, 0)
        lines = [l for l in out.splitlines() if l.startswith("#")]
        self.assertIn("已逾期", lines[0])
        self.assertIn("[今天]", lines[1])
        self.assertIn("[即将]", lines[2])
        self.assertIn("[未设截止]", lines[3])

    def test_f3_filters(self):
        self.run_cli("add", "--title", "A", "--due", "2026-12-25", "--priority", "high", "--tags", "课程")
        self.run_cli("add", "--title", "B", "--due", "2027-01-10", "--priority", "low", "--tags", "生活")
        _, out, _ = self.run_cli("list", "--scope", "week", "--base-date", "2026-12-24")
        self.assertIn("A", out)
        self.assertNotIn("B", out)
        _, out, _ = self.run_cli("list", "--tag", "生活", "--base-date", "2026-12-24")
        self.assertIn("B", out)
        self.assertNotIn("A", out)

    # --- F4 完成与删除 ---
    def test_f4_done_and_rm(self):
        self.run_cli("add", "--title", "写作业")
        self.assertEqual(self.run_cli("done", "1")[0], 0)
        _, out, _ = self.run_cli("list")
        self.assertEqual(out.strip(), "暂无待办")
        self.assertTrue(load_tasks(self.db)[0].done)
        code, _, err = self.run_cli("done", "1")
        self.assertEqual(code, 1)
        self.assertIn("已完成", err)
        self.assertEqual(self.run_cli("rm", "1")[0], 0)
        self.assertEqual(load_tasks(self.db), [])
        code, _, err = self.run_cli("rm", "99")
        self.assertEqual(code, 1)
        self.assertIn("不存在", err)

    # --- F5 冲突检测 ---
    def test_f5_conflict_and_no_conflict(self):
        _, out, _ = self.run_cli("conflicts")
        self.assertIn("无时间冲突", out)
        self.run_cli("add", "--title", "甲", "--due", "2026-12-30", "--time", "19:00")
        self.run_cli("add", "--title", "乙", "--due", "2026-12-30", "--time", "19:00")
        self.run_cli("add", "--title", "丙", "--due", "2026-12-31", "--time", "19:00")
        _, out, _ = self.run_cli("conflicts")
        self.assertIn("2026-12-30 有 2 项时间冲突", out)
        self.assertNotIn("丙", out)

    # --- F6 .ics 导出与转义 ---
    def test_f6_ics_escape_and_crlf(self):
        self.run_cli("add", "--title", "交报告,挺急的;别忘了", "--due", "2026-12-30", "--time", "19:00")
        self.run_cli("add", "--title", "买洗衣液", "--due", "2026-12-31")
        out_path = os.path.join(tempfile.gettempdir(), "todo-test-export.ics")
        try:
            code, _, _ = self.run_cli("export-ics", out_path)
            self.assertEqual(code, 0)
            with open(out_path, "rb") as f:
                raw = f.read()
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
            text = raw.decode("utf-8")
            self.assertIn("SUMMARY:交报告\\,挺急的\\;别忘了", text)
            self.assertIn("DTSTART:20261230T190000", text)
            self.assertIn("DTEND:20261230T193000", text)
            self.assertIn("DTSTART;VALUE=DATE:20261231", text)
        finally:
            if os.path.exists(out_path):
                os.remove(out_path)

    def test_f6_fold_line(self):
        line = "SUMMARY:" + "中文" * 50
        folded = fold_line(line)
        for part in folded.split("\r\n"):
            self.assertLessEqual(len(part.encode("utf-8")), 75)
            self.assertTrue(part.startswith(" ") or part.startswith("SUMMARY"))

    # --- 边界用例 ---
    def test_boundary_invalid_inputs(self):
        cases = [
            ("", None, None, "high", []),          # 空标题
            ("字" * 81, None, None, "medium", []),  # 超长标题
            ("非法日期", "2026-2-30", None, "low", []),
            ("非法时间", "2026-12-30", "25:00", "low", []),
            ("非法优先级", None, None, "urgent", []),
            ("标签过多", None, None, "low", ["1", "2", "3", "4", "5", "6"]),
        ]
        for title, due, clock, priority, tags in cases:
            argv = ["add", "--title", title, "--priority", priority]
            if due:
                argv += ["--due", due]
            if clock:
                argv += ["--time", clock]
            if tags:
                argv += ["--tags", ",".join(tags)]
            code, _, err = self.run_cli(*argv)
            self.assertNotEqual(code, 0, f"应拒绝：{title}")  # 业务校验返回 1，argparse 参数错误返回 2
            self.assertTrue(err.strip())
        self.assertEqual(load_tasks(self.db), [])

    def test_boundary_empty_list(self):
        _, out, _ = self.run_cli("list")
        self.assertEqual(out.strip(), "暂无待办")


if __name__ == "__main__":
    unittest.main()
