---
name: office-doc-processor
description: 处理文档转换、OCR、文献整理、Office（Word/Excel/PPT/PDF）编辑与文件交付，通过有约束的通用方式定位并复用本机 Conda office 环境与公共模型目录（modelsData），也支持在源仓库维护 office 环境。普通问答和其他项目自身依赖管理无需使用。
---

# Office 任务入口

先确认输入、目标和验收方式。按需选下面的规范，简单任务直接做。用户给出的路径与格式优先。

## 启动前检查（跨项目通用）

在调用 Python、Office 库或 MinerU 前，先运行本 Skill 自带的预检脚本（以本 Skill 目录为基准）：

```powershell
powershell -NoProfile -File "<skill-dir>\scripts\setup_office_runtime.ps1" -Check
```

- 需要使用 MinerU 本地 OCR / 复杂 PDF 解析时加 `-RequireMinerU`；日常定位可运行 `<skill-dir>\scripts\run_in_office.bat --where`。
- **退出码 10（缺 Conda `office` 或存在歧义）**：停止并在回复中指引用户从 `office` 仓库初始化公共 Conda `office` 环境，或设置 `OFFICE_PREFIX`。**严禁回退到系统 Python，也严禁向宿主项目的 venv/Conda 安装办公依赖。**
- **退出码 11（未配置 `modelsData`）**：向用户说明并请用户指定一个非系统盘的公共模型数据目录，再执行 `setup_office_runtime.ps1 -ModelsDir <用户指定目录>`（仅在需要 MinerU 且用户确认后再加 `-DownloadMinerU`）。**严禁静默往系统盘下载大权重。**
- **退出码 12（缺 MinerU 本地权重）**：提示用户确认下载 `pipeline` 权重至已配置的 `modelsData`；若当前仅做 Word/Excel/PPT 或纯文本 PDF（MarkItDown/PyMuPDF），无需权重可直接继续。
- 全部办公脚本通过 `<skill-dir>\scripts\run_in_office.bat python ...` 执行，子进程自动隔离环境并注入本机 `MODELS_DATA_DIR` 等缓存路径。详见[运行与初始化](references/runtime.md)。

| 任务 | 读取 |
|---|---|
| 检查/绑定 Conda `office` 与 `modelsData` | [运行与初始化](references/runtime.md) |
| 接收资料、续做、整理版本 | [目录与版本](references/pipeline.md) |
| 选择转换工具、批量提取、OCR | [工具选择](references/format-and-tools.md) · [增量解析](references/document-parsing.md) |
| 综合材料、论文和图文导出 | [文献与来源](references/literature.md) |
| 编辑或核对文件 | [Word](references/word.md) · [Excel](references/excel.md) · [PPT](references/powerpoint.md) · [PDF](references/pdf.md)，只选相关格式 |
| 交付文件 | [验收](references/delivery.md) |
| 源仓库首次建环境、恢复或升级工具 | [源仓库初始化](references/environment.md) · [升级](references/tool-updates.md) |

已有原稿需要保留格式时，在副本上直接编辑。需要提取内容时才解析。专用插件可用时按其要求执行，仍按本任务的交付目标验收。
