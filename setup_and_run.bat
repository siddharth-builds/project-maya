@echo off
title Project Maya - Telegram Screening Userbot
echo ============================================
echo   Project Maya - Lightweight Windows Setup
echo ============================================

if not exist "venv" (
    echo [1/3] Creating Python virtual environment...
    python -m venv venv
)

echo [2/3] Installing minimal dependencies...
call venv\Scripts\activate
pip install -q -r requirements.txt

if not exist ".env" (
    copy .env.example .env >nul
    echo.
    echo [!] Created .env from .env.example.
    echo [!] Please fill in TELEGRAM_API_ID, TELEGRAM_API_HASH, and OPENROUTER_API_KEY in .env, then run this file again.
    pause
    exit /b
)

echo [3/3] Starting Project Maya userbot...
python main.py
pause