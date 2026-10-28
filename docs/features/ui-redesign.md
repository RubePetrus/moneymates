# UI-Redesign und Sicherheitsanpassungen

Branch: `feature/ui-redesign` · Basis: `8bc9d37`

## Designrichtung

Modernes, minimalistisches FinTech-Design auf Basis des vorhandenen Bootstrap 5.3. Es gibt kein neues Frontend-Framework und keinen Build-Schritt.

| Element | Umsetzung |
|---|---|
| Farbpalette | Indigo als Primärfarbe (`#4f46e5`, 6.3:1 auf Weiß); Grün für Guthaben (`#047857`), Rot für Schulden (`#be123c`); neutrale, leicht kühle Flächen (`#f5f6fb`/Weiß) |
| Typografie | **Inter** (variabel, lokal eingebunden), tabellarische Ziffern für alle Beträge |
| Komponenten | Karten (14 px Radius, dezente Schatten), Kennzahlen-Kacheln, Hero-Karte „Dein Saldo“, Saldo-Pills mit Pfeil-Icon, Avatare mit Initialen (feste Farbe pro Name), Zahlungsflüsse „A → B“, Leere Zustände mit Aktion, Segmented Control, Teilnehmerzeilen mit Live-Anteil |
| Navigation | Sticky Top-Bar mit Blur-Effekt, Konto-Menü (Abmelden per POST), Dark-Mode-Schalter; Gruppen-Navigation als Tabs (Übersicht · Abrechnung · Analyse · Belege), Schnellaktion „+“ auf Mobilgeräten |
| Microinteractions | Hover/Fokus 150 ms, Karten heben sich an, „Kopieren“ für den Einladungscode, Passwort anzeigen, Live-Vorschau der Anteile, „Noch zu verteilen“ bei individueller Aufteilung; `prefers-reduced-motion` wird respektiert |
| Dark Mode | Umschaltbar, die Auswahl wird gespeichert (`localStorage`, Schlüssel `mm-theme`); ohne gespeicherte Wahl gilt die Systemeinstellung. Das Theme wird vor dem ersten Rendern gesetzt (kein Aufblitzen). Eigene, kontrastgeprüfte Farbwerte für den dunklen Modus. |
| Barrierefreiheit | Skip-Link, sichtbare Fokusrahmen, `aria-current` in der Navigation, Status nie nur über Farbe (Icon und Vorzeichen), Labels für alle Felder, `lang="de"` |

**Überarbeitete Seiten (alle bestehenden):** Startseite, Login, Registrierung, Dashboard, Gruppe erstellen, Gruppe beitreten, Gruppendetail, Ausgabe eintragen, Abrechnung/Salden, Begleichung eintragen, Basislayout.

**Funktionale UI-Verbesserungen (ohne Änderung der Geschäftslogik):**
- Dashboard: persönlicher Saldo und Ausgabensumme pro Gruppe. Beträge verschiedener Gruppen werden nicht addiert.
- Gruppendetail: Kennzahlen (dein Saldo, Gruppenausgaben, dein Kostenanteil) und Salden mit Balken.
- Abrechnung: Button „Als bezahlt eintragen“ füllt das Begleichungsformular vor (Zahler, Empfänger, Betrag). Gespeichert wird weiterhin erst nach Bestätigung.
- Behoben: Fehlermeldungen erschienen im Begleichungsformular bisher doppelt.

## Sicherheitsänderungen (diesem Branch zugeordnet)

| Änderung | Umsetzung |
|---|---|
| CSRF-Schutz | `Flask-WTF` `CSRFProtect` für alle POST-Anfragen; alle Formulare enthalten `csrf_token`. Fehlt das Token oder ist es ungültig, wird die Anfrage abgewiesen, mit verständlicher Meldung und Rückleitung. |
| Logout nur per POST | `/logout` akzeptiert nur noch POST (mit CSRF-Token). Abmelden erfolgt über das Konto-Menü. |
| `SECRET_KEY` | Bereits in der gemeinsamen Grundstruktur aller Branches: aus der Umgebung gelesen, in Produktion Pflicht, sonst zufällig pro Start. |

**Begründung der Zuordnung:** CSRF betrifft jedes Formular, und genau diese Templates schreibt das Redesign ohnehin neu. Ein eigener Branch hätte dieselben Dateien ein weiteres Mal geändert und zusätzliche Konflikte erzeugt. Die Formulare der Feature-Branches enthalten das Token bereits vorsorglich (`{% if csrf_token is defined %}`).

## Integration der neuen Funktionen (konfliktarm)

Die Templates dieses Branches enthalten bereits die gestalteten Elemente der drei Feature-Branches. Sie werden **nur angezeigt, wenn das jeweilige Feature vorhanden ist**; es gibt also keine Abhängigkeit zu nicht gemergtem Code:

| Feature | Bedingung | Integriert in |
|---|---|---|
| Analyse | `has_endpoint('analytics.group')`, `has_endpoint('analytics.overview')`, `expense_categories is defined` | Gruppen-Tabs, Hauptnavigation, Dashboard-Button, Kategorie-Auswahl im Formular, Kategorie-Icons in der Ausgabenliste |
| Belege | `has_endpoint('receipts.index')` | Gruppen-Tabs, Button „Beleg scannen“ |
| Mehrwährung | `currency_choices is defined`, `group.currency is defined`, `has_endpoint('currency.change_group_currency')` | Währungsauswahl, Kursvorschau und manueller Kurs im Formular, Währungsauswahl beim Erstellen, Umrechnungsinfo in der Ausgabenliste, Änderung der Abrechnungswährung, Nachkommastellen bei Begleichungen |

**Beträge** werden über den Filter `money(minor, currency)` formatiert. Dieser Branch bringt einen EUR-Fallback mit. Ist die Mehrwährung vorhanden, wird **deren** währungsgerechter Filter verwendet (der Fallback überschreibt keinen vorhandenen Filter; das ist getestet).

## Technische Änderungen

- Neu: `app/ui.py` (Blueprint `ui`: Template-Helfer `has_endpoint`, `initials`, `avatar_tone`, Fallback-Filter `money`, CSRF-Fehlerbehandlung), `app/templates/_macros.html`, `app/static/js/ui.js`, `app/static/fonts/` (Inter + `Inter-OFL.txt`), `requirements-browser.txt`, `tests/test_ui.py`
- Geändert: `app/__init__.py` (CSRF, UI-Blueprint), `app/routes/auth.py` (Logout nur POST), `app/routes/groups.py` (Dashboard-Daten), `app/static/style.css` (Designsystem), alle 11 Templates, `requirements.txt` (`Flask-WTF`)
- Keine Datenbankänderungen.

**Lizenz Inter:** SIL Open Font License 1.1. Die Lizenz liegt unter `app/static/fonts/Inter-OFL.txt` bei; Einbettung und Weitergabe sind erlaubt.

**Neue Abhängigkeiten:** `Flask-WTF>=1.2` (Pflicht), `playwright` (optional, nur Browser-Tests: `pip install -r requirements-browser.txt` und `python -m playwright install chromium`).

## Teststatus

> Stand auf `feature/ui-redesign`. Den aktuellen Gesamtstand des Prototyps beschreibt [prototype.md](prototype.md).

- `tests/test_ui.py`: 18 Tests, alle erfolgreich. Abgedeckt sind:
  - Formatierung und Vorrang des währungsgerechten Filters
  - Avatare, `has_endpoint`
  - Logout per GET ergibt 405, per POST erfolgreich
  - CSRF: Formulare ohne Token werden abgewiesen, der vollständige Ablauf mit Token funktioniert, **jedes POST-Formular jeder Seite enthält ein Token**
  - Layout (Skip-Link, Theme, lokale Schrift), statische Dateien
  - Dashboard-Salden pro Gruppe, leere Zustände
  - Seiten mit und ohne Daten, keine toten Links ohne Features
  - Vorbelegung der Begleichung, unveränderte Formularfeldnamen, Fehlermeldung nur einmal
- Gemeinsame Regressions- und Upgrade-Tests: alle erfolgreich (insgesamt 42 Tests).
- **Browserprüfung (Playwright + axe-core 4.10, lokal):**
  - Alle 11 Seiten in **hell und dunkel**, jeweils Desktop (1366 px) und Mobil (390 px): kein horizontaler Überlauf, keine JS-Fehler. Ein Überlauf der Startseite auf Mobilgeräten wurde gefunden und behoben.
  - **axe-core WCAG 2 A/AA inkl. Farbkontrast:** keine Verstöße in hell und dunkel. Zwei gefundene `aria-label`-Fehler an Icons wurden behoben.
  - Tastatur: Der Skip-Link ist das erste Tab-Ziel. Der Dark Mode bleibt nach einem Reload erhalten. Live-Vorschau der Anteile und der Hinweis „Noch zu verteilen“ funktionieren. Logout über das Menü (POST mit CSRF) funktioniert.
- **Nicht geprüft:** echte Mobilgeräte/Safari (nur Chromium-Emulation), Screenreader-Tests mit NVDA/VoiceOver.

## Integration im Prototyp

Die zuvor hier aufgeführten Integrationsschritte sind im Branch `feature/moneymates-prototype` umgesetzt. Details: [prototype.md](prototype.md).
