"""绝对日期解析与降级预填测试（纯本地，不依赖大模型）。"""

import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.partial import format_suggestion_command, suggest_manual
from src.timeparse import parse_time_expr

TODAY = date(2026, 12, 24)  # 周四


class TestAbsoluteDate(unittest.TestCase):
    def test_absolute_dates(self):
        cases = [
            ("1月8号", ("2027-01-08", None)),
            ("1月8日", ("2027-01-08", None)),
            ("2027年1月8号", ("2027-01-08", None)),
            ("2027-01-08", ("2027-01-08", None)),
            ("1月8号 19:00", ("2027-01-08", "19:00")),
            ("2027年1月8号 9:30", ("2027-01-08", "09:30")),
            ("12月30号", ("2026-12-30", None)),
            ("2月30日", (None, None)),
            ("2025年1月8号", (None, None)),
            ("周五前", ("2026-12-25", None)),
            ("下周三 9:30", ("2026-12-30", "09:30")),
        ]
        for expr, expected in cases:
            with self.subTest(expr=expr):
                self.assertEqual(parse_time_expr(expr, TODAY), expected)


class TestSuggestManual(unittest.TestCase):
    def test_prefill_absolute_date(self):
        p = suggest_manual("1月8号交实验报告", TODAY)
        self.assertEqual(p["title"], "交实验报告")
        self.assertEqual(p["due_date"], "2027-01-08")
        self.assertIsNone(p["due_time"])
        self.assertEqual(p["uncertain"], ["截止时间"])

    def test_prefill_vague_input(self):
        p = suggest_manual("改天再约小李吃饭", TODAY)
        self.assertEqual(p["title"], "改天再约小李吃饭")
        self.assertIsNone(p["due_date"])
        self.assertIn("截止日期", p["uncertain"])

    def test_prefill_complete_input(self):
        p = suggest_manual("明天 19:00 和小李吃饭", TODAY)
        self.assertEqual(p["title"], "和小李吃饭")
        self.assertEqual(p["due_date"], "2026-12-25")
        self.assertEqual(p["due_time"], "19:00")
        self.assertEqual(p["uncertain"], [])

    def test_suggestion_command(self):
        p = suggest_manual("1月8号 19:00 交实验报告", TODAY)
        cmd = format_suggestion_command(p)
        self.assertIn('--title "交实验报告"', cmd)
        self.assertIn("--due 2027-01-08", cmd)
        self.assertIn("--time 19:00", cmd)


if __name__ == "__main__":
    unittest.main()
