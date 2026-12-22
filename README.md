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

## Cloudflare Free über GitHub

1. Im [Cloudflare-Dashboard](https://dash.cloudflare.com/) unter **Workers & Pages** eine Anwendung erstellen, **Worker** wählen und das GitHub-Repository `RubePetrus/moneymates` verbinden.
2. Die folgenden Werte übernehmen und **Deploy** wählen.

| Feld | Wert |
|---|---|
| Worker-Name | `moneymates` |
| Produktionsbranch | `main` |
| Stammverzeichnis | Repository-Stamm, Standard belassen |
| Build-Befehl | leer lassen |
| Deploy-Befehl | `npx wrangler deploy` |

Wrangler startet den Build über `wrangler.jsonc`. Bei jedem Push auf GitHub `main` baut und veröffentlicht [Workers Builds](https://developers.cloudflare.com/workers/ci-cd/builds/configuration/) die App erneut. Das Frontend wird über denselben Worker und dessen statische Assets ausgeliefert. Ein separates Pages-Projekt entfällt.

3. Die angezeigte HTTPS-Adresse unter `workers.dev` öffnen und ein Konto registrieren. Die Cloud-Datenbank startet leer. Lokale Daten, Belege und Demo-Konten werden nicht hochgeladen.

**Einrichtung und Grenzen**

- Das [SQLite-basierte Durable Object](https://developers.cloudflare.com/durable-objects/platform/limits/) wird beim Deployment automatisch angelegt. Beim ersten Zugriff erzeugt es den Sitzungsschlüssel und initialisiert die Datenbank. Es sind keine IDs, Secrets oder weiteren Dienste erforderlich.
- Ein einzelnes Objekt verarbeitet die dynamischen Anfragen nacheinander. SQLAlchemy arbeitet im Speicher. Änderungen werden vor der Antwort zusammen mit den Belegbildern atomar im Objekt gesichert. Nach einem Neustart wird der letzte gespeicherte Stand geladen. Für den Hochschulprototyp ist die Datenbank auf 1.536 SQLite-Seiten (ca. 6 MiB) begrenzt. Belegbilder werden getrennt gespeichert. Die [Quoten des Free-Tarifs](https://developers.cloudflare.com/durable-objects/platform/pricing/) gelten zusätzlich.
- Der Worker nimmt JPG, PNG und WebP bis 2 MiB und 2,5 Megapixel an. Moderne Browser verkleinern größere Fotos vor dem Upload. Die automatische Erkennung nutzt zunächst nur die mitgelieferten Demo-Belege. Eigene Belege lassen sich manuell erfassen.
- Optional aktiviert das Worker-Secret `ANTHROPIC_API_KEY` die kostenpflichtige Claude-Erkennung. Dann werden Belegbilder an Anthropic übertragen. Das Modell lässt sich mit `RECEIPT_AI_MODEL` wählen. Den Schlüssel ausschließlich als Laufzeit-Secret hinterlegen.

**Cloudflare lokal testen** mit Node.js 24 und [uv](https://docs.astral.sh/uv/)

```sh
npm ci
npm run check
npm run dev
```

`npm run check` prüft das Deployment ohne Veröffentlichung. In einem zweiten Terminal testet `npm run test:worker` die App unter `http://127.0.0.1:8793` mit einem neuen lokalen Konto. Nach einem Neustart von `npm run dev` prüft `npm run test:worker -- --resume` die gespeicherte Sitzung, die Ausgabe und das Belegbild.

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

Für den lokalen Flask-Start `local.env.template` nach `.env` kopieren. Auf Cloudflare erzeugt der Worker den `SECRET_KEY` selbst. **Für den Prototyp ist kein API-Key erforderlich.**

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
