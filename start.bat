@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
  python tools\mock_server.py --host 0.0.0.0 --port 30101 %*
) else (
  py -3 tools\mock_server.py --host 0.0.0.0 --port 30101 %*
)
