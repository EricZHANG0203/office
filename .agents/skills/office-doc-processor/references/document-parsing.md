# 增量解析

先按[运行与初始化](runtime.md)完成预检（用 MinerU 时加 `-RequireMinerU`）。参数依次为任务目录、相对 `raw/` 的文件；省略文件名会递归处理整个 `raw/`，先核对范围。其他布局可直接调用对应工具，无需搬动原件。

```powershell
# 跨项目通用调用（以本 Skill 目录为基准）
"<skill-dir>\scripts\run_in_office.bat" python "<skill-dir>\scripts\parse_docs.py" ".\任务" "资料\报告.pdf" --engine markitdown
"<skill-dir>\scripts\run_in_office.bat" python "<skill-dir>\scripts\parse_docs.py" ".\任务" "扫描件.pdf" --engine mineru --lang ch
"<skill-dir>\scripts\run_in_office.bat" python "<skill-dir>\scripts\parse_docs.py" ".\任务"
```

在 `office` 源仓库根目录也可继续使用兼容入口 `.\tools\run_in_office.bat python tools\parse_docs.py ...`。

- 默认 PDF、图片走本地 MinerU 3.x `pipeline`，常用 Office、HTML、CSV 走 MarkItDown。英文 OCR 可选 `--lang en`。直接读已有 Markdown。核对跳过项。
- `parsed/<相对路径含扩展名>/<批次>/manifest.json` 记录来源、SHA-256、工具版本、参数和产物校验值。只用本次返回的 Markdown。保留旧结果和人工稿。
- 内容、引擎、版本或参数变化会重做。模型权重变化不在缓存键内，需另选工作目录验证。异常查 `tmp/` 日志，单项失败会继续，退出码 1 表示存在失败。
- 非空文本仍可能有漏页、乱码、双栏错序或图表缺失。抽查原页，必要时换工具或针对问题页重做。交付 Markdown 见[图文导出](literature.md)。
