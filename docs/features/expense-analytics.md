# Ausgabenanalyse und interaktives Dashboard

Branch: `feature/expense-analytics` · Basis: `8bc9d37`

## Funktionen

- **Ausgabenkategorien:** Unterkunft, Restaurants, Lebensmittel, Transport, Freizeit und Sonstiges. Die Kategorie wird beim Erfassen ausgewählt (Standard: Sonstiges) und in der Ausgabenliste als Icon angezeigt.
- **Analyse pro Gruppe** (`/groups/<id>/analytics`, Button „Analyse“ auf der Gruppenseite):
  - **Kennzahlen:**
    - Gesamtausgaben und Anzahl
    - Durchschnitt pro Ausgabe
    - von dir bezahlt
    - dein Kostenanteil
    - dein Saldo (Gesamtstand)
    - erfasste Rückzahlungen (Anzahl und Summe)
  - **Donutdiagramm** nach Kategorie, mit Tabelle (Betrag, Prozent).
  - **Balkendiagramm** „Bezahlt“ und „Kostenanteil“ je Mitglied, mit Tabelle.
  - **Liniendiagramm** im Zeitverlauf: bis 31 Tage pro Tag, bis 26 Wochen pro Woche, darüber pro Monat. Zeiträume ohne Ausgaben werden mit 0 aufgefüllt. Kumulierte Summen erscheinen im Tooltip und in der Tabellenansicht.
  - **Schulden und Guthaben** als Balkenliste sowie die vorgeschlagenen Ausgleichszahlungen.
- **Filter:** Zeitraum (von/bis, Schnellauswahl „Letzte 30 Tage“, „Dieses Jahr“), Kategorie und Mitglied. Die Filter wirken einheitlich auf Kennzahlen, Diagramme und Tabellen. Ungültige Filterwerte werden ignoriert und mit einem Hinweis gemeldet. Mit Mitgliedsfilter zeigen die Summen den **Anteil dieses Mitglieds**.
- **Finanzübersicht** (`/analytics`, Button auf dem Dashboard): pro Gruppe die Gesamtausgaben, „von dir bezahlt“, dein Anteil und dein Saldo.

## Fachliche Regeln

- **Begleichungen sind keine Ausgaben.** Einträge mit `split_type='settlement'` werden nie in Ausgabensummen, Kategorien oder den Zeitverlauf eingerechnet. Sie erscheinen nur als „Rückzahlungen“. So wird nichts doppelt gezählt.
- **Salden sind immer der Gesamtstand.** Sie stammen unverändert aus `calculate_balances()` und `calculate_settlements()`; ein gefilterter Saldo wäre fachlich irreführend.
- **Keine Addition über Gruppen hinweg.** Auch die Finanzübersicht zeigt jede Gruppe einzeln, weil Gruppen nach dem Merge der Mehrwährung unterschiedliche Währungen haben können.
- **Datenquelle** ist ausschließlich die Datenbank; Gruppen ohne Ausgaben zeigen einen leeren Zustand ohne Diagramme.

## Technische Umsetzung

| Datei | Inhalt |
|---|---|
| `app/models.py` | Neue Spalte `Expense.category` (`VARCHAR(20)`, Standard `other`) |
| `app/analytics/categories.py` | Feste Kategorien mit Icon und Diagrammfarbe (hell/dunkel) |
| `app/analytics/service.py` | `parse_filters`, `build_group_analytics`, `build_personal_overview` (reine Berechnung, ohne Flask-Request) |
| `app/analytics/formatting.py` | Betragsformatierung; nutzt `app.currency` automatisch, falls vorhanden, sonst EUR |
| `app/routes/analytics.py` | Blueprint `analytics`: `/groups/<id>/analytics`, `/analytics` |
| `app/templates/analytics/*.html` | Analyse-Seite und Finanzübersicht |
| `app/upgrades/analytics.py` | Migration: `expense.category` (bestehende Ausgaben erhalten `other`) |
| `app/routes/expenses.py`, `expenses/add.html` | Kategorie-Feld bei der Erfassung |
| `groups/detail.html`, `groups/dashboard.html` | Kategorie-Icon, Links zu Analyse und Finanzübersicht |

**Diagrammbibliothek:** Chart.js 4.4.4 per CDN (jsdelivr), passend zur bestehenden Einbindung von Bootstrap. Es gibt keinen Build-Schritt und keine Python-Abhängigkeit. Ist das CDN nicht erreichbar, bleiben alle Werte in den Tabellen sichtbar.

**Barrierefreiheit und Farben:** Die Kategoriefarben stehen in fester Reihenfolge, jede Kategorie behält ihre Farbe auch bei Filterung. Die Farben wurden mit einem CVD-Validator geprüft: Benachbarte Segmente sind für Farbsehschwäche unterscheidbar (hell und dunkel). Jedes Diagramm hat eine Tabelle mit Beschriftung und Werten; Salden werden zusätzlich mit Pfeil-Icon und Vorzeichen dargestellt, nicht nur über die Farbe. Es gibt keine Diagramme mit zwei y-Achsen.

## Konfiguration

Keine neuen Umgebungsvariablen. **Datenbank aktualisieren:** `flask upgrade-db` (oder Start über `run.py`/`start.bat`); vorher wird automatisch eine Sicherung angelegt.

## Teststatus

> Stand auf `feature/expense-analytics`. Den aktuellen Gesamtstand des Prototyps beschreibt [prototype.md](prototype.md).

- `tests/test_analytics.py`: 16 Tests. Abgedeckt sind:
  - Gesamtsummen ohne Rückzahlungen
  - Konsistenz zwischen Mitgliederwerten und Salden (Summe = 0)
  - Kategorieverteilung
  - Kategorie-, Zeitraum- und Mitgliedsfilter
  - Tages-, Wochen- und Monatsverlauf inklusive Jahreswechsel
  - leere Gruppen und Gruppen nur mit Begleichungen
  - ungültige Filter
  - Seitenaufrufe
  - Zugriffsschutz (fremde Gruppe, fremdes Mitglied als Filter, Finanzübersicht)
  - Kategorie bei der Erfassung (gültig, fehlend, ungültig)
  - Migration einer befüllten Altdatenbank
- Gemeinsame Regressions- und Upgrade-Tests: alle erfolgreich (insgesamt 40 Tests).
- **Browserprüfung (Playwright, lokal, nicht Teil der Testsuite):** Analyse-Seite, Mitgliedsfilter, leere Gruppe, Finanzübersicht, Gruppenseite und Formular, jeweils für Desktop (1366 px) und Mobil (390 px). Alle Seiten lieferten Status 200, keinen horizontalen Überlauf und keine JavaScript-Fehler; die Screenshots wurden visuell geprüft.

## Integration im Prototyp

Die zuvor hier aufgeführten Integrationsschritte sind im Branch `feature/moneymates-prototype` umgesetzt. Details: [prototype.md](prototype.md).
