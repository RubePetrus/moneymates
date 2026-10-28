# MoneyMates

Webanwendung zur Verwaltung und Abrechnung gemeinsamer Ausgaben in Gruppen (Hochschulprototyp).
Flask · SQLite · Bootstrap 5 · Chart.js

**Funktionen:**
- Gruppen mit Einladungscode
- gleichmäßige und individuelle Aufteilung, Salden und Ausgleichszahlungen
- Mehrwährung mit historischen Wechselkursen
- Ausgabenanalyse mit Diagrammen
- Belegerkennung (Claude-KI oder Demo-Modus)
- modernes Design mit Dark Mode

## Start unter Windows

Voraussetzung: Python 3.10 oder neuer im `PATH`.

1. **Einrichten** (einmalig): `setup.bat` doppelklicken. Das legt `.venv` an und installiert die Abhängigkeiten.
2. **Starten:**
   - `start-demo.bat`: Präsentation mit Beispieldaten, komplett offline und ohne API-Keys. Anmeldung: `anna`, `ben`, `clara` oder `deniz`, Passwort `demo1234`.
   - `start.bat`: normale Nutzung mit eigener Datenbank (`instance/moneymates.db`).
3. Im Browser **http://127.0.0.1:5000** öffnen.

Datenbank-Updates laufen beim Start automatisch (mit Sicherungskopie). Manuell: `flask upgrade-db`.
Die Demo setzt du zurück, indem du `instance\moneymates-demo.db` löschst und neu startest.

## Konfiguration (optional)

`.env.example` nach `.env` kopieren. **Für den Prototyp ist kein API-Key erforderlich.**

| Variable | Zweck |
|---|---|
| `SECRET_KEY` | Sitzungsschlüssel; in Produktion (`MONEYMATES_ENV=production`) Pflicht |
| `RECEIPT_PROVIDER` | `auto` (Standard: Claude mit Key, sonst Demo-Modus), `demo`, `claude`, `none` |
| `ANTHROPIC_API_KEY` | Optional für die echte KI-Belegerkennung – niemals committen |
| `FX_PROVIDER` | `frankfurter` (Standard, online, ohne Key) oder `demo` (feste, gekennzeichnete Demo-Kurse) |

## Tests

```
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

Optionale Browser-Tests benötigen `requirements-browser.txt` und `python -m playwright install chromium`.

## Dokumentation

- [Integration und Demo-Modus](docs/features/prototype.md)
- [Mehrwährung](docs/features/multi-currency.md) · [Ausgabenanalyse](docs/features/expense-analytics.md) · [Belegerkennung](docs/features/ai-receipt-scanning.md) · [UI-Redesign](docs/features/ui-redesign.md)
- [Projektdokumentation](docs/DOKUMENTATION.md)
