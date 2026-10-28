@echo off
chcp 65001 >nul
echo === MoneyMates - Starte Anwendung ===
echo.

if not exist ".venv\Scripts\activate.bat" (
    echo FEHLER: Virtuelles Environment nicht gefunden.
    echo Bitte zuerst setup.bat ausfuehren.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat
echo Die App ist gleich erreichbar unter: http://127.0.0.1:5000
echo Zum Beenden: Strg+C druecken
echo.
python run.py
pause
