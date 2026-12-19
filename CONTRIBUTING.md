# 参与 AI Radar

欢迎提交数据源修复、主题识别用例和可复现实验。请先看[实现说明](docs/design.md)。

1. 从 main 新建分支，运行 `uv sync --frozen`。
2. 用 `uv run --frozen python -m radar --demo` 在本机验证界面，不需要模型密钥。
3. 新来源先在 `radar/domain.py` 定义名称、允许的链接域名和指标，再在 `radar/sources.py` 实现解析与采集。同步更新界面中的来源名称、图标、指标、颜色和测试。
4. 用自制 HTML、JSON、RSS 片段或者 `httpx.MockTransport` 验证正常与异常响应。不要把私有页面、Cookie、抓取数据库、密钥和原始运行日志提交到仓库。
5. 执行 README 中列出的 Ruff 与 pytest 命令。前端改动请对照[演示指南](docs/demo.md)检查鼠标和移动端交互，在 PR 描述中写明影响与验证结果。

修改依赖时，请同步更新锁文件与 pip 清单。

```sh
uv lock
uv export --frozen --no-dev --no-hashes --no-emit-project --output-file requirements.txt
```

发现可能暴露密钥或隐私的问题时，请避免在公开 issue 中附带真实数据。
