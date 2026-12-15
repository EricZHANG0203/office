# 源仓库初始化与环境维护

本节适用于 `office` 源仓库（含 `envs/office.yml`、`envs/requirements.txt`、`tools/init_office.ps1` 与 `tools/setup_models.ps1`）。若已将 Skill 搬运到其他项目，请改看[运行与初始化](runtime.md)，不在宿主项目内建环境或改包。

适用 Windows x64，先安装 Miniconda 或其他提供 Conda 的发行版。脚本从 `envs/office.yml` 创建 Python 3.12 环境，先装 Conda 包，再按 `envs/requirements.txt` 补齐固定版本。准备联网和足够磁盘空间，CUDA 包较大。安装环境无需先激活 Python。

## 首次使用（任意新机器两步完成）

在 `office` 仓库根目录用 PowerShell 运行：

```powershell
# 1. 创建并验证 Conda office 环境
.\tools\init_office.ps1 -RunTests
.\tools\run_in_office.bat --where

# 2. 绑定本机非系统盘公共模型目录（按需追加 -DownloadMinerU 下载本地 pipeline 权重）
.\tools\setup_models.ps1 -ModelsDir "<非系统盘目录>" -DownloadMinerU
```

- 不指定位置时按下方顺序寻找 `office`。确实不存在时，在 Conda 的首选环境目录创建。找不到 Conda 时，在 Miniconda 终端运行或用 `-CondaExe` 指定 `Scripts\conda.exe` 的路径。
- `-Prefix` 优先级最高，用于指定目标环境目录。`-DryRun` 只预演 Conda 求解或报告已存在的环境，不安装、不写本机配置。已有环境默认只自检，不更新软件包。拒绝 base、非环境目录和有歧义的同名环境。
- 新环境优先安装 Conda 清单并写入该环境的 `.condarc`。从清单读取 [PyTorch CUDA 构建](https://pytorch.org/get-started/previous-versions/)，安装前检查包归属。pip 只安装清单里的补充包，不自行升级依赖。
- 新环境通过自检和可选测试后才记录本机路径。已有环境只补充缺失的配置文件，保留现有配置。`-NoLocalConfig` 禁止写入本机配置。
- 若 Conda 阶段已完成、补包或验证中断，排查错误后用同一位置和清单重跑，加 `-Resume`。只有本脚本标记的未完成环境可续跑。若 Conda 创建本身失败，先检查目标和报错，不自动删除或覆盖。

## 日常定位与自检

定位顺序与强约束见[运行与初始化](runtime.md)。需要激活钩子的工具用 `conda activate office`。

```powershell
.\tools\setup_models.ps1 -Check -RequireMinerU
.\tools\run_in_office.bat python tools\check_env.py
.\tools\run_in_office.bat python tools\check_env.py --gpu
.\tools\run_in_office.bat python -B -m unittest discover -s tools\tests -v
```

本机 INI 的 `OFFICE_PREFIX` 为包含 `python.exe` 和 `conda-meta` 的绝对目录，`CONDA_EXE` 为可选管理程序路径，值不带引号。`envs/office.local.ini`、`envs/conda-builds.txt`、`envs/update-review.md` 以及环境内的 `etc/office-paths.ini` 均不随工具包发布。

本清单使用 Netlib，避免 Windows 上 MKL 的 OpenMP 运行库与 PyTorch 冲突。需要单独调用 Torchvision 的脚本先执行 `from PIL import Image`，再导入 `torchvision`，避免图像 DLL 加载顺序冲突。

GPU 检查逐卡运算，至少一张可用即通过；当前清单使用 PyTorch `cu128`（覆盖 `sm_61`–`sm_120`，兼容 GTX 10 系至 RTX 50 系列，需支持 CUDA 12.8+ 的显卡驱动）。模型、显卡驱动、字体及 Office 客户端需另备。MinerU 3.x 的本地模型见用户目录 `mineru.json` 或 `MINERU_TOOLS_CONFIG_JSON` 指向的 `models-dir.pipeline`；推荐使用 `setup_models.ps1` 将 `MODELS_DATA_DIR`、`MODELSCOPE_CACHE`、`HF_HOME`、`TORCH_HOME` 与 `MINERU_TOOLS_CONFIG_JSON` 统一放到非系统盘。变更依赖遵循[升级 SOP](tool-updates.md)。
