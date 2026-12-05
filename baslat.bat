@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Vetelsan Isletme Yonetimi
if not exist ".venv\Scripts\python.exe" (
  echo Sanal ortam bulunamadi, kuruluyor...
  python -m venv .venv || goto :hata
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :hata
)
echo Uygulama baslatiliyor... Tarayicida http://127.0.0.1:8765 acilacak.
echo Kapatmak icin bu pencereyi kapatin.
".venv\Scripts\python.exe" -m app.main
goto :eof
:hata
echo Kurulum sirasinda hata olustu.
pause
