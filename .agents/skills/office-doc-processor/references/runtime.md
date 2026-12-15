# 运行环境与模型目录初始化（跨项目通用）

本 Skill 设计为可整目录搬运到任意 Windows x64 项目中独立使用，通过有约束的定位机制复用本机统一的 Conda `office` 环境与公共模型目录（`modelsData`），不污染宿主项目自身的 Python、venv 或依赖清单。

## 1. 预检与自动发现

进入文档处理任务前运行 [setup_office_runtime.ps1](../scripts/setup_office_runtime.ps1)：

```powershell
# 基础预检：检查 Conda office 与 modelsData 是否就绪
powershell -NoProfile -File "<skill-dir>\scripts\setup_office_runtime.ps1" -Check

# 需要本地 MinerU OCR / 版面识别时，同时核验 pipeline 本地权重
powershell -NoProfile -File "<skill-dir>\scripts\setup_office_runtime.ps1" -Check -RequireMinerU

# 快速查看当前解析出的解释器与全部模型缓存路径
"<skill-dir>\scripts\run_in_office.bat" --where
```

### 退出码与引导动作

| 退出码 | 状态 | 应当如何处理 |
|---|---|---|
| `0` | `READY=OK` | Conda `office` 与 `modelsData`（及要求的 MinerU 权重）均已就绪，直接开展任务 |
| `10` | `STATUS_CONDA=MISSING/AMBIGUOUS/INVALID` | 停止执行；若在 `office` 源仓库则运行 `init_office.ps1 -RunTests`，若在其他项目则指引用户先到 `office` 仓库建好公共 `office` 环境或设置 `OFFICE_PREFIX` |
| `11` | `STATUS_MODELS_DIR=MISSING` | 不自动在系统盘建目录；向用户询问一个非系统盘数据目录作为本机公共 `modelsData`，再用 `-ModelsDir` 完成绑定 |
| `12` | `STATUS_MINERU_MODELS=MISSING` | 仅在 `-RequireMinerU` 时触发；若任务需要 MinerU 本地解析，向用户确认后加 `-DownloadMinerU` 下载；否则可直接用 MarkItDown / 原生 Office 库继续 |

## 2. 绑定公共模型目录（`modelsData`）

当预检提示未配置 `modelsData` 时，经用户指定非系统盘目录后运行：

```powershell
# 先预演，确认将创建的子目录与写入路径
powershell -NoProfile -File "<skill-dir>\scripts\setup_office_runtime.ps1" -ModelsDir "<非系统盘目录>" -DryRun

# 正式绑定目录、写入用户级环境变量与 <OFFICE_PREFIX>\etc\office-paths.ini
powershell -NoProfile -File "<skill-dir>\scripts\setup_office_runtime.ps1" -ModelsDir "<非系统盘目录>"

# 如需同时下载 MinerU pipeline 本地权重（默认 modelscope，可选 -Source huggingface）
powershell -NoProfile -File "<skill-dir>\scripts\setup_office_runtime.ps1" -ModelsDir "<非系统盘目录>" -DownloadMinerU
```

该目录按通用多框架结构分层，供本机所有项目共享（后续可并列扩展其他模型目录）：
- `modelscope/`：`MODELSCOPE_CACHE`（ModelScope 公共缓存，含 MinerU 权重）
- `huggingface/`：`HF_HOME`（Hugging Face 公共缓存）
- `torch/`：`TORCH_HOME`（PyTorch / torchvision 预训练权重缓存）
- `mineru/`：`MINERU_TOOLS_CONFIG_JSON` 指向 `mineru/mineru.json`

默认拒绝把 `modelsData` 放在系统盘或盘符根目录；若单盘机器确有需要，需显式追加 `-AllowSystemDrive`。配置会同时写入 Windows 用户级环境变量与 `<OFFICE_PREFIX>\etc\office-paths.ini`，即使当前 IDE 尚未重启，经由 `run_in_office.bat` 启动的子进程也能立即生效。

## 3. 有约束的定位规则与隔离守卫

[run_in_office.bat](../scripts/run_in_office.bat) 与预检脚本遵循同一套顺序定位 `office`：
1. 环境变量 `OFFICE_PREFIX`（优先级最高）；
2. 当前已激活且名称为 `office` 的 Conda 环境；
3. （仅在 `office` 源仓库内存在时）仓库的 `envs/office.local.ini`；
4. 用户 Conda 登记表 `%USERPROFILE%\.conda\environments.txt` 中名为 `office` 的**唯一**有效环境；
5. 常见 Conda 安装根目录（`CONDA_EXE` 同级、`%USERPROFILE%`、`%ProgramData%` 下的 `miniconda3`、`anaconda3`、`miniforge3`）中名为 `office` 的**唯一**有效环境。

强约束：
- 拒绝 Conda `base`（检测到 `condabin\conda.bat` 即退出）；
- 存在多个同名 `office` 环境时拒绝猜测，要求显式指定 `OFFICE_PREFIX`；
- 找不到有效 `office` 环境（必须同时存在 `python.exe` 与 `conda-meta\history`）时直接报错退出，绝不回退到系统 Python 或宿主项目虚拟环境；
- 运行时强制子进程隔离 `PYTHONHOME`、`PYTHONPATH`、`PYTHONNOUSERSITE=1`、`PYTHONUTF8=1`，不修改宿主终端状态；
- 当检测到代理环境变量或调用 MinerU 时，自动向子进程 `NO_PROXY` 补充 `127.0.0.1,localhost`（保留已有规则），既防止开启代理/VPN 时 MinerU 3.x 访问本机回环 API 超时，也不破坏普通联网命令对 Windows 系统代理的继承；
- 单独调用 Torchvision 的脚本需先 `from PIL import Image`，再导入 `torchvision`，避免 Windows 图像 DLL 加载顺序冲突。

## 4. 环境维护边界

将本 Skill 搬运到其他项目后，仅用于**检测、绑定 `modelsData` 与执行办公文档任务**。如需首次创建、恢复或升级 Conda `office` 内的软件包，请回到 `office` 源仓库按[源仓库初始化](environment.md)与[升级 SOP](tool-updates.md)执行。
