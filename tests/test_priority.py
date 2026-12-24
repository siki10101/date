"""本地优先级判定规则测试（不依赖大模型）。"""

import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.priority import infer_priority, priority_reason

TODAY = date(2026, 12, 24)  # 周四


class TestPriority(unittest.TestCase):
    def test_high_cases(self):
        cases = [
            ("周五前交实验报告，挺急的", "2026-12-25", None),
            ("明天 9:30 交分组作业", "2026-12-25", "09:30"),
            ("今天 19:00 开会", "2026-12-24", "19:00"),
            ("1月8号截止交材料", "2027-01-08", None),
            ("不急，但今天必须交", "2026-12-24", None),
        ]
        for text, due_date, due_time in cases:
            with self.subTest(text=text):
                self.assertEqual(infer_priority(text, due_date, due_time, TODAY), "high")

    def test_low_cases(self):
        cases = [
            ("顺手买洗衣液", None, None),
            ("改天再约小李吃饭", None, None),
            ("不急，周五前交报告", "2026-12-25", None),
            ("有空整理书架", "2027-01-08", None),
        ]
        for text, due_date, due_time in cases:
            with self.subTest(text=text):
                self.assertEqual(infer_priority(text, due_date, due_time, TODAY), "low")

    def test_medium_cases(self):
        cases = [
            ("下周三 19:00 和小李吃饭", "2026-12-30", "19:00"),
            ("1月8号交材料", "2027-01-08", None),
            ("周五前整理笔记", "2026-12-25", None),
        ]
        for text, due_date, due_time in cases:
            with self.subTest(text=text):
                self.assertEqual(infer_priority(text, due_date, due_time, TODAY), "medium")

    def test_reason_text(self):
        self.assertIn("紧急", priority_reason("high"))
        self.assertIn("不急", priority_reason("low"))
        self.assertIn("明确日期", priority_reason("medium"))


if __name__ == "__main__":
    unittest.main()
