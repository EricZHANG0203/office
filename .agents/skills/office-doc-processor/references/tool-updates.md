# 依赖管理

**Conda 优先，pip 仅补缺。** 新增、更新、来源迁移和恢复均适用。只询问版本时止于评估。默认使用单一 `office` 环境。

1. 按[自检步骤](environment.md)记录基线。核对 Python 发行名与 Conda 包名，先查 `conda-forge` 和 `defaults`。包来自 pip 时也要重新检查。版本、平台、Python、CUDA 构建都要匹配。
2. 先预演。纯来源迁移保持现用版本，检查新增、降级、换源、删除和共享文件。镜像超时先排查网络，不能据此判定缺包。
3. 能用 Conda 时先备份、预下载，核对包内版本和文件归属，再切换。已有 pip 副本先移除再由 Conda 安装，不能在 Conda 覆盖后卸载同名 pip 包。失败时按原清单分别恢复。
4. 仅在没有对应包、缺必要版本或构建、求解冲突或验证失败时使用 `office` 的 `python -m pip`。补齐依赖时仍先查 Conda。先看预演计划，防止 pip 替换 Conda 管理的版本。记录具体例外和原因。
5. 每批跑 `python -m pip check` 和回归用例，涉及 GPU 或 OCR 时另测本地样本。通过后用 `python tools\check_env.py --export` 同步清单，核对差异和恢复预演，将变更记在本地 `envs/update-review.md`。

在已初始化 Conda 的 PowerShell 中预演。例如：

```powershell
conda search --override-channels -c conda-forge -c defaults --full-name pypdf
conda install -n office --override-channels -c conda-forge -c defaults --freeze-installed --dry-run pypdf
```

跨主版本时先核对接口、模型和缓存格式。共享 `pptx`、`cv2` 或 CUDA 组件要验证所有调用方。
