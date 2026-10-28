@echo off
echo === MoneyMates - Einrichtung ===
echo.

if not exist ".venv" (
    echo Erstelle virtuelles Environment .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo FEHLER: Python wurde nicht gefunden.
        echo Bitte Python 3.10+ installieren und sicherstellen, dass es im PATH ist.
        pause
        exit /b 1
    )
    echo Virtuelles Environment erstellt.
) else (
    echo Virtuelles Environment bereits vorhanden.
)

echo.
echo Aktiviere .venv und installiere Abhaengigkeiten ...
call .venv\Scripts\activate.bat
pip install -r requirements.txt

echo.
echo Einrichtung abgeschlossen!
echo Starte die App jetzt mit: start.bat
echo Praesentation mit Beispieldaten (ohne API-Keys, offline): start-demo.bat
pause
