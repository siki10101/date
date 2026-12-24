"""假模型测试：不联网、不调用真实大模型，验证校验层能挡住各种坏输出。"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.validator import DraftError, parse_draft

SAMPLE_INPUT = "周五前交实验报告，挺急的"


class FakeModel:
    """按预设脚本返回文本的假模型，用来复现大模型的各类输出与故障。"""

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = 0

    def generate(self, prompt):  # 与真实 AI 客户端保持同一接口
        self.calls += 1
        if self.error:
            raise self.error
        return self.response


class FakeModelCase(unittest.TestCase):
    def test_valid_draft_passes(self):
        model = FakeModel(json.dumps({
            "title": "交实验报告", "priority": "high", "tags": ["课程"], "time_expr": "周五前"
        }, ensure_ascii=False))
        draft = parse_draft(model.generate(SAMPLE_INPUT), SAMPLE_INPUT)
        self.assertEqual(draft["title"], "交实验报告")
        self.assertEqual(draft["priority"], "high")
        self.assertEqual(draft["time_expr"], "周五前")

    def test_bad_json_rejected(self):
        for bad in ["不是 JSON", "```json\n{}\n```", "", "[]", "null"]:
            with self.subTest(bad=bad):
                model = FakeModel(bad)
                with self.assertRaises(DraftError):
                    parse_draft(model.generate(SAMPLE_INPUT), SAMPLE_INPUT)

    def test_unknown_priority_rejected(self):
        model = FakeModel(json.dumps({
            "title": "交实验报告", "priority": "urgent", "tags": [], "time_expr": "周五前"
        }, ensure_ascii=False))
        with self.assertRaises(DraftError):
            parse_draft(model.generate(SAMPLE_INPUT), SAMPLE_INPUT)

    def test_extra_field_rejected(self):
        model = FakeModel(json.dumps({
            "title": "交实验报告", "priority": "high", "tags": [], "time_expr": "周五前",
            "due_date": "2026-12-25"  # 模型擅自算日期，禁止
        }, ensure_ascii=False))
        with self.assertRaises(DraftError):
            parse_draft(model.generate(SAMPLE_INPUT), SAMPLE_INPUT)

    def test_fabricated_time_expr_rejected(self):
        model = FakeModel(json.dumps({
            "title": "交实验报告", "priority": "high", "tags": [], "time_expr": "下周三"
        }, ensure_ascii=False))
        with self.assertRaises(DraftError):
            parse_draft(model.generate(SAMPLE_INPUT), SAMPLE_INPUT)

    def test_model_exception_or_timeout_rejected(self):
        for err in [RuntimeError("网络断开"), TimeoutError("请求超时")]:
            with self.subTest(err=err):
                model = FakeModel(error=err)
                with self.assertRaises(type(err)):
                    model.generate(SAMPLE_INPUT)
        # 校验层同时拒绝超长输入
        with self.assertRaises(DraftError):
            parse_draft("{}", "字" * 201)


if __name__ == "__main__":
    unittest.main()
