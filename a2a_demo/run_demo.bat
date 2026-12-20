@echo off
chcp 65001 >nul
title a2a_demo
cd /d "%~dp0"
set PYTHONUTF8=1
python start_demo.py --evidence-dir evidence/latest
echo.
echo Demo finished. See evidence\latest\result.md and evidence\demo_evidence.png
echo Press any key to close this window.
pause >nul
