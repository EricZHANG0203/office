@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" (
    echo Usage: run_in_office.bat --where ^| python script.py ...
    exit /b 2
)
set "REPO_INI=%~dp0..\..\..\..\envs\office.local.ini"
if not defined OFFICE_PREFIX if /i "%CONDA_DEFAULT_ENV%"=="office" if defined CONDA_PREFIX set "OFFICE_PREFIX=%CONDA_PREFIX%"
if exist "%REPO_INI%" (
    for /f "usebackq tokens=1,* delims==" %%K in ("%REPO_INI%") do (
        if /i "%%K"=="OFFICE_PREFIX" if not defined OFFICE_PREFIX set "OFFICE_PREFIX=%%L"
        if /i "%%K"=="CONDA_EXE" if not defined CONDA_EXE set "CONDA_EXE=%%L"
    )
)
if defined OFFICE_PREFIX goto validate
if exist "%USERPROFILE%\.conda\environments.txt" (
    for /f "usebackq delims=" %%P in ("%USERPROFILE%\.conda\environments.txt") do (
        if /i "%%~nxP"=="office" if exist "%%P\conda-meta\history" if exist "%%P\python.exe" if not exist "%%P\condabin\conda.bat" (
            call :record_candidate "%%~fP"
            if errorlevel 1 goto ambiguous
        )
    )
)
if defined OFFICE_PREFIX goto validate
if defined CONDA_EXE if exist "%CONDA_EXE%" (
    for %%C in ("%CONDA_EXE%\..\..") do (
        if exist "%%~fC\envs\office\conda-meta\history" if exist "%%~fC\envs\office\python.exe" if not exist "%%~fC\envs\office\condabin\conda.bat" (
            call :record_candidate "%%~fC\envs\office"
            if errorlevel 1 goto ambiguous
        )
    )
)
for %%R in ("%USERPROFILE%" "%ProgramData%") do (
    if not "%%~R"=="" for %%D in (miniconda3 anaconda3 miniforge3) do (
        if exist "%%~R\%%D\envs\office\conda-meta\history" if exist "%%~R\%%D\envs\office\python.exe" if not exist "%%~R\%%D\envs\office\condabin\conda.bat" (
            call :record_candidate "%%~R\%%D\envs\office"
            if errorlevel 1 goto ambiguous
        )
    )
)
:validate
if not defined OFFICE_PREFIX goto missing
if not exist "%OFFICE_PREFIX%\conda-meta\history" goto missing
if not exist "%OFFICE_PREFIX%\python.exe" goto missing
if exist "%OFFICE_PREFIX%\condabin\conda.bat" (
    echo Refusing to use a Conda base installation as office. Check OFFICE_PREFIX. 1>&2
    exit /b 2
)
set "ENV_PATHS_INI=%OFFICE_PREFIX%\etc\office-paths.ini"
if exist "%ENV_PATHS_INI%" (
    for /f "usebackq tokens=1,* delims==" %%K in ("%ENV_PATHS_INI%") do (
        if /i "%%K"=="CONDA_EXE" if not defined CONDA_EXE set "CONDA_EXE=%%L"
        if /i "%%K"=="MODELS_DATA_DIR" if not defined MODELS_DATA_DIR set "MODELS_DATA_DIR=%%L"
        if /i "%%K"=="MODELSCOPE_CACHE" if not defined MODELSCOPE_CACHE set "MODELSCOPE_CACHE=%%L"
        if /i "%%K"=="HF_HOME" if not defined HF_HOME set "HF_HOME=%%L"
        if /i "%%K"=="TORCH_HOME" if not defined TORCH_HOME set "TORCH_HOME=%%L"
        if /i "%%K"=="MINERU_TOOLS_CONFIG_JSON" if not defined MINERU_TOOLS_CONFIG_JSON set "MINERU_TOOLS_CONFIG_JSON=%%L"
    )
)
if /i "%~1"=="--where" (
    echo OFFICE_PREFIX="%OFFICE_PREFIX%"
    echo PYTHON="%OFFICE_PREFIX%\python.exe"
    if defined CONDA_EXE if exist "%CONDA_EXE%" echo CONDA_EXE="%CONDA_EXE%"
    if defined CONDA_EXE if not exist "%CONDA_EXE%" echo Invalid CONDA_EXE configuration. 1>&2
    if defined MODELS_DATA_DIR echo MODELS_DATA_DIR="%MODELS_DATA_DIR%"
    if defined MODELSCOPE_CACHE echo MODELSCOPE_CACHE="%MODELSCOPE_CACHE%"
    if defined HF_HOME echo HF_HOME="%HF_HOME%"
    if defined TORCH_HOME echo TORCH_HOME="%TORCH_HOME%"
    if defined MINERU_TOOLS_CONFIG_JSON echo MINERU_TOOLS_CONFIG_JSON="%MINERU_TOOLS_CONFIG_JSON%"
    exit /b 0
)
set "CONDA_PREFIX=%OFFICE_PREFIX%"
set "CONDA_DEFAULT_ENV=office"
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "PYTHONPATH="
set "PYTHONHOME="
set "PATH=%OFFICE_PREFIX%;%OFFICE_PREFIX%\Library\bin;%OFFICE_PREFIX%\Scripts;%OFFICE_PREFIX%\DLLs;%PATH%"
set "NoDefaultCurrentDirectoryInExePath=1"
set "NEED_LOOPBACK_NO_PROXY="
if defined HTTP_PROXY set "NEED_LOOPBACK_NO_PROXY=1"
if defined HTTPS_PROXY set "NEED_LOOPBACK_NO_PROXY=1"
if defined ALL_PROXY set "NEED_LOOPBACK_NO_PROXY=1"
if defined NO_PROXY set "NEED_LOOPBACK_NO_PROXY=1"
if /i "%~n1"=="mineru" set "NEED_LOOPBACK_NO_PROXY=1"
if defined NEED_LOOPBACK_NO_PROXY call :ensure_loopback_no_proxy
set "NEED_LOOPBACK_NO_PROXY="
if /i "%~1"=="conda" if defined CONDA_EXE goto conda
%*
exit /b %ERRORLEVEL%

:ensure_loopback_no_proxy
if not defined NO_PROXY (
    set "NO_PROXY=127.0.0.1,localhost"
    exit /b 0
)
if "%NO_PROXY: =%"=="" (
    set "NO_PROXY=127.0.0.1,localhost"
    exit /b 0
)
if "%NO_PROXY: =%"=="*" exit /b 0
call :append_no_proxy 127.0.0.1
call :append_no_proxy localhost
exit /b 0

:append_no_proxy
set "NP_CHECK=,%NO_PROXY: =%,"
call set "NP_STRIPPED=%%NP_CHECK:,%~1,=%%"
if /i "%NP_STRIPPED%"=="%NP_CHECK%" set "NO_PROXY=%NO_PROXY%,%~1"
set "NP_CHECK="
set "NP_STRIPPED="
exit /b 0

:record_candidate
if not defined OFFICE_PREFIX (
    set "OFFICE_PREFIX=%~1"
    exit /b 0
)
if /i "%OFFICE_PREFIX%"=="%~1" exit /b 0
exit /b 1

:conda
if not exist "%CONDA_EXE%" (
    echo Invalid CONDA_EXE configuration. 1>&2
    exit /b 2
)
for %%P in ("%CONDA_EXE%") do set "CONDA_BIN=%%~dpP"
if not exist "%CONDA_BIN%..\python.exe" goto standalone
"%CONDA_BIN%..\python.exe" -m %*
exit /b %ERRORLEVEL%

:standalone
set "PATH=%CONDA_BIN%;%PATH%"
%*
exit /b %ERRORLEVEL%

:ambiguous
echo Multiple office environments found. Set OFFICE_PREFIX or activate one. 1>&2
exit /b 2

:missing
echo Could not find Conda environment "office" at "%OFFICE_PREFIX%". Run setup_office_runtime.ps1 -Check or set OFFICE_PREFIX. 1>&2
exit /b 2
