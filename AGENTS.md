# Office 工作区

- 以用户指定的任务、目录和格式为准。续做沿用原结构。默认文字报告用中文 Markdown，简单答疑直接回复。
- 原件和已确认稿默认只读，修改时另存。仅处理本次材料，不批量移动、覆盖或清空历史文件。优先本地处理，未经授权不外发材料。
- 文档任务和环境维护共用 [office-doc-processor](.agents/skills/office-doc-processor/SKILL.md)，只读当前任务涉及的 SOP。原生编辑可直接使用对应格式工具。
- Python 统一使用 Conda `office`。新会话先在仓库根目录执行 `.\tools\run_in_office.bat --where`，确认解释器后用 `.\tools\run_in_office.bat python ...`。本机路径在 `envs/office.local.ini`，其他机器见[环境定位与恢复](.agents/skills/office-doc-processor/references/environment.md)。一次性脚本放任务的 `tmp/`，共用工具放 `tools/`。
- 首次配置或用户要求初始化时，在 PowerShell 运行 [`.\tools\init_office.ps1 -RunTests`](tools/init_office.ps1)，并按需运行 [`.\tools\setup_models.ps1 -ModelsDir <非系统盘目录>`](tools/setup_models.ps1) 绑定本机公共模型目录（`modelsData`）。已有环境只检查。先看方案可加 `-DryRun`，不要清空现有目录或改用系统 Python。
- 新装、更新和恢复都优先用 Conda，先查 `conda-forge` 和 `defaults` 并预演依赖。只有缺包、缺少所需构建或无法兼容时才用 `office` 的 `python -m pip`，记录原因。已有 pip 包也要先查 Conda，避免双重安装。见[依赖管理](.agents/skills/office-doc-processor/references/tool-updates.md)。
- 交付前核对实际结果。给出成果路径，说明重要假设、失败项和未验证范围。

## 分享工具

工作区混有私有资料。需要分享时，只从 `.\tools\run_in_office.bat python tools\export_toolkit.py --zip` 生成的白名单快照准备独立仓库。检查文件内容和 Git 暂存清单，不在混合工作区批量添加、强制添加或推送。发布、创建远程仓库和外发仍需用户明确授权。

新增可分享文件时同步修改 `.gitignore` 与 `tools/export_toolkit.py` 的清单。业务材料、机器配置、模型、日志、缓存和历史记录一律留在本机。
