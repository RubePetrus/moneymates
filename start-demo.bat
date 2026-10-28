@echo off
chcp 65001 >nul
echo === MoneyMates - Demo-Modus fuer Praesentationen ===
echo.

if not exist ".venv\Scripts\activate.bat" (
    echo FEHLER: Virtuelles Environment nicht gefunden.
    echo Bitte zuerst setup.bat ausfuehren.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat

rem Eigene Demo-Datenbank (instance\moneymates-demo.db) - die normale Datenbank bleibt unberuehrt.
set DATABASE_URL=sqlite:///moneymates-demo.db
rem Simulierte Belegerkennung fuer die mitgelieferten Demo-Belege und feste Demo-Wechselkurse (offline).
set RECEIPT_PROVIDER=demo
set FX_PROVIDER=demo

if not exist "instance\moneymates-demo.db" (
    echo Lege Demo-Datenbank mit Beispieldaten an ...
    python -m flask --app run seed-demo
    if errorlevel 1 (
        pause
        exit /b 1
    )
)

echo.
echo Demo-Zugaenge: anna, ben, clara, deniz  -  Passwort: demo1234
echo Die App ist gleich erreichbar unter: http://127.0.0.1:5000
echo Zum Beenden: Strg+C druecken
echo Demo zuruecksetzen: instance\moneymates-demo.db loeschen und neu starten.
echo.
python run.py
pause
