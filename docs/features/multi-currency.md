# Mehrwährungsunterstützung

Branch: `feature/multi-currency` · Basis: `8bc9d37`

## Funktionen

- **Abrechnungswährung pro Gruppe:** Sie wird beim Erstellen gewählt (Standard EUR). Ändern kann sie nur die Person, die die Gruppe erstellt hat, und nur solange es weder Ausgaben noch Begleichungen gibt.
- **Ausgaben in Fremdwährung:** Im Formular „Ausgabe eintragen“ wird die Währung neben dem Betrag gewählt. Bei einer Fremdwährung erscheint eine Kursvorschau („1 THB = 0.0256062 EUR · Kurs vom 15.03.2024 · EZB-Referenzkurs“) mit dem umgerechneten Betrag.
- **Kurs zum Ausgabedatum:** Der Kurs wird beim Speichern einmalig ermittelt und **eingefroren** an der Ausgabe gespeichert: Kurs, Kursdatum, Quelle und Abrufzeitpunkt. Spätere Kursänderungen verändern bestehende Ausgaben nicht.
- **Manueller Kurs:** Wenn die API ausfällt oder die Währung nicht von der EZB veröffentlicht wird (z. B. AED, VND, KWD), lässt sich ein Kurs von Hand eingeben. Er wird mit der Quelle `manual` gespeichert.
- **Nachvollziehbarkeit:** In der Ausgabenliste stehen bei umgerechneten Ausgaben Originalbetrag, Kurs, Kursdatum und gegebenenfalls „manuell“.
- **Begleichungen:** ausschließlich in der Gruppenwährung.
- **Nachkommastellen je Währung:** Jede Währung wird in ihrer kleinsten Einheit gespeichert: EUR mit 2 Stellen, JPY/KRW/ISK/VND/CLP mit 0, BHD/JOD/KWD/OMR/TND mit 3. Eingabefelder und Anzeige passen sich daran an.

## Technische Umsetzung

| Bereich | Umsetzung |
|---|---|
| Datenmodell | `Group.currency`; an `Expense`: `original_currency`, `original_amount_minor`, `exchange_rate` (Decimal als Text), `rate_date`, `rate_source`, `rate_fetched_at`; neue Tabelle `exchange_rate` (Kurs-Cache) |
| Semantik | `Expense.amount_cents` und `ExpenseParticipant.share_cents` sind **immer** Beträge in der kleinsten Einheit der Gruppenwährung. `calculate_balances`/`calculate_settlements` sind deshalb **unverändert**. |
| Arithmetik | `app/currency/money.py`: `parse_minor`, `to_minor`, `from_minor`, `convert_minor` (`Decimal`, `ROUND_HALF_UP`), `allocate` (Largest-Remainder) |
| Währungen | `app/currency/codes.py`: Tabelle mit Exponenten; erweiterbar durch einen zusätzlichen Eintrag |
| Kursanbieter | `app/currency/rates.py`: Interface `RateProvider`, Implementierung `FrankfurterProvider` (nur Standardbibliothek `urllib`) |
| Service | `app/currency/service.py`: `get_exchange_rate`, `convert_for_group`, `apply_conversion` |
| Routen | `app/routes/currency.py`: `GET /groups/<id>/exchange-rate` (JSON-Vorschau), `POST /groups/<id>/currency`; Jinja-Filter `money` und `fx_rate` |
| Migration | `app/upgrades/currency.py` (wird von `flask upgrade-db` bzw. beim Start über `run.py` ausgeführt) |

### Rundung

- **Umrechnung:** Originalbetrag × Kurs, danach kaufmännisch gerundet auf die kleinste Einheit der Gruppenwährung.
- **Gleichmäßige Aufteilung:** wie bisher auf den umgerechneten Betrag; der Rest geht an die kleinste User-ID.
- **Individuelle Aufteilung:** Die Beträge werden in der Originalwährung eingegeben und geprüft (Summe = Gesamtbetrag). Danach werden sie per Largest-Remainder proportional auf den umgerechneten Betrag verteilt. Die Summe der Anteile ist dadurch **immer exakt** gleich dem Ausgabenbetrag. Ohne Umrechnung entspricht das Ergebnis exakt den Eingaben (bisheriges Verhalten).
- **Kreuzkurse:** Kurse werden bei Frankfurter immer mit Basis EUR abgefragt; der Kreuzkurs wird mit `Decimal` (16 signifikante Stellen) selbst berechnet.

### Kurs-Cache und Ausfälle

- Kurse für **vergangene** Tage sind endgültig und werden in `exchange_rate` gespeichert. Bei einem späteren API-Ausfall wird dieser Cache verwendet.
- Kurse für den heutigen Tag oder spätere Daten (Endpoint `latest`) werden nicht gecacht, weil die EZB sie im Tagesverlauf veröffentlicht.
- An Wochenenden und Feiertagen liefert die API den letzten veröffentlichten Kurs. Gespeichert wird dessen tatsächliches Datum (`rate_date`).
- Ist die API nicht erreichbar und der Cache leer, wird die Ausgabe nicht gespeichert. Es erscheint eine Meldung mit der Aufforderung, den Kurs manuell einzugeben.

### Rückwärtskompatibilität

Bestehende Gruppen erhalten durch die Migration `currency = 'EUR'`. Bestehende Ausgaben behalten leere Kursfelder; das bedeutet „in der Gruppenwährung erfasst“. Beträge und Salden bleiben unverändert (per Test mit befüllter Altdatenbank geprüft). Die Funktion `parse_cents` ist weiterhin vorhanden und liefert für EUR dieselben Ergebnisse wie `parse_minor(..., 'EUR')`.

## Konfiguration

| Variable | Standard | Bedeutung |
|---|---|---|
| `FX_PROVIDER` | `frankfurter` | Kursanbieter |
| `FX_FRANKFURTER_URL` | `https://api.frankfurter.dev/v1` | Basis-URL (z. B. für einen selbst gehosteten Frankfurter-Server) |
| `FX_TIMEOUT_SECONDS` | `8` | Timeout für den Kursabruf |

Ein API-Key wird nicht benötigt.

**Datenbank aktualisieren:** `flask upgrade-db` ausführen (vorher wird automatisch eine Sicherung `moneymates.backup-<Zeitstempel>.db` angelegt). Alternativ führt `python run.py` bzw. `start.bat` das Upgrade beim Start aus.

## Teststatus

> Stand auf `feature/multi-currency`. Den aktuellen Gesamtstand des Prototyps beschreibt [prototype.md](prototype.md).

- `tests/test_currency.py`: 40 Tests. Abgedeckt sind Arithmetik, Rundung, Exponenten 0/2/3, Kreuzkurse, Wochenendkurse, Cache, API-Ausfall, manueller Kurs, ungültige Währung und ungültiger Kurs, eingefrorene historische Kurse, JPY-Gruppe, Salden nach Umrechnung, Begleichungen, Regeln für die Währungsänderung, JSON-Endpoint, Zugriffsschutz und Migration einer befüllten Altdatenbank.
- `tests/test_regression.py` und `tests/test_upgrades.py` (gemeinsame Grundstruktur): alle erfolgreich.
- `tests/test_currency_live.py`: echter Abruf bei der Frankfurter-API. Wird nur mit `MONEYMATES_LIVE_TESTS=1` ausgeführt; am 28.10.2026 erfolgreich ausgeführt.
- **Nicht automatisiert getestet:** das JavaScript der Kursvorschau im Browser. Browser-Tests mit Playwright folgen im Branch `feature/ui-redesign`.

## Integration im Prototyp

Die zuvor hier aufgeführten Integrationsschritte sind im Branch `feature/moneymates-prototype` umgesetzt. Details: [prototype.md](prototype.md).
