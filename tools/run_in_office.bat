@echo off
call "%~dp0..\.agents\skills\office-doc-processor\scripts\run_in_office.bat" %*
exit /b %ERRORLEVEL%
