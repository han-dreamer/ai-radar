# AI Radar · AI 技术情报站

[![CI](https://github.com/han-dreamer/ai-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/han-dreamer/ai-radar/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-45bf99)](LICENSE)

把每日论文、近期创建的开源项目、热门模型和官方动态放到同一条时间线上。选一个主题，查看原文和代码，或让研究 Agent 检查本地证据是否足够，再按需补采并生成可追溯的 Markdown 简报。

**Local-first AI trend monitor.** Collect HTML, REST and RSS into SQLite, compare weekly topic shares, and run a bounded research agent. No API key or frontend build is required. Run `uv run --frozen python -m radar --demo` for a synthetic offline demo after installing dependencies. The UI and reports are in Chinese.

![AI Radar 总览，展示趋势、主题排行和情报流](docs/overview.png)

[1.4 使用与对照实验](docs/upgrade.md) · [路线图](docs/roadmap.md) · [更新记录](CHANGELOG.md) · [设计与实验](docs/design.md) · [演示指南](docs/demo.md) · [参与开发](CONTRIBUTING.md)

## 从 v1.0 升级

服务启动时自动为旧库生成独立的 `*.bak` 备份。升级前的记录标为“旧库未知”，可在「综合资料库」中检索。总览默认只看常规采集快照，首次升级后点一次「刷新采集」。超过 11 期的论文任务为历史回溯，按需补采的条目只进入相应研究。研究页面的「检查条件」支持修改识别的时间范围、必选与排除主题、关联仓库和结果上限。详见[迁移与样本说明](docs/upgrade.md)。

## 用一个问题选出三篇论文

> 近 14 天有哪些多模态论文提供了代码？排除机器人方向，给我 3 个值得试跑的项目。

1. 在「Agent 研究」点「检查条件」，确认时间、主题、排除项和证据上限。实际可复现性会列为待核实。
2. 点「应用并开始研究」，展开工具记录查看每一步匹配的数量。勾选候选，点「对比复现条件」。联网核验需单独点击，最多五个仓库，仅读取公开元数据和 README。
3. 导出对比简报，或点「订阅此条件的周报」，在「我的收藏」查看上一个完整 UTC 自然周的新增与变化。演示模式使用虚构项目，全程可断网。

在[自制的 30 道题](benchmark/questions.json)中，v1.0 有 14 题完全命中，结构化检索首次达到 29 题。专名边界修正后，同一题集 30 题都通过回归测试。详见[结果、分母与限制](docs/upgrade.md)。

## 快速启动

需要 Python 3.11 或更高版本。推荐用 [uv](https://docs.astral.sh/uv/) 安装锁定依赖。

```sh
git clone https://github.com/han-dreamer/ai-radar.git
cd ai-radar
uv sync --frozen
uv run --frozen python -m radar
```

打开 [127.0.0.1:8765](http://127.0.0.1:8765)。第一次启动空库会在后台采集。先打开「采集管理」观察进度，再回总览切换日期或点击主题。空库启动时最多回溯 11 期论文，手动刷新默认取 2 期。要扩充近月样本，可点击「回溯论文 30 天」。服务运行期间按 Ctrl+C 退出。

Windows 用户也可以在仓库根目录双击 `start.bat`。脚本首次运行会尝试用 uv 或系统 Python 创建 `.venv`。要用 pip 手动安装，可在激活虚拟环境后执行以下命令。

```sh
python -m pip install -r requirements.txt
python -m radar
```

### 常用命令

下列命令在已激活虚拟环境中执行。使用 uv 时，在命令前加 `uv run --frozen` 即可。

| 目标 | 命令 |
| --- | --- |
| 断网演示，使用独立的虚构数据 | `python -m radar --demo --port 8766` |
| 使用真实库，关闭空库启动时的自动采集 | `python -m radar --no-auto` |
| 运行服务，每 6 小时刷新一次 | `python -m radar --interval 360` |
| 一次性采集四类来源，论文最多取 22 期 | `python -m radar collect --pages 22` |
| 单独采集模型 | `python -m radar collect --source model` |
| 用 30 道合成题离线对照新旧检索 | `python -m radar.evaluate` |
| 按 UTC 截止日检查常规快照 | `python -m radar.audit --scope fixed --as-of 2026-12-23` |
| 检查样本、字段覆盖和主题占比 | `python -m radar.audit` |
| 在临时库中对比本地检索与按需联网 | `python -m radar.audit --probe "RAG 检索有哪些进展？" --online` |

离线模式仍需预先安装依赖。真实数据在 `data/radar.db`，演示数据在 `data/demo.db`，收藏、追踪和报告分别保存在对应数据库。两者均被 Git 忽略。定时任务仅在当前服务进程存活时运行，最小间隔为 30 分钟。默认仅监听本机，不提供公网访问或多用户鉴权。

## 可以用它做什么

- **找内容**。按 7、14、30 天浏览。点总数或来源切换曲线，点日期查看对应条目。在情报流按 `/` 搜索，按热度或时间排序，导出筛选后的 CSV。
- **看趋势**。热门主题按命中数排名。本周升温比较两个完整 7 天窗口中的主题占比变化。选择追踪后，在「我的收藏」查看新收录数。
- **读原文**。打开条目查看摘要、指标观测记录、来源链接。论文详情在有对应信息时提供 arXiv 和 GitHub 入口。
- **做调研**。在 Agent 研究中输入「有哪些值得关注的 AI Agent 开源项目？」或「RAG 检索有哪些进展？」。可查看每个工具的执行结果、打开来源、回看历史报告和导出 Markdown。
- **排查数据质量**。采集日志保留每次读取、新增、丢弃数量与失败原因。某个来源受限时，其他来源和已入库数据仍可用。

## 数据从哪里来

| 来源 | 采集方式 | 图表日期 | 指标 |
| --- | --- | --- | --- |
| [Hugging Face Daily Papers](https://huggingface.co/papers) | HTML 卡片、页面内 JSON、上一期链接 | 上榜日 | 赞同数 |
| [GitHub Search](https://docs.github.com/en/rest/search/search#search-repositories) | REST，近 30 天新建的 llm 和 ai-agent 主题仓库 | 创建日 | Star |
| [Hugging Face Hub](https://huggingface.co/docs/hub/api) | REST，趋势模型样本 | 创建日 | 喜欢数 |
| [OpenAI News](https://openai.com/news/rss.xml) | RSS 解析 | 发布日 | 无统一互动指标 |

每个来源都有抽样范围。图表按 UTC 日历日统计，空点代表当前库内没有记录。来源覆盖、节假日和补采行为都能改变趋势。详情见[统计口径与局限](docs/design.md)。访问前请了解来源的访问规则和使用条款，避免并发启动多个采集实例。遇到限流请等待恢复。

## Agent 选项与隐私

默认使用本地规则规划、检索、覆盖检查、去重排序和统计文本生成。中文主题和英文专有名词效果最好。复杂自然语言约束可能无法完整识别，识别到问题中的天数后优先采用，可在条件编辑器中修改。

「按需联网」与「模型增强」是两个独立开关，默认均关闭。前者在证据不足时将检索词发往 GitHub 或 Hugging Face，最多调用两个补采工具。后者把问题和选中证据的短摘要发往你指定的模型服务，可能产生费用。请勿输入敏感信息。

| 环境变量 | 用途 |
| --- | --- |
| `RADAR_GITHUB_TOKEN` | 可选，仅发送到 GitHub API。公开仓库查询无需授予写权限 |
| `RADAR_LLM_URL` | 完整的兼容 Chat Completions 的 HTTPS 地址，本机服务也可以用 HTTP |
| `RADAR_LLM_MODEL` | 该服务可用且支持工具调用的模型名 |
| `RADAR_LLM_KEY` | 可选，服务要求认证时使用，仅从后端进程环境读取 |

例如在 PowerShell 中连接一个已运行在本机的兼容服务。替换端口和模型名后重启项目。

```powershell
$env:RADAR_LLM_URL = "http://127.0.0.1:8000/v1/chat/completions"
$env:RADAR_LLM_MODEL = "your-tool-capable-model"
uv run --frozen python -m radar
```

项目只读取进程环境，不自动加载 `.env` 文件。模型先提交结构化检索参数，再根据入选证据生成有编号引用的分析。请求失败或引用编号越界时回退到本地结果。引用编号有效不代表内容正确，点击原文复核。

## 开发

后端采用 FastAPI、HTTPX、Beautiful Soup、defusedxml 和 SQLite。前端采用原生 ES Modules、CSS 与 SVG，无需 Node 构建。服务运行时可打开 [API 文档](http://127.0.0.1:8765/api/docs)。

```sh
uv run --frozen ruff check radar tests benchmark
uv run --frozen ruff format --check radar tests benchmark
uv run --frozen python -m pytest -q
```

测试使用模拟 HTTP、临时数据库和自制样本。MIT 许可覆盖本仓库的原创代码，来源网站的内容、名称与商标归各自权利人所有。仓库不提供第三方原始数据库或模型权重。
