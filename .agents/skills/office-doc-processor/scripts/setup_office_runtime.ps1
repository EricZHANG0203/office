# Windows PowerShell 5.1 and PowerShell 7. Portable preflight check & modelsData binder for office-doc-processor.
[CmdletBinding(DefaultParameterSetName = 'Check')]
param(
    [Parameter(ParameterSetName = 'Check')]
    [switch]$Check,

    [Parameter(ParameterSetName = 'Bind', Mandatory = $true)]
    [string]$ModelsDir,

    [Parameter(ParameterSetName = 'Bind')]
    [switch]$DownloadMinerU,

    [Parameter(ParameterSetName = 'Bind')]
    [ValidateSet('modelscope', 'huggingface', 'auto')]
    [string]$Source = 'modelscope',

    [Parameter(ParameterSetName = 'Bind')]
    [switch]$AllowSystemDrive,

    [Parameter(ParameterSetName = 'Bind')]
    [switch]$DryRun,

    [switch]$RequireMinerU,
    [string]$OfficePrefix,
    [switch]$NoUserEnv
)

$ErrorActionPreference = 'Stop'
$scriptDir = $PSScriptRoot
$runnerBat = Join-Path $scriptDir 'run_in_office.bat'
$repoRoot = $null
$candidateRoot = $scriptDir
for ($i = 0; $i -lt 4 -and $candidateRoot; $i++) {
    $candidateRoot = Split-Path -Parent $candidateRoot
}
if ($candidateRoot -and (Test-Path -LiteralPath (Join-Path $candidateRoot 'tools\init_office.ps1') -PathType Leaf)) {
    $repoRoot = $candidateRoot
}

function Read-IniFile([string]$Path) {
    $map = @{}
    if ($Path -and (Test-Path -LiteralPath $Path -PathType Leaf)) {
        foreach ($line in [IO.File]::ReadAllLines($Path)) {
            if ($line -match '^([A-Za-z0-9_]+)=(.+)$') {
                $map[$Matches[1]] = $Matches[2].Trim()
            }
        }
    }
    return $map
}

function Test-ValidOfficePrefix([string]$Path) {
    if (-not $Path) { return $false }
    if (-not (Test-Path -LiteralPath (Join-Path $Path 'conda-meta\history') -PathType Leaf)) { return $false }
    if (-not (Test-Path -LiteralPath (Join-Path $Path 'python.exe') -PathType Leaf)) { return $false }
    if (Test-Path -LiteralPath (Join-Path $Path 'condabin\conda.bat') -PathType Leaf) { return $false }
    return $true
}

function Resolve-OfficeEnvironment {
    $result = @{ Status = 'MISSING'; Prefix = $null; CondaExe = $null; Reason = '' }
    $repoIni = if ($repoRoot) { Read-IniFile (Join-Path $repoRoot 'envs\office.local.ini') } else { @{} }
    if ($repoIni['CONDA_EXE']) { $result.CondaExe = $repoIni['CONDA_EXE'] }
    if (-not $result.CondaExe -and $env:CONDA_EXE) { $result.CondaExe = $env:CONDA_EXE }

    $explicit = $null
    if ($OfficePrefix) {
        $explicit = $OfficePrefix
    } elseif ($env:OFFICE_PREFIX) {
        $explicit = $env:OFFICE_PREFIX
    } elseif ($env:CONDA_DEFAULT_ENV -eq 'office' -and $env:CONDA_PREFIX) {
        $explicit = $env:CONDA_PREFIX
    } elseif ($repoIni['OFFICE_PREFIX']) {
        $explicit = $repoIni['OFFICE_PREFIX']
    }

    if ($explicit) {
        $norm = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($explicit).TrimEnd('\')
        if ($norm -and (Test-Path -LiteralPath (Join-Path $norm 'condabin\conda.bat') -PathType Leaf)) {
            $result.Status = 'INVALID'
            $result.Reason = "Refusing to use Conda base installation: $norm"
            return $result
        }
        if (Test-ValidOfficePrefix $norm) {
            $result.Status = 'OK'
            $result.Prefix = $norm
            return $result
        }
        $result.Status = 'MISSING'
        $result.Reason = "Configured office prefix is not a valid Conda environment: $norm"
        return $result
    }

    $candidates = New-Object System.Collections.Generic.List[string]
    $registry = Join-Path $env:USERPROFILE '.conda\environments.txt'
    if (Test-Path -LiteralPath $registry -PathType Leaf) {
        foreach ($line in [IO.File]::ReadAllLines($registry)) {
            $item = $line.Trim().TrimEnd('\')
            if ($item -and ((Split-Path -Leaf $item) -ieq 'office') -and (Test-ValidOfficePrefix $item)) {
                $candidates.Add((Get-Item -LiteralPath $item).FullName.TrimEnd('\'))
            }
        }
    }

    if ($candidates.Count -eq 0) {
        $roots = New-Object System.Collections.Generic.List[string]
        if ($result.CondaExe -and (Test-Path -LiteralPath $result.CondaExe -PathType Leaf)) {
            $condaDir = Split-Path -Parent (Get-Item -LiteralPath $result.CondaExe).FullName
            $condaRoot = if ($condaDir) { Split-Path -Parent $condaDir } else { $null }
            if ($condaRoot) { $roots.Add((Join-Path $condaRoot 'envs\office')) }
        }
        foreach ($homeDir in @($env:USERPROFILE, $env:ProgramData)) {
            if ($homeDir) {
                foreach ($folder in 'miniconda3', 'anaconda3', 'miniforge3') {
                    $roots.Add((Join-Path $homeDir "$folder\envs\office"))
                }
            }
        }
        foreach ($cand in $roots) {
            if (Test-ValidOfficePrefix $cand) {
                $candidates.Add((Get-Item -LiteralPath $cand).FullName.TrimEnd('\'))
            }
        }
    }

    $unique = @($candidates | Sort-Object -Unique)
    if ($unique.Count -gt 1) {
        $result.Status = 'AMBIGUOUS'
        $result.Reason = 'Multiple Conda office environments found: ' + ($unique -join '; ')
        return $result
    }
    if ($unique.Count -eq 1) {
        $result.Status = 'OK'
        $result.Prefix = $unique[0]
        if (-not $result.CondaExe) {
            $parentEnvs = Split-Path -Parent $unique[0]
            if ($parentEnvs -and ((Split-Path -Leaf $parentEnvs) -ieq 'envs')) {
                $condaBase = Split-Path -Parent $parentEnvs
                if ($condaBase) {
                    $guess = Join-Path $condaBase 'Scripts\conda.exe'
                    if (Test-Path -LiteralPath $guess -PathType Leaf) { $result.CondaExe = $guess }
                }
            }
        }
        return $result
    }

    $result.Status = 'MISSING'
    $result.Reason = 'No Conda environment named "office" was found.'
    return $result
}

function Get-EffectiveSetting([string]$Name, [hashtable]$EnvIni) {
    $procVal = [Environment]::GetEnvironmentVariable($Name, 'Process')
    if ($procVal) { return $procVal.Trim() }
    if (-not $NoUserEnv) {
        try {
            $userVal = [Environment]::GetEnvironmentVariable($Name, 'User')
            if ($userVal) { return $userVal.Trim() }
        } catch {}
    }
    if ($EnvIni -and $EnvIni[$Name]) { return $EnvIni[$Name].Trim() }
    return $null
}

function Write-TextAtomic([string]$Path, [string]$Content) {
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    $temp = $Path + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
    [IO.File]::WriteAllText($temp, $Content, [Text.UTF8Encoding]::new($false))
    if ([IO.File]::Exists($Path)) {
        [IO.File]::Replace($temp, $Path, $temp + '.bak')
        if ([IO.File]::Exists($temp + '.bak')) { [IO.File]::Delete($temp + '.bak') }
    } else {
        [IO.File]::Move($temp, $Path)
    }
}

function Get-MinerUStatus([string]$ConfigPath) {
    $info = @{ Status = 'MISSING'; ConfigFile = $ConfigPath; PipelineDir = $null }
    $resolvedConfig = $ConfigPath
    if (-not $resolvedConfig) {
        $fallback = Join-Path $env:USERPROFILE 'mineru.json'
        if (Test-Path -LiteralPath $fallback -PathType Leaf) {
            $resolvedConfig = $fallback
            $info.ConfigFile = $fallback
        }
    }
    if (-not $resolvedConfig -or -not (Test-Path -LiteralPath $resolvedConfig -PathType Leaf)) {
        return $info
    }
    try {
        $data = [IO.File]::ReadAllText($resolvedConfig, [Text.UTF8Encoding]::new($false)) | ConvertFrom-Json
        $pipe = $data.'models-dir'.pipeline
        if ($pipe -and (Test-Path -LiteralPath $pipe -PathType Container)) {
            $hasEntry = Get-ChildItem -LiteralPath $pipe -Force -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($hasEntry) {
                $info.Status = 'OK'
                $info.PipelineDir = $pipe
            }
        }
    } catch {}
    return $info
}

$office = Resolve-OfficeEnvironment

if ($PSCmdlet.ParameterSetName -eq 'Bind') {
    if ($office.Status -ne 'OK') {
        Write-Host "STATUS_CONDA=$($office.Status)"
        Write-Host "DETAIL=$($office.Reason)"
        throw 'A valid Conda "office" environment is required before binding modelsData.'
    }
    $fullModels = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ModelsDir)
    if (-not $fullModels -or $fullModels -eq [IO.Path]::GetPathRoot($fullModels)) {
        throw 'ModelsDir must be a subdirectory, not a drive root.'
    }
    $resolvedModels = $fullModels.TrimEnd('\')
    if (Test-Path -LiteralPath $resolvedModels -PathType Leaf) {
        throw "ModelsDir points to an existing file, not a directory: $resolvedModels"
    }
    $sysDrive = if ($env:SystemDrive) { $env:SystemDrive.TrimEnd('\') } else { '' }
    $targetRoot = [IO.Path]::GetPathRoot($fullModels).TrimEnd('\')
    if ($sysDrive -and ($targetRoot -ieq $sysDrive) -and -not $AllowSystemDrive) {
        throw "Refusing to place modelsData on system drive ($sysDrive). Choose a non-system data drive or pass -AllowSystemDrive."
    }

    $subDirs = @{
        MODELS_DATA_DIR          = $resolvedModels
        MODELSCOPE_CACHE         = Join-Path $resolvedModels 'modelscope'
        HF_HOME                  = Join-Path $resolvedModels 'huggingface'
        TORCH_HOME               = Join-Path $resolvedModels 'torch'
        MINERU_DIR               = Join-Path $resolvedModels 'mineru'
        MINERU_TOOLS_CONFIG_JSON = Join-Path $resolvedModels 'mineru\mineru.json'
    }
    $envIniPath = Join-Path $office.Prefix 'etc\office-paths.ini'

    if ($DryRun) {
        Write-Host 'DRY_RUN=1'
        Write-Host "OFFICE_PREFIX=$($office.Prefix)"
        Write-Host "MODELS_DATA_DIR=$($subDirs.MODELS_DATA_DIR)"
        Write-Host "MODELSCOPE_CACHE=$($subDirs.MODELSCOPE_CACHE)"
        Write-Host "HF_HOME=$($subDirs.HF_HOME)"
        Write-Host "TORCH_HOME=$($subDirs.TORCH_HOME)"
        Write-Host "MINERU_TOOLS_CONFIG_JSON=$($subDirs.MINERU_TOOLS_CONFIG_JSON)"
        Write-Host "ENV_PATHS_INI=$envIniPath"
        Write-Host "DOWNLOAD_MINERU=$([bool]$DownloadMinerU) (source=$Source)"
        exit 0
    }

    foreach ($dir in @($subDirs.MODELS_DATA_DIR, $subDirs.MODELSCOPE_CACHE, $subDirs.HF_HOME, $subDirs.TORCH_HOME, $subDirs.MINERU_DIR)) {
        if (-not (Test-Path -LiteralPath $dir)) {
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
        }
    }

    $readmePath = Join-Path $resolvedModels 'README.md'
    if (-not (Test-Path -LiteralPath $readmePath -PathType Leaf)) {
        $readme = @(
            '# 本机公共模型数据目录（modelsData）'
            ''
            '本目录用于跨项目集中存放本机的模型权重、缓存与工具索引配置，不随业务仓库提交。'
            ''
            '- `modelscope/`：ModelScope 公共缓存（`MODELSCOPE_CACHE`）'
            '- `huggingface/`：Hugging Face 公共缓存（`HF_HOME`）'
            '- `torch/`：PyTorch / torchvision 预训练权重缓存（`TORCH_HOME`）'
            '- `mineru/`：MinerU 配置文件 `mineru.json`（`MINERU_TOOLS_CONFIG_JSON`）'
            ''
            '后续可在同级继续扩展 `ollama/`、`datasets/`、`checkpoints/` 等其他模型目录。'
        ) -join [Environment]::NewLine
        Write-TextAtomic $readmePath ($readme + [Environment]::NewLine)
    }

    $iniLines = New-Object System.Collections.Generic.List[string]
    if ($office.CondaExe) { $iniLines.Add("CONDA_EXE=$($office.CondaExe)") }
    $iniLines.Add("MODELS_DATA_DIR=$($subDirs.MODELS_DATA_DIR)")
    $iniLines.Add("MODELSCOPE_CACHE=$($subDirs.MODELSCOPE_CACHE)")
    $iniLines.Add("HF_HOME=$($subDirs.HF_HOME)")
    $iniLines.Add("TORCH_HOME=$($subDirs.TORCH_HOME)")
    $iniLines.Add("MINERU_TOOLS_CONFIG_JSON=$($subDirs.MINERU_TOOLS_CONFIG_JSON)")
    Write-TextAtomic $envIniPath (($iniLines -join [Environment]::NewLine) + [Environment]::NewLine)

    if (-not $NoUserEnv) {
        foreach ($key in 'MODELS_DATA_DIR', 'MODELSCOPE_CACHE', 'HF_HOME', 'TORCH_HOME', 'MINERU_TOOLS_CONFIG_JSON') {
            [Environment]::SetEnvironmentVariable($key, $subDirs[$key], 'User')
        }
    }

    if ($DownloadMinerU) {
        $saved = @{}
        $overrideKeys = 'OFFICE_PREFIX', 'MODELS_DATA_DIR', 'MODELSCOPE_CACHE', 'HF_HOME', 'TORCH_HOME', 'MINERU_TOOLS_CONFIG_JSON'
        foreach ($k in $overrideKeys) { $saved[$k] = [Environment]::GetEnvironmentVariable($k, 'Process') }
        try {
            $env:OFFICE_PREFIX = $office.Prefix
            $env:MODELS_DATA_DIR = $subDirs.MODELS_DATA_DIR
            $env:MODELSCOPE_CACHE = $subDirs.MODELSCOPE_CACHE
            $env:HF_HOME = $subDirs.HF_HOME
            $env:TORCH_HOME = $subDirs.TORCH_HOME
            $env:MINERU_TOOLS_CONFIG_JSON = $subDirs.MINERU_TOOLS_CONFIG_JSON
            & $runnerBat mineru-models-download -s $Source -m pipeline
            if ($LASTEXITCODE -ne 0) { throw "mineru-models-download failed (exit $LASTEXITCODE)." }
        } finally {
            foreach ($k in $overrideKeys) { [Environment]::SetEnvironmentVariable($k, $saved[$k], 'Process') }
        }
    }
}

# Preflight / verification report
Write-Host "STATUS_CONDA=$($office.Status)"
if ($office.Status -ne 'OK') {
    Write-Host "DETAIL=$($office.Reason)"
    if ($repoRoot) {
        Write-Host 'NEXT_ACTION=Run .\tools\init_office.ps1 -RunTests from the office repository root to create the Conda "office" environment.'
    } else {
        Write-Host 'NEXT_ACTION=Conda "office" environment is not ready. Initialize it from the office toolkit repository (init_office.ps1 -RunTests) or set OFFICE_PREFIX. Do NOT install office packages into the host project environment.'
    }
    exit 10
}

Write-Host "OFFICE_PREFIX=$($office.Prefix)"
Write-Host "PYTHON=$(Join-Path $office.Prefix 'python.exe')"
if ($office.CondaExe) { Write-Host "CONDA_EXE=$($office.CondaExe)" }

$envIni = Read-IniFile (Join-Path $office.Prefix 'etc\office-paths.ini')
$modelsRoot = Get-EffectiveSetting 'MODELS_DATA_DIR' $envIni
$msCache = Get-EffectiveSetting 'MODELSCOPE_CACHE' $envIni
$hfHome = Get-EffectiveSetting 'HF_HOME' $envIni
$torchHome = Get-EffectiveSetting 'TORCH_HOME' $envIni
$mineruCfg = Get-EffectiveSetting 'MINERU_TOOLS_CONFIG_JSON' $envIni

$modelsReady = [bool]($modelsRoot -and (Test-Path -LiteralPath $modelsRoot -PathType Container))
Write-Host ("STATUS_MODELS_DIR=" + $(if ($modelsReady) { 'OK' } else { 'MISSING' }))
if ($modelsRoot) { Write-Host "MODELS_DATA_DIR=$modelsRoot" }
if ($msCache) { Write-Host "MODELSCOPE_CACHE=$msCache" }
if ($hfHome) { Write-Host "HF_HOME=$hfHome" }
if ($torchHome) { Write-Host "TORCH_HOME=$torchHome" }
if ($mineruCfg) { Write-Host "MINERU_TOOLS_CONFIG_JSON=$mineruCfg" }

$mineru = Get-MinerUStatus $mineruCfg
Write-Host "STATUS_MINERU_MODELS=$($mineru.Status)"
if ($mineru.PipelineDir) { Write-Host "MINERU_PIPELINE_DIR=$($mineru.PipelineDir)" }

if (-not $modelsReady) {
    Write-Host 'NEXT_ACTION=Shared modelsData directory is not configured. Ask the user to choose a non-system data directory, then run setup_office_runtime.ps1 -ModelsDir <path> [-DownloadMinerU].'
    exit 11
}

if ($RequireMinerU -and $mineru.Status -ne 'OK') {
    Write-Host "NEXT_ACTION=MinerU local pipeline weights are missing. Confirm with the user and run setup_office_runtime.ps1 -ModelsDir `"$modelsRoot`" -DownloadMinerU."
    exit 12
}

Write-Host 'READY=OK'
exit 0
