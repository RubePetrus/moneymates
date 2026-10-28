# MoneyMates-Prototyp: Integration aller Erweiterungen

Branch: `feature/moneymates-prototype` · Basis: `8bc9d37`

Dieser Branch fasst die vier Feature-Branches in einer lauffähigen Anwendung zusammen:

- `feature/multi-currency`
- `feature/expense-analytics`
- `feature/ai-receipt-scanning`
- `feature/ui-redesign`

Die Anwendung ist als Hochschulprototyp **ohne kostenpflichtige API-Keys** vollständig demonstrierbar.

## Funktionsumfang

| Bereich | Funktionen |
|---|---|
| Grundfunktionen | Registrierung, Login/Logout (POST), Gruppen mit Einladungscode, gleichmäßige und individuelle Aufteilung, Salden, Ausgleichszahlungen, Rückzahlungen |
| Mehrwährung | Abrechnungswährung pro Gruppe; Ausgaben in rund 40 Währungen; Kurs zum Ausgabedatum (Frankfurter/EZB, Demo-Kurse oder manuell), eingefroren gespeichert; korrekte Nachkommastellen (JPY 0, EUR 2, KWD 3) |
| Ausgabenanalyse | Kategorien; Analyse pro Gruppe mit Kennzahlen, Donut-, Balken- und Zeitverlaufsdiagramm; Filter für Zeitraum, Kategorie und Mitglied; Finanzübersicht über alle Gruppen (ohne Addition verschiedener Währungen) |
| Belegerkennung | Upload (JPG/PNG/WebP/HEIC, Metadaten werden entfernt), Erkennung mit Claude oder im Demo-Modus, Prüfseite mit Bearbeiten, Ergänzen und Löschen von Positionen, Zuordnung zu einer oder mehreren Personen, Trinkgeld/Gebühren/Rabatte anteilig, Kategorie, Fremdwährung mit Umrechnung, Übernahme als reguläre Ausgabe, nachvollziehbares Löschen des Bildes |
| Oberfläche | Einheitliches FinTech-Design für alle Seiten (auch Analyse und Belege), Dark Mode, mobile Darstellung, Gruppen-Navigation (Übersicht · Abrechnung · Analyse · Belege) |
| Sicherheit | CSRF-Schutz für alle Formulare, Logout nur per POST, `SECRET_KEY` aus der Umgebung, Zugriffsschutz für Gruppen und Belegbilder, Upload-Validierung |

## Demo-Modus (ohne API-Key)

- **Belegerkennung:** Ohne `ANTHROPIC_API_KEY` läuft die App automatisch im Demo-Modus (`RECEIPT_PROVIDER=auto`).
  - Unter „Belege“ stehen drei **Demo-Belege** bereit: Restaurant in EUR, Restaurant in Bangkok in THB, Supermarkt in Tokio in JPY. Sie lassen sich mit einem Klick verarbeiten oder als Bild herunterladen und hochladen.
  - Für diese Belege sind die Erkennungsergebnisse hinterlegt. Sie werden **ausdrücklich als „Simulierte Erkennung (Demo-Modus)“ gekennzeichnet**.
  - Andere Fotos werden **nicht** analysiert und erhalten keine erfundenen Werte. Die Positionen werden dann manuell erfasst.
  - Erkannt wird ein Demo-Beleg nur über die Prüfsumme des bereinigten Bildes.
- **Wechselkurse:**
  - Standard ist die Frankfurter-API (kostenlos, ohne Key).
  - Für Präsentationen ohne Internet gibt es `FX_PROVIDER=demo`: feste Beispielkurse, gespeichert mit der Quelle `demo` und in der Oberfläche als **„Demo-Kurs“** gekennzeichnet.
  - Bei einem Ausfall der API kann jederzeit ein Kurs manuell eingegeben werden.
  - Gespeicherte Umrechnungen ändern sich nie.
- **Demo-Daten:**
  - `flask seed-demo` legt 4 Benutzer (anna, ben, clara, deniz; Passwort `demo1234`) und 3 Gruppen an: Thailand-Reise (EUR mit THB-Ausgaben), WG Küche (EUR), Tokio-Trip (JPY).
  - Das Kommando schreibt **nur in eine leere Datenbank** und bricht sonst ab.
  - `start-demo.bat` verwendet dafür eine eigene Datenbank (`instance/moneymates-demo.db`).

## Behobene Integrationsprobleme

| Problem | Lösung |
|---|---|
| Merge-Konflikte in `app/__init__.py`, `requirements.txt`, `.env.example`, `app/models.py` | Beide Seiten übernommen (alle Blueprints, Abhängigkeiten, Modelle, Konfigurationsabschnitte) |
| Konflikt in `app/routes/expenses.py` (Währung + Kategorie in `add()`) | Kombiniert: Kategorie wird geprüft und gespeichert, Betrag währungsgerecht umgerechnet |
| Konflikte in 6 Templates (Feature-Branches vs. Redesign) | Redesign-Version übernommen; sie enthält bereits alle Feature-Elemente (Währung, Kategorie, Analyse/Belege-Navigation) |
| **Beleg + Mehrwährung:** Fremdwährungsbelege wurden blockiert | Belegwährung wird erkannt bzw. ausgewählt; Beträge mit den Nachkommastellen dieser Währung; Umrechnung zum Belegdatum (automatisch oder mit manuellem Kurs); Originalbetrag und Kurs werden gespeichert; die Anteile werden exakt auf den umgerechneten Betrag verteilt (Summe = Gesamtbetrag) |
| **Beleg + Analytics:** keine Kategorie | Kategorieauswahl auf der Prüfseite (inkl. Entwurf); Demo-Belege schlagen eine passende Kategorie vor; Spalte `receipt.category` mit Migration |
| **Analytics + Mehrwährung** | Geprüft und getestet: Formatierung und Diagrammachsen in der Gruppenwährung, Yen ohne Nachkommastellen, keine Addition über Gruppen hinweg, Rückzahlungen nicht als Ausgaben |
| **Redesign + Feature-Seiten** | Analyse, Finanzübersicht, Belegliste und Prüfseite im neuen Design mit Gruppen-Kopf; Diagrammfarben im Dark Mode, Diagramme werden beim Theme-Wechsel neu gezeichnet; ein Barrierefreiheitsfehler (`aria-label` an Icon) behoben |
| „Als bezahlt eintragen“ nur für EUR | Betrag wird für jede Gruppenwährung mit den richtigen Nachkommastellen vorbelegt (z. B. `1000` für JPY) |
| `money`-Filter mit unbekannter Währung lieferte „1999 “ | Fehlende oder ungültige Währung wird als EUR formatiert; neuer Filter `amount_input` für Eingabefelder |
| Donutdiagramm mit nur einer Kategorie zeigte eine Lücke | Ohne Trennlinie bei nur einem Segment |
| Mock-Anbieter lieferte für jedes Bild dieselben Daten | Durch den Demo-Modus ersetzt, der nur die mitgelieferten Demo-Belege „erkennt“ (`mock` bleibt als Alias) |

## Datenbank und Migration

`flask upgrade-db` (oder der Start über `run.py`/`start.bat`) ergänzt idempotent und mit vorheriger Sicherung:

- Spalte `group.currency` (bestehende Gruppen: EUR)
- Spalten `expense.original_currency`, `original_amount_minor`, `exchange_rate`, `rate_date`, `rate_source`, `rate_fetched_at`
- Spalte `expense.category` (bestehende Ausgaben: Sonstiges)
- Tabellen `exchange_rate`, `receipt` (inkl. `category`), `receipt_item`, `receipt_item_assignment`

Getestet mit einer **befüllten Datenbank im ursprünglichen Schema**: Sicherung angelegt, alle Daten erhalten, Salden unverändert, zweiter Lauf ohne Änderungen, alle Seiten aufrufbar.

## Tests

| Testdatei | Tests |
|---|---|
| `test_regression.py` (Grundfunktionen) | 17 |
| `test_upgrades.py` (Migration, Konfiguration) | 7 |
| `test_currency.py` | 40 |
| `test_analytics.py` | 16 |
| `test_receipts.py` | 61 |
| `test_ui.py` | 19 |
| `test_integration.py` (Gesamtablauf, JPY, Demo-Daten, Migration, CSRF) | 9 |
| **Summe** | **169 erfolgreich, 0 fehlgeschlagen, 2 übersprungen** |

Die 2 übersprungenen Tests (`test_currency_live.py`) rufen die echte Frankfurter-API auf und laufen nur mit `MONEYMATES_LIVE_TESTS=1`. Separat ausgeführt waren sie erfolgreich.

**Kombinierter Gesamttest** (`test_complete_flow_demo_receipt_in_foreign_currency`):

1. Registrierung, Gruppe in EUR, Beitritt per Code.
2. Demo-Beleg „Baan Thai“: 770,00 THB, Kurs 0,025, ergibt 19,25 €.
3. Zuordnung der Positionen; die Servicegebühr wird anteilig verteilt: 7,43 / 8,52 / 3,30 €.
4. Salden aktualisiert; Analyse zeigt die Ausgabe unter „Restaurants“.
5. Rückzahlung von 8,52 €; danach bleibt eine Ausgleichszahlung von 3,30 €.

**Browserprüfung (Playwright + axe-core, lokal, Demo-Modus, offline):**

- Durchgeklickter Demo-Ablauf (THB-Beleg, Zuordnung, Übernahme, Analyse, Dark Mode).
- 15 Seiten jeweils in hell/dunkel × Desktop/Mobil.
- 36 interne Links geprüft, keiner defekt.
- Kein horizontaler Überlauf, keine JS-Fehler, **keine WCAG-2-A/AA-Verstöße**.

## Bekannte Einschränkungen

- Die echte KI-Erkennung mit Claude ist implementiert, aber **ohne API-Key nicht live getestet**.
- Demo-Kurse sind feste Beispielwerte und keine Marktkurse (gekennzeichnet).
- Ausgaben können wie im Original weder bearbeitet noch gelöscht werden.
- Chart.js, Bootstrap und die Icons werden per CDN geladen. Ohne Internet bleiben alle Werte in Tabellen sichtbar, das Layout ist aber eingeschränkt.
- Browser-Tests nur mit Chromium (keine echten Mobilgeräte/Safari, kein Screenreader-Test).
