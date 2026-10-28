# KI-gestützte Belegerkennung

Branch: `feature/ai-receipt-scanning` · Basis: `8bc9d37`

> **Status der Live-Integration: UNGETESTET.** Der Claude-Adapter ist vollständig implementiert und mit einem nachgebildeten SDK-Client getestet (Request-Aufbau, Antwortverarbeitung, Fehlerfälle). Ein echter API-Aufruf wurde **nicht** durchgeführt, weil kein API-Key bereitgestellt wurde. Sobald `ANTHROPIC_API_KEY` in der `.env` gesetzt ist, wird die Live-Erkennung ohne weitere Programmierung verwendet. Bitte danach einen echten Testbeleg prüfen (siehe „Live-Test“).

## Funktionen

1. **Upload:** Der Button „Beleg scannen“ auf der Gruppenseite führt zu `/groups/<id>/receipts`.
   - Formate: JPG, PNG, WebP, HEIC/HEIF (iPhone). Auf Smartphones öffnet sich direkt die Kamera.
   - Geprüft werden Dateigröße (Standard 10 MB) und der **tatsächliche Bildinhalt**, nicht die Dateiendung. Dekompressionsbomben werden abgewiesen.
   - Das Bild wird neu als JPEG kodiert. Dabei werden **alle Metadaten entfernt (EXIF inkl. GPS-Standort)**, die Ausrichtung wird korrigiert und die lange Kante auf maximal 2400 px begrenzt.
   - Gespeichert wird unter einem zufälligen Dateinamen in `instance/receipts/` (nicht in `/static`, nicht öffentlich erreichbar). Abrufbar ist das Bild nur über eine Route mit Mitgliedschaftsprüfung (`Cache-Control: private, no-store`, `nosniff`).
2. **Automatische Erkennung:** Erkannt werden Händler, Datum, Währung, Gesamtbetrag sowie die Positionen mit Bezeichnung, Menge, Einzelpreis, Positionssumme und Art (Artikel, Trinkgeld, Gebühr, zusätzliche Steuer, Rabatt).
   - Unsichere Werte werden markiert. Fehlende Beträge bleiben leer und werden **nicht geschätzt**. Einzige Ausnahme: Menge × Einzelpreis, wenn beides lesbar ist; auch das wird als unsicher markiert.
   - Unleserliche Bilder oder Bilder, die kein Beleg sind, werden als „nicht lesbar“ gemeldet.
3. **Prüfung und Korrektur:** Die Prüfseite zeigt das Bild neben einer editierbaren Tabelle.
   - Positionen lassen sich korrigieren, hinzufügen und entfernen.
   - Jede Position kann einer oder **mehreren Personen** zugeordnet werden (Button „alle“).
   - Es gibt eine Live-Summe, einen Vergleich mit dem Gesamtbetrag laut Beleg und eine Live-Vorschau der Anteile.
   - „Entwurf speichern“ sichert den Stand inklusive Zuordnungen.
   - „Erneut erkennen“ und „Verwerfen“ stehen zur Verfügung.
4. **Kostenberechnung:**
   - **Artikel** werden gleichmäßig auf die zugeordneten Personen verteilt; der Rest-Cent geht an die kleinste User-ID, wie bei der bestehenden gleichmäßigen Aufteilung.
   - **Trinkgeld, Gebühren, zusätzliche Steuern und Rabatte** ohne Zuordnung werden **anteilig zum Artikelanteil** jeder Person verteilt (Largest-Remainder); mit Zuordnung gleichmäßig auf die gewählten Personen.
   - Die in DE/EU in den Preisen **enthaltene MwSt.** wird nicht erneut addiert; das Modell ist angewiesen, dafür keine Steuerposition anzulegen.
   - Die Summe der Anteile entspricht immer exakt dem Gesamtbetrag.

   *Beispiel:* Pizza 12,00 € (A), Pasta 15,00 € (B), Getränke 8,00 € (A+B) ergibt A = 16,00 € und B = 19,00 €. Mit 3,50 € Trinkgeld ohne Zuordnung: A = 17,60 €, B = 20,90 €.
5. **Übernahme:** Eine bestätigte Prüfung erzeugt eine **reguläre Ausgabe** (`split_type='custom'`, `ExpenseParticipant` je Person). Saldenberechnung, Ausgleichszahlungen und Ausgabenliste berücksichtigen sie ohne Sonderbehandlung.
   - **Summenvalidierung:** Weicht die Summe vom Gesamtbetrag laut Beleg ab, wird nur nach ausdrücklicher Bestätigung übernommen.
   - Ein Beleg kann nur einmal übernommen werden.
6. **Datenschutz und Löschung:**
   - Die Option „Originalbild nach der Übernahme löschen“ ist standardmäßig aktiv.
   - Das Bild kann jederzeit gelöscht werden: von der Person, die es hochgeladen hat, oder von der Person, die die Gruppe erstellt hat. Gespeichert wird, **wer es wann gelöscht hat**.
   - Ein nicht übernommener Beleg kann vollständig verworfen werden (Datensatz und Bild).
   - Vor dem Upload weist ein Hinweis darauf hin, dass das Bild an Anthropic übermittelt wird.

## Technische Umsetzung

| Datei | Inhalt |
|---|---|
| `app/models.py` | Neue Modelle `Receipt`, `ReceiptItem`, `ReceiptItemAssignment`; die bestehenden Tabellen bleiben unverändert (Verknüpfung über `Receipt.expense_id`) |
| `app/receipts/extraction.py` | Schnittstelle `ReceiptExtractor`, Datenklassen, JSON-Schema der strukturierten Ausgabe |
| `app/receipts/providers/claude.py` | Claude-Adapter (offizielles `anthropic`-SDK, Bild als Base64, `output_config.format` = JSON-Schema, serverseitiges Ausweichmodell bei Ablehnung) |
| `app/receipts/demo.py` | Demo-Modus (Prototyp): simulierte, gekennzeichnete Ergebnisse nur für die mitgelieferten Demo-Belege; ersetzt den früheren Mock-Anbieter |
| `app/receipts/providers/__init__.py` | Anbieterauswahl über `RECEIPT_PROVIDER`; neue Anbieter werden hier registriert |
| `app/receipts/images.py` | Bildprüfung, Metadatenentfernung, geschützte Speicherung |
| `app/receipts/parsing.py` | Beträge/Datum/Währung prüfen, nichts erfinden |
| `app/receipts/allocation.py` | Aufteilung auf Personen (exakt, centgenau) |
| `app/receipts/service.py` | Ablauf: Upload, Erkennung, Entwurf, Übernahme, Löschen |
| `app/routes/receipts.py` | Blueprint `receipts` (Upload/Liste, Prüfung, Übernahme, Wiederholen, Bild anzeigen/löschen, Verwerfen) |
| `app/templates/receipts/*.html` | Upload- und Prüfseite |
| `app/upgrades/receipts.py` | Nur neue Tabellen, kein Eingriff in bestehende |

**Modell:** standardmäßig `claude-opus-5-5`, per `RECEIPT_AI_MODEL` änderbar. Thinking bleibt adaptiv (Standard), `effort` ist explizit auf `medium` gesetzt.

**Ausweichmodell:** Bei einer Ablehnung durch Sicherheitsfilter wechselt die API serverseitig auf ein Ausweichmodell (`fallbacks="default"`, Beta `server-side-fallback-2026-07-01`). Abschaltbar mit `RECEIPT_AI_FALLBACKS=off`.

**Anbieterwechsel:** Eine neue Klasse mit `extract(image_bytes, media_type) -> ExtractedReceipt` implementieren und in `providers/__init__.py` registrieren. Der übrige Ablauf bleibt unverändert.

**CSRF-Vorbereitung:** Alle neuen Formulare enthalten ein CSRF-Token, sobald `csrf_token()` verfügbar ist (Flask-WTF, im Branch `feature/ui-redesign`).

## Konfiguration (`.env`)

| Variable | Standard | Bedeutung |
|---|---|---|
| `ANTHROPIC_API_KEY` | – | API-Key der Claude API (**nie committen**) |
| `RECEIPT_PROVIDER` | `auto` | `auto` (Claude, wenn ein Key gesetzt ist, sonst Demo-Modus), `claude`, `demo` (Alias `mock`), `none` |
| `RECEIPT_AI_MODEL` | `claude-opus-5-5` | Modell |
| `RECEIPT_AI_TIMEOUT_SECONDS` | `90` | Timeout pro Anfrage (das SDK wiederholt bis zu 2-mal) |
| `RECEIPT_AI_FALLBACKS` | `on` | Serverseitiges Ausweichmodell bei Ablehnung |
| `RECEIPT_MAX_UPLOAD_MB` | `10` | Maximale Dateigröße |
| `RECEIPT_UPLOAD_DIR` | `instance/receipts` | Speicherort der Bilder |

**Neue Abhängigkeiten:** `anthropic>=2.3`, `Pillow>=11.0`, `pillow-heif>=1.0` (danach `pip install -r requirements.txt`). Ohne `pillow-heif` funktioniert alles außer HEIC.

**Datenbank:** `flask upgrade-db` legt die drei neuen Tabellen an (mit vorheriger Sicherung).

**Kosten:** Jede Erkennung ist ein kostenpflichtiger API-Aufruf (Bild plus strukturierte Antwort). Ohne Key entstehen keine Kosten; dann werden die Positionen manuell erfasst.

## Teststatus

> Stand auf `feature/ai-receipt-scanning`. Den aktuellen Gesamtstand des Prototyps beschreibt [prototype.md](prototype.md).

- `tests/test_receipts.py`: 56 Tests, alle erfolgreich. Abgedeckt sind:
  - Aufteilung (Beispiel, Trinkgeld, Rabatt, Rundung, Fehler)
  - Parsing (keine erfundenen Werte)
  - Anbieterauswahl
  - Claude-Adapter mit nachgebildetem SDK-Client: Request-Aufbau inkl. Schema und Fallback, Antwortverarbeitung, Ablehnung, abgeschnittene Antwort, ungültiges JSON, Verbindungs-, Auth-, Rate-Limit-, 400- und 500-Fehler
  - Mock-Anbieter
  - Upload: JPG mit GPS-EXIF (danach metadatenfrei), PNG, WebP, HEIC; ungültige Formate (Text, GIF, PDF, leer); Größenlimit
  - Ablauf: erfolgreiche Erkennung, unleserlicher Beleg, API-Fehler und erneuter Versuch, Korrekturen (geändert, ergänzt, entfernt), Mehrfachzuordnung, Summenvalidierung, Pflichtfelder, Entwurf, Fremdwährung
  - Zugriffsschutz: fremde Nutzer, fremde Gruppe, nicht angemeldet
  - Bild-Header, Löschrechte, Verwerfen, doppelte Übernahme
  - Migration einer befüllten Altdatenbank
- Gemeinsame Regressions- und Upgrade-Tests: alle erfolgreich (insgesamt 80 Tests).
- **Browser-E2E (Playwright, lokal, Mock-Anbieter):** Upload, Zuordnung per Klick, neue Zeile (Trinkgeld), Live-Vorschau gleich dem Serverergebnis (17,60 / 20,90), Übernahme, Tastaturfokus auf den Zuordnungs-Buttons; Desktop und Mobil ohne horizontalen Überlauf und ohne JS-Fehler.
- **Nicht getestet:** echter Claude-API-Aufruf (kein Key) und echte Erkennungsqualität.

### Live-Test (nach dem Hinterlegen des Keys)

1. In `.env` `ANTHROPIC_API_KEY=...` setzen und die App neu starten.
2. Auf der Upload-Seite muss der Hinweis „wird an Claude (Anthropic API) übermittelt“ erscheinen.
3. Einen echten Kassenbon hochladen und Positionen, Summe, Datum sowie die Markierung unsicherer Werte prüfen.
4. Ein unscharfes Foto und ein Nicht-Beleg-Foto hochladen: Beide müssen als „nicht lesbar“ erscheinen, ohne erfundene Positionen.

## Integration im Prototyp

Die zuvor hier aufgeführten Integrationsschritte sind im Branch `feature/moneymates-prototype` umgesetzt. Details: [prototype.md](prototype.md).
