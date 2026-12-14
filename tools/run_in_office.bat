@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" (
    echo Usage: tools\run_in_office.bat --where ^| python tools\check_env.py
    exit /b 2
)
if not defined OFFICE_PREFIX if /i "%CONDA_DEFAULT_ENV%"=="office" set "OFFICE_PREFIX=%CONDA_PREFIX%"
if exist "%~dp0..\envs\office.local.ini" (
    for /f "usebackq tokens=1,* delims==" %%K in ("%~dp0..\envs\office.local.ini") do (
        if /i "%%K"=="OFFICE_PREFIX" if not defined OFFICE_PREFIX set "OFFICE_PREFIX=%%L"
        if /i "%%K"=="CONDA_EXE" if not defined CONDA_EXE set "CONDA_EXE=%%L"
    )
)
if defined OFFICE_PREFIX goto validate
if exist "%USERPROFILE%\.conda\environments.txt" (
    for /f "usebackq delims=" %%P in ("%USERPROFILE%\.conda\environments.txt") do (
        if /i "%%~nxP"=="office" if exist "%%P\conda-meta\history" if exist "%%P\python.exe" (
            if defined OFFICE_PREFIX goto ambiguous
            set "OFFICE_PREFIX=%%P"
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
if /i "%~1"=="--where" (
    echo OFFICE_PREFIX="%OFFICE_PREFIX%"
    echo PYTHON="%OFFICE_PREFIX%\python.exe"
    if defined CONDA_EXE if exist "%CONDA_EXE%" echo CONDA_EXE="%CONDA_EXE%"
    if defined CONDA_EXE if not exist "%CONDA_EXE%" echo Invalid CONDA_EXE configuration. 1>&2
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
if /i "%~1"=="conda" if defined CONDA_EXE goto conda
%*
exit /b %ERRORLEVEL%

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
echo Could not find office at "%OFFICE_PREFIX%". Set OFFICE_PREFIX or activate office. 1>&2
exit /b 2
