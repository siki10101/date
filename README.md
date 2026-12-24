# 一句话记待办（my-assistant）

把随口说的中文待办变成结构化清单：说一句话记下，本地完成排序、逾期标记、冲突检测与日历导出；没有大模型时核心功能照常可用。

## 5 分钟跑起来

环境：Python 3.9+，仅用标准库，无需 `pip install`。

```bash
# 1. 进入项目目录
cd D:\date

# 2. 固定格式录入（不需要任何模型配置）
python src/cli.py add --title "周五前交实验报告" --due 2026-12-30 --time 19:00 --priority high --tags "课程,紧急"

# 3. 查看清单（按截止时间升序，标出已逾期/今天/即将）
python src/cli.py list

# 4. 其他功能
python src/cli.py done 1                 # 标记完成
python src/cli.py rm 1                   # 删除
python src/cli.py conflicts              # 检查同日同时段冲突
python src/cli.py export-ics todo.ics    # 导出日历文件

# 5. 运行全部测试（24 个，全绿）
python -m unittest discover -s tests -v
```

数据保存在当前目录的 `tasks.json`（已被 `.gitignore` 忽略，不进仓库）。

## 网页演示面板（答辩推荐）

不需要安装任何东西，一条命令启动，浏览器打开 `http://127.0.0.1:8765`：

```bash
python src/web.py
```

页面把 F1~F6 全部做成可视化操作：口语录入（草稿校验 + 人工确认 + 无密钥降级）、固定格式录入、清单筛选、完成/删除、冲突检测、一键导出 `.ics`。**网页只调用 `src/` 里同一套函数，和命令行共用同一个 `tasks.json`，不另写业务逻辑**；只监听 `127.0.0.1`，不对外开放，不引入前端框架。按 `Ctrl+C` 停止。

## 配置模型（可选，用于口语录入）

```bash
copy .env.example .env
```

用 UTF-8 编辑器打开 `.env`，填入真实密钥：

```
LLM_API_KEY=你的密钥
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
```

然后即可用口语录入，草稿经校验、你确认后才写入：

```bash
python src/cli.py add "周五前交实验报告，挺急的"
python src/cli.py add "下周三 19:00 和小李吃饭" --yes   # 跳过确认
```

**AI 只做抽取，不算日期、不决定排序、不生成结论**：模型输出 `{title, priority, tags, time_expr}` 四字段 JSON，`time_expr` 必须是输入原文的子串；相对日期由本地 `src/timeparse.py` 按注入的 `today` 换算。无密钥、断网、超时或输出非法时自动提示改用固定格式，核心功能不受影响。

## 结构

| 文件 | 作用 |
|---|---|
| `docs/spec.md` | 一页规格：问题、F1~F6 功能表与验收标准、约束、不做什么 |
| `docs/ai-log.md` | AI 协作日志与反思 |
| `AGENTS.md` | 给 AI 的项目规则 |
| `src/cli.py` | 命令行入口，解析参数并调用各模块 |
| `src/storage.py` | Task 数据模型、字段校验、JSON 原子读写 |
| `src/validator.py` | AI 草稿校验闸门 |
| `src/ai_client.py` | 唯一调用大模型的地方，密钥只从环境变量读 |
| `src/timeparse.py` | 本地相对时间解析 |
| `src/ics.py` | 标准 `.ics` 导出与转义、折行 |
| `src/web.py` | 本地演示面板后端（标准库 HTTP 服务，复用上述模块） |
| `web/index.html` | 演示面板单页（无外部 CDN，离线可用） |
| `tests/` | 验收测试 + 边界用例 + 假模型测试 + 网页 API 测试 |

## 安全自查（8 问）

1. **密钥存在哪？** 只在 `.env` 或环境变量中，由 `src/ai_client.py` 读取，代码里没有硬编码。
2. **密钥会进仓库吗？** `.gitignore` 排除 `.env` 和 `tasks.json`，仓库只留 `.env.example`；`git log` 中从未出现密钥。
3. **输入有上限吗？** 口语输入 ≤200 字、标题 1~80 字、标签 ≤5 项每项 ≤20 字，非法即拒收。
4. **模型输出怎么校验？** `parse_draft` 强制 JSON、字段白名单、枚举值、类型与 `time_expr` 必须为输入原文子串，任一不符抛 `DraftError`，不写文件。
5. **能让模型算日期或决定排序吗？** 不能。提示词禁止，校验层禁止额外 `due_date` 字段，日期由本地 `timeparse.py` 算，排序由本地 `sort_key` 决定。
6. **无模型时还能用吗？** 能。F2~F6 全本地运行，18 个测试中包含无密钥降级用例。
7. **依赖真实可控吗？** 仅 Python 标准库，无第三方依赖，无隐藏网络请求（只有用户主动配置密钥后才会调用模型接口）。
8. **导出文件安全吗？** `.ics` 按 RFC 5545 转义 `, ; \` 与换行，按 UTF-8 字节折行、CRLF 结尾；标题只作纯文本写入，不执行任何代码。
