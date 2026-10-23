@echo off
rem Assembly Studio command line (Windows). Run asm with no arguments for help.
setlocal
set "DIR=%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul || (
  echo uv is not installed yet. Run: powershell -ExecutionPolicy Bypass -File setup\install-windows.ps1
  exit /b 1
)
if "%~1"=="" (
  uv run --quiet --project "%DIR%." python "%DIR%pipeline\cli.py" --help
) else (
  uv run --quiet --project "%DIR%." python "%DIR%pipeline\cli.py" %*
)
