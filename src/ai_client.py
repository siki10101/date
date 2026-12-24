"""F1 大模型调用与草稿抽取：密钥只从环境变量读取，输出必须过校验层。"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

try:
    from src.validator import DraftError, parse_draft
except ImportError:  # 直接运行 python src/cli.py 时
    from validator import DraftError, parse_draft

SYSTEM_PROMPT = (
    "你是待办事项抽取助手。只输出一个 JSON 对象，不要任何解释或代码块，字段恰好为："
    "title（待办标题，1~80字）、priority（固定填 medium，实际优先级由本地规则判定，不要自行推断）、"
    "tags（不超过5个短标签的字符串数组）、time_expr（原句中表示时间的原文片段，"
    "必须逐字取自用户输入；若没有时间表达则填空字符串）。"
    "严禁计算日期，严禁把相对时间换算成具体日期，严禁添加额外字段。"
)
DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
TIMEOUT_SEC = 15


class AIUnavailable(Exception):
    """无密钥、网络失败或超时：调用方应降级到固定格式录入。"""


def load_dotenv(path: str = ".env") -> None:
    """极简 .env 加载器：只填尚未设置的环境变量，不覆盖已有值。"""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def call_model(text: str) -> str:
    """调用 OpenAI 兼容的 chat/completions 接口，返回模型输出的文本。"""
    load_dotenv()
    api_key = os.environ.get("LLM_API_KEY")
    if not api_key:
        raise AIUnavailable("未设置 LLM_API_KEY")
    base_url = os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    model = os.environ.get("LLM_MODEL", DEFAULT_MODEL)
    payload = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
    }
    req = urllib.request.Request(
        base_url + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, ValueError) as exc:
        raise AIUnavailable(f"模型请求失败：{exc}") from exc


def extract_draft(text: str, model_fn=None) -> dict:
    """抽取并校验草稿；model_fn 可注入假模型用于测试。"""
    if not isinstance(text, str) or not text.strip():
        raise DraftError("输入不能为空")
    fn = model_fn or call_model
    try:
        raw = fn(text)
    except AIUnavailable:
        raise
    except Exception as exc:  # 假模型抛出的其他异常同样视为不可用
        raise AIUnavailable(f"模型调用失败：{exc}") from exc
    return parse_draft(raw, text)
