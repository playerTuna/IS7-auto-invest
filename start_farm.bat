@echo off
title Arknights IS7 (BlackFlow) Originium Ingot Auto-Farmer
echo ============================================================
echo   Arknights IS7 (BlackFlow) - Auto Farm Originium Ingots
echo   Mode: Infinite Loop (Special Squad + E2 Mechanist Engine)
echo   Press Ctrl+C to stop safely at any time.
echo ============================================================
echo.

wsl.exe -d Ubuntu --cd "/mnt/f/Arknights external tool/is7-farm" -- .venv/bin/python main.py --run %*

echo.
echo [IS7 Farmer exited]
pause
