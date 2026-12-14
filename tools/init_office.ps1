# Windows PowerShell 5.1 and PowerShell 7. No activated Python required.
[CmdletBinding()]
param(
    [string]$CondaExe,
    [string]$Prefix,
    [switch]$DryRun,
    [switch]$RunTests,
    [switch]$NoLocalConfig,
    [switch]$Resume
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$manifest = Join-Path $root 'envs\office.yml'
$requirements = Join-Path $root 'envs\requirements.txt'
$ini = Join-Path $root 'envs\office.local.ini'

function Resolve-Manager {
    if ($CondaExe) {
        if (-not (Test-Path -LiteralPath $CondaExe -PathType Leaf)) { throw "Missing Conda: $CondaExe" }
        return (Get-Item -LiteralPath $CondaExe).FullName
    }
    $cmd = Get-Command conda.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $choices = @($env:CONDA_EXE, $local['CONDA_EXE'])
    if ($cmd) { $choices += $cmd.Source }
    foreach ($homeDir in @($env:USERPROFILE, $env:ProgramData)) {
        if ($homeDir) {
            foreach ($folder in 'miniconda3', 'anaconda3', 'miniforge3') {
                $choices += Join-Path $homeDir "$folder\Scripts\conda.exe"
            }
        }
    }
    foreach ($item in $choices) {
        if ($item -and (Test-Path -LiteralPath $item -PathType Leaf)) {
            return (Get-Item -LiteralPath $item).FullName
        }
    }
    return $null
}

function Invoke-Manager {
    if ($managerPython) {
        & $managerPython -I -m conda @args
    } else {
        & $manager @args
    }
    if ($LASTEXITCODE -ne 0) { throw "Conda failed (exit $LASTEXITCODE)." }
}

function Invoke-Target {
    & $python -B @args
    if ($LASTEXITCODE -ne 0) { throw "Target Python failed (exit $LASTEXITCODE). See output above." }
}

function Resolve-Target {
    if ($Prefix) { return $Prefix }
    if ($env:OFFICE_PREFIX) { return $env:OFFICE_PREFIX }
    if ($env:CONDA_DEFAULT_ENV -eq 'office' -and $env:CONDA_PREFIX) { return $env:CONDA_PREFIX }
    if ($local['OFFICE_PREFIX']) { return $local['OFFICE_PREFIX'] }
    $known = @($info.envs)
    foreach ($dir in $info.envs_dirs) { $known += Join-Path $dir 'office' }
    $registry = Join-Path $env:USERPROFILE '.conda\environments.txt'
    if (Test-Path -LiteralPath $registry -PathType Leaf) { $known += [IO.File]::ReadAllLines($registry) }
    $existing = @($known | Where-Object {
        $_ -and (Split-Path -Leaf $_) -eq 'office' -and (Test-Path -LiteralPath $_)
    } | Sort-Object -Unique)
    if ($existing.Count -gt 1) { throw 'Multiple office environments found. Specify -Prefix.' }
    if ($existing.Count -eq 1) { return $existing[0] }
    if (-not $info.envs_dirs) { throw 'Conda not found. Open a Miniconda prompt or pass -CondaExe.' }
    return Join-Path $info.envs_dirs[0] 'office'
}

function Save-OfficeLocation {
    if ($NoLocalConfig -or (-not ($create -or $Resume) -and [IO.File]::Exists($ini))) { return }
    if ($local['OFFICE_PREFIX'] -eq $target -and $local['CONDA_EXE'] -eq $manager) { return }
    $data = "OFFICE_PREFIX=$target" + [Environment]::NewLine
    if ($manager) { $data += "CONDA_EXE=$manager" + [Environment]::NewLine }
    $temp = $ini + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
    [IO.File]::WriteAllText($temp, $data, [Text.UTF8Encoding]::new($false))
    if ([IO.File]::Exists($ini)) {
        [IO.File]::Replace($temp, $ini, $temp + '.bak')
    } else {
        [IO.File]::Move($temp, $ini)
    }
    Write-Host "Saved local paths: $ini"
}

# Keep changes to the process environment local to this invocation.
$keys = 'PYTHONHOME','PYTHONPATH','PYTHONNOUSERSITE','PYTHONUTF8','CONDA_PREFIX','CONDA_DEFAULT_ENV','PATH','PIP_USER','PIP_TARGET','PIP_PREFIX'
$original = @{}
foreach ($key in $keys) { $original[$key] = [Environment]::GetEnvironmentVariable($key) }
try {
    $env:PYTHONHOME = $null
    $env:PYTHONPATH = $null
    $env:PYTHONUTF8 = '1'
    $env:PYTHONNOUSERSITE = '1'
    $local = @{}
    if (Test-Path -LiteralPath $ini -PathType Leaf) {
        foreach ($line in [IO.File]::ReadAllLines($ini)) {
            if ($line -match '^(OFFICE_PREFIX|CONDA_EXE)=(.+)$') { $local[$Matches[1]] = $Matches[2] }
        }
    }
    $manager = Resolve-Manager
    $managerPython = $null
    $info = $null
    if ($manager) {
        $bin = Split-Path -Parent $manager
        if ((Split-Path -Leaf $bin) -eq 'Scripts') {
            $candidate = Join-Path (Split-Path -Parent $bin) 'python.exe'
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $managerPython = $candidate }
        }
        $info = (Invoke-Manager info --json | Out-String) | ConvertFrom-Json
        if ($info.platform -ne 'win-64') { throw 'These environment manifests require Windows x64.' }
    }
    $fullPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath((Resolve-Target))
    if ($fullPath -eq [IO.Path]::GetPathRoot($fullPath)) { throw 'A drive root cannot be an environment.' }
    $target = $fullPath.TrimEnd('\')
    if (-not $target -or $target -eq $info.root_prefix -or (Test-Path -LiteralPath "$target\condabin\conda.bat")) {
        throw 'Refusing to initialize a Conda base installation.'
    }
    $python = Join-Path $target 'python.exe'
    $history = Join-Path $target 'conda-meta\history'
    $pending = Join-Path $target 'conda-meta\office-init.pending'
    $stamp = (Get-FileHash -LiteralPath $manifest).Hash + (Get-FileHash -LiteralPath $requirements).Hash
    $wheels = @(Get-Content -LiteralPath $requirements -Encoding UTF8 | Where-Object { $_ -match '^(torch|torchvision)==' })
    if ($wheels.Count -ne 2 -or $wheels[0] -notmatch '^torch==[\d.]+\+(cu\d+)$') { throw 'Check torch wheel pins.' }
    $cuda = $Matches[1]
    if ($wheels[1] -notmatch "^torchvision==[\d.]+\+$cuda$") { throw 'Mismatched torchvision wheel.' }
    $create = -not (Test-Path -LiteralPath $target)
    if (($create -or $Resume) -and -not $manager) { throw 'Conda not found. Pass -CondaExe.' }
    Write-Host "Conda: $manager"
    Write-Host "Office: $target"
    if ($create) {
        if ($Resume) { throw 'No incomplete environment to resume.' }
        $plan = @('env','create','--prefix',$target,'--file',$manifest,'--no-default-packages')
        Write-Host 'Checking the Conda solution...'
        Invoke-Manager @plan --dry-run | Out-Null
        if ($DryRun) {
            Write-Host "Plan only. Next steps: $cuda wheels, pip fallback pins, validation."
            return
        }
        if (Test-Path -LiteralPath $target) { throw 'Target appeared during planning. Stopping.' }
        Invoke-Manager @plan --yes
        if (-not (Test-Path -LiteralPath $history -PathType Leaf)) { throw 'Conda did not finish creation.' }
        [IO.File]::WriteAllText($pending, $stamp)
    } else {
        if (-not (Test-Path -LiteralPath $history -PathType Leaf) -or -not (Test-Path -LiteralPath $python -PathType Leaf)) {
            throw 'Existing path is not a complete Conda prefix. It was left untouched.'
        }
        if ($Resume) {
            if (-not (Test-Path -LiteralPath $pending -PathType Leaf) -or [IO.File]::ReadAllText($pending) -ne $stamp) {
                throw 'Resume requires an incomplete initialization with the same manifests.'
            }
        } elseif (Test-Path -LiteralPath $pending) {
            throw 'Previous initialization incomplete. Review the error and retry with -Resume.'
        }
        if ($DryRun) { Write-Host 'Existing environment. No changes planned.'; return }
        if (-not $Resume) { Write-Host 'Existing environment: check only. No packages will be changed.' }
    }

    $env:CONDA_PREFIX = $target
    $env:CONDA_DEFAULT_ENV = 'office'
    $env:PATH = "$target;$target\Library\bin;$target\Scripts;$target\DLLs;$env:PATH"
    if ($create -or $Resume) {
        Invoke-Target (Join-Path $PSScriptRoot 'check_env.py') --before-pip
        $env:PIP_TARGET = $null
        $env:PIP_PREFIX = $null
        $env:PIP_USER = '0'
        $rc = Join-Path $target '.condarc'
        if (-not (Test-Path -LiteralPath $rc)) {
            [IO.File]::WriteAllLines($rc, @('channels:', '  - conda-forge', '  - defaults'))
        }
        Write-Host "Installing pinned PyTorch wheels ($cuda)..."
        Invoke-Target -m pip --isolated install --disable-pip-version-check --only-binary=:all: --no-deps --index-url "https://download.pytorch.org/whl/$cuda" @wheels
        Write-Host 'Installing the remaining pip fallback pins...'
        Invoke-Target -m pip --isolated install --disable-pip-version-check --only-binary=:all: --no-deps -r $requirements
    }
    Invoke-Target (Join-Path $PSScriptRoot 'check_env.py')
    if ($RunTests) {
        Push-Location -LiteralPath $root
        try { Invoke-Target -m unittest discover -s 'tools/tests' -v } finally { Pop-Location }
    }
    Save-OfficeLocation
    if ($create -or $Resume) { [IO.File]::Delete($pending) }
    Write-Host "Ready: $python"
} finally {
    foreach ($key in $keys) { [Environment]::SetEnvironmentVariable($key, $original[$key]) }
}
