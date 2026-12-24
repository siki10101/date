# AGENTS.md — 给 AI 协作助手的项目规则

本项目是「一句话记待办」：单人、本地、命令行、几百行 Python、标准库实现。与 AI 协作时遵守以下规则。

## 架构边界

- **AI 只做理解与抽取**：唯一调用大模型的位置是 `src/ai_client.py`，只输出严格 JSON `{title, priority, tags, time_expr}`。
- **严禁模型计算日期、决定排序、生成结论**：`time_expr` 必须是用户输入原文的子串；相对日期由 `src/timeparse.py` 按注入的 `today` 本地换算；排序由 `src/cli.py` 的 `sort_key` 完成。
- **模型输出必须先过 `src/validator.py` 的 `parse_draft`**，不合格抛 `DraftError`，由 CLI 拒收并引导固定格式录入，不写入 `tasks.json`。
- **无模型时核心功能照常工作**：F2~F6 全部纯本地，任何 AI 失败都要能降级。

## 编码与安全

- 所有文件用 **UTF-8 无 BOM** 保存；在 GBK/ANSI 编辑器中打开后不要直接保存，否则会造成双重编码乱码。
- 密钥只从环境变量 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` 读取；`.env` 与 `tasks.json` 必须在 `.gitignore` 中，绝不 `git add .env`。
- 导入采用 `try: from src.xxx ... except ImportError: from xxx ...`，保证 `python src/cli.py` 直接运行和 `unittest` 导入都能工作。
- 文件写入用 `encoding="utf-8"`；`tasks.json` 用临时文件 + `os.replace` 原子写入。

## 开发与测试

- 只用 Python 标准库，不引入第三方依赖、不引入前端框架。
- 每次新增功能要有对应测试：验收标准 + 边界用例 + 假模型（用 `unittest.mock.patch` 替换 `src.ai_client.call_model`，不联网）。
- 测试用 `python -m unittest discover -s tests -v`，必须全绿后才能提交。
- 每次提交信息用 `feat:` / `test:` / `docs:` 前缀，说明这一次的单一改动；避免一次性大提交。
- 回答用户时讲清「改了什么、为什么这么写、验证了哪些、哪些未验证」，不笼统说「没问题」。
