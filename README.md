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
python src/cli.py edit 1 --title "新标题" --due 2027-01-08  # 编辑已写入的待办（只改传入字段）
python src/cli.py done 1                 # 标记完成
python src/cli.py rm 1                   # 删除
python src/cli.py conflicts              # 检查同日同时段冲突
python src/cli.py export-ics todo.ics    # 导出日历文件

# 5. 运行全部测试（39 个，全绿）
python -m unittest discover -s tests -v
```

数据保存在当前目录的 `tasks.json`（已被 `.gitignore` 忽略，不进仓库）。

## 网页演示面板（开发者使用）

```bash
python src/web.py
##不需要安装任何东西，一条命令启动，浏览器打开
```

页面把 F1~F7 全部做成可视化操作：口语录入（草稿校验 + 人工确认 + 无模型降级）、固定格式录入、**点清单「编辑」修改已写入的待办**、完成/删除、筛选、冲突检测、一键导出 `.ics`。时间解析支持「今天 / 明天 / 下周三 / 1月8号 / 2027年1月8号 / 2027-01-08 / 19:00」及其组合，全部由本地 `src/timeparse.py` 换算；优先级按本地规则判定（见下文），模型不参与。当 AI 不可用或输出不合法时，**自动跳到固定格式表单并预填能从原文确定的标题、日期时间与优先级**，未确定字段高亮提示补全。**网页只调用 `src/` 里同一套函数，和命令行共用同一个 `tasks.json`，不另写业务逻辑**；只监听 `127.0.0.1`，不对外开放，不引入前端框架。按 `Ctrl+C` 停止。

## 交给别人（助教 / 同学）怎么打开

拿到仓库后，装好 Python 3.9+，执行三步即可：

```bash
git clone https://github.com/siki10101/date.git
cd date
python src/web.py
```

然后用浏览器打开链接 `http://127.0.0.1:8765`，即可操作全部功能（按 `Ctrl+C` 停止服务）。

也可以只用命令行版，无需启动网页：

```bash
python src/cli.py --help
python src/cli.py add --title "周五前交实验报告" --due 2026-12-30
python src/cli.py list
python -m unittest discover -s tests -v    # 39 个测试全部通过
```

说明：`tasks.json` 不进仓库，所以第一次打开是空清单，现场录两条即可演示；`.env` 也不进仓库，想体验「口语录入」的一方按上一节自行配置密钥，不配置时其余功能全部照常可用，并会展示降级提示。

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

**AI 只做抽取，不算日期、不决定排序、不猜优先级、不生成结论**：模型输出 `{title, priority, tags, time_expr}` 四字段 JSON（其中 `priority` 固定占位填 `medium`，落盘前由本地规则覆盖），`time_expr` 必须是输入原文的子串；日期由本地 `src/timeparse.py` 按注入的 `today` 换算。

**优先级本地规则（`src/priority.py`，冲突时 high > low > medium）**：

| 档位 | 判定条件 | 例子 |
|---|---|---|
| `high` | 含紧急/硬截止关键词（急、必须、截止、重要、别忘了…），或截止日期是今天/明天且带钟点 | 「周五前交实验报告，挺急的」「明天 9:30 交作业」 |
| `low` | 含不急/无约束关键词（不急、有空、随便、改天、顺手…），或没有截止日期 | 「顺手买洗衣液」「改天再约小李吃饭」 |
| `medium` | 其余情况：有明确截止日期、但不临近也不紧急的普通安排 | 「下周三 19:00 和小李吃饭」「1月8号交材料」 |

无密钥、断网、超时或输出非法时自动提示改用固定格式并预填确定字段，核心功能不受影响。

## 结构

| 文件 | 作用 |
|---|---|
| `docs/spec.md` | 一页规格：问题、F1~F7 功能表与验收标准、约束、不做什么 |
| `docs/ai-log.md` | AI 协作日志与反思 |
| `AGENTS.md` | 给 AI 的项目规则 |
| `src/cli.py` | 命令行入口，解析参数并调用各模块 |
| `src/storage.py` | Task 数据模型、字段校验、JSON 原子读写 |
| `src/validator.py` | AI 草稿校验闸门 |
| `src/ai_client.py` | 唯一调用大模型的地方，密钥只从环境变量读 |
| `src/timeparse.py` | 本地相对/绝对时间解析 |
| `src/partial.py` | 降级时从原文预填固定格式表单的确定字段 |
| `src/priority.py` | 本地优先级判定规则（不让模型猜） |
| `src/ics.py` | 标准 `.ics` 导出与转义、折行 |
| `src/web.py` | 本地演示面板后端（标准库 HTTP 服务，复用上述模块） |
| `web/index.html` | 演示面板单页（无外部 CDN，离线可用） |
| `tests/` | 验收测试 + 边界用例 + 假模型测试 + 网页 API 测试 |

## 安全自查（8 问）

1. **密钥存在哪？** 只在 `.env` 或环境变量中，由 `src/ai_client.py` 读取，代码里没有硬编码。
2. **密钥会进仓库吗？** `.gitignore` 排除 `.env` 和 `tasks.json`，仓库只留 `.env.example`；`git log` 中从未出现密钥。
3. **输入有上限吗？** 口语输入 ≤200 字、标题 1~80 字、标签 ≤5 项每项 ≤20 字，非法即拒收。
4. **模型输出怎么校验？** `parse_draft` 强制 JSON、字段白名单、枚举值、类型与 `time_expr` 必须为输入原文子串，任一不符抛 `DraftError`，不写文件。
5. **能让模型算日期或决定排序吗？** 不能。提示词禁止，校验层禁止额外 `due_date` 字段，日期由本地 `timeparse.py` 算，排序由本地 `sort_key` 决定，优先级由本地 `priority.py` 算。
6. **无模型时还能用吗？** 能。F2~F7 全本地运行，39 个测试中包含无密钥降级与自动预填用例。
7. **依赖真实可控吗？** 仅 Python 标准库，无第三方依赖，无隐藏网络请求（只有用户主动配置密钥后才会调用模型接口）。
8. **导出文件安全吗？** `.ics` 按 RFC 5545 转义 `, ; \` 与换行，按 UTF-8 字节折行、CRLF 结尾；标题只作纯文本写入，不执行任何代码。
