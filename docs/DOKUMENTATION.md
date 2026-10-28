# MoneyMates – Konzeption und Implementierung einer webbasierten Ausgabenabrechnung

**Projekttyp:** Wahlpflichtfach-Projekt im Studiengang TODO  
**Hochschule:** TODO  
**Semester:** TODO  
**Eingereicht von:** TODO (Matrikelnummer: TODO)  
**Betreuer:** TODO  
**Abgabedatum:** TODO

---

## Inhaltsverzeichnis

1. [Motivation und Anforderungen](#1-motivation-und-anforderungen)
   - 1.1 [Aufgabenstellung](#11-aufgabenstellung)
   - 1.2 [Recherche und bestehende Lösungen](#12-recherche-und-bestehende-lösungen)
   - 1.3 [Projektabgrenzung](#13-projektabgrenzung)
   - 1.4 [Anforderungen](#14-anforderungen)
2. [Planung und Entwurf](#2-planung-und-entwurf)
   - 2.1 [Teamorganisation und Vorgehensweise](#21-teamorganisation-und-vorgehensweise)
   - 2.2 [Technologie-Stack](#22-technologie-stack)
   - 2.3 [Datenbankmodell](#23-datenbankmodell)
   - 2.4 [Architektur und Projektstruktur](#24-architektur-und-projektstruktur)
3. [Entwicklung](#3-entwicklung)
   - 3.1 [Übersicht der Hauptfunktionen](#31-übersicht-der-hauptfunktionen)
     - 3.1.1 [Registrierung, Login und Logout](#311-registrierung-login-und-logout)
     - 3.1.2 [Gruppen erstellen und beitreten](#312-gruppen-erstellen-und-beitreten)
     - 3.1.3 [Ausgaben erfassen](#313-ausgaben-erfassen)
     - 3.1.4 [Gleichmäßige Aufteilung](#314-gleichmäßige-aufteilung)
     - 3.1.5 [Individuelle Betragsaufteilung](#315-individuelle-betragsaufteilung)
     - 3.1.6 [Saldenberechnung](#316-saldenberechnung)
     - 3.1.7 [Ausgleichszahlungen berechnen](#317-ausgleichszahlungen-berechnen)
     - 3.1.8 [Begleichungen eintragen](#318-begleichungen-eintragen)
   - 3.2 [Technische Herausforderungen](#32-technische-herausforderungen)
     - 3.2.1 [Geldbeträge in Cent speichern](#321-geldbeträge-in-cent-speichern)
     - 3.2.2 [Rest-Cent-Verteilung bei gleichmäßiger Aufteilung](#322-rest-cent-verteilung-bei-gleichmäßiger-aufteilung)
     - 3.2.3 [Validierung individueller Beträge](#323-validierung-individueller-beträge)
     - 3.2.4 [Zugriffsschutz bei Gruppen](#324-zugriffsschutz-bei-gruppen)
     - 3.2.5 [Begleichungen ohne zusätzliche Datenbankstruktur](#325-begleichungen-ohne-zusätzliche-datenbankstruktur)
4. [Anforderungen und User Stories](#4-anforderungen-und-user-stories)
5. [Benutzeroberfläche und Nutzerführung](#5-benutzeroberfläche-und-nutzerführung)
6. [Inbetriebnahme](#6-inbetriebnahme)
   - 6.1 [Voraussetzungen](#61-voraussetzungen)
   - 6.2 [Installation](#62-installation)
   - 6.3 [Anwendung starten](#63-anwendung-starten)
   - 6.4 [Anwendung testen](#64-anwendung-testen)
7. [Fazit](#7-fazit)
   - 7.1 [Persönlicher Eindruck](#71-persönlicher-eindruck)
   - 7.2 [Grenzen der aktuellen Lösung und Ausblick](#72-grenzen-der-aktuellen-lösung-und-ausblick)

---

## 1. Motivation und Anforderungen

### 1.1 Aufgabenstellung

Gemeinsame Ausgaben entstehen in vielen alltäglichen Situationen: Freundesgruppen fahren zusammen in den Urlaub, Wohngemeinschaften teilen sich Einkäufe und Nebenkosten, Projektgruppen im Studium finanzieren gemeinsam Materialien oder Ausflüge. In all diesen Szenarien stellt sich dieselbe Frage: Wer hat wie viel bezahlt, und wer schuldet letztlich wem welchen Betrag?

Die manuelle Abrechnung solcher Ausgaben ist fehleranfällig und zeitaufwändig. Bereits bei vier Personen und zehn Ausgaben wird es schwierig, den Überblick zu behalten, welche Schulden sich gegenseitig aufheben oder wie viele Einzelzahlungen nötig sind, um alle Schulden zu begleichen. Tabellenkalkulationsprogramme können zwar helfen, sind aber unpraktisch, da sie lokale Dateien voraussetzen und für mehrere Nutzer gleichzeitig kaum handhabbar sind.

Im Rahmen des Wahlpflichtfachs TODO wurde daher die Aufgabe gestellt, eine webbasierte Anwendung zu entwickeln, die dieses Problem löst. Die Anforderungen an das Projekt waren:

- Entwicklung einer funktionsfähigen Webanwendung mit einer gängigen Technologie
- Umsetzung eines klar definierten Anwendungsfalls mit Datenbankanbindung
- Implementierung von Benutzerkonten und Zugriffsschutz
- Verständliche Benutzeroberfläche ohne externe Design-Vorgaben

Als Inspiration diente die weit verbreitete mobile App **Splid**, die speziell für gemeinsame Gruppenausgaben entwickelt wurde. MoneyMates verfolgt dasselbe Ziel – die faire Abrechnung gemeinsamer Ausgaben –, setzt jedoch bewusst auf eine schlankere, lokal ausführbare Lösung ohne mobile App, ohne Cloud-Anbindung und ohne kommerzielle Funktionen.

Das Ergebnis ist **MoneyMates**: eine lokale Flask-Webanwendung, die es mehreren Benutzern ermöglicht, gemeinsame Ausgaben in Gruppen zu erfassen, Salden zu berechnen und Ausgleichszahlungen vorzuschlagen. Die Anwendung läuft vollständig im Browser und benötigt keinen externen Server oder Clouddienst.

### 1.2 Recherche und bestehende Lösungen

Bevor mit der Entwicklung begonnen wurde, wurden bestehende Lösungen für gemeinsame Ausgabenabrechnung analysiert. Die wichtigsten Vertreter dieses Bereichs sind:

**Splid**  
Splid ist eine mobile App (iOS/Android), die speziell für Gruppenausgaben entwickelt wurde. Die App ermöglicht das Erstellen von Gruppen, das Erfassen von Ausgaben mit flexibler Aufteilung und berechnet automatisch, welche Ausgleichszahlungen nötig sind, um alle Schulden zu begleichen. Splid ist kostenlos in der Basisversion, bietet jedoch keine Weboberfläche. Für die Nutzung in einem lokalen Hochschulprojekt ist sie daher ungeeignet, da keine eigene Serverinfrastruktur betrieben werden kann und der Quellcode nicht einsehbar ist.

**Splitwise**  
Splitwise ist eine der bekanntesten Plattformen für Ausgabenaufteilung und bietet eine Weboberfläche sowie mobile Apps. Der Funktionsumfang ist erheblich größer als bei Splid: Wiederkehrende Ausgaben, Mehrwährungsunterstützung, Quittungs-Scan und Integration mit Zahlungsdiensten sind verfügbar. Splitwise ist für den Einsatz als Lernprojekt ungeeignet, da es sich um einen kommerziellen Dienst handelt und keine eigene Instanz betrieben werden kann.

**Tricount**  
Tricount ist eine einfachere Alternative zu Splitwise, ebenfalls als mobile App verfügbar. Die Oberfläche ist intuitiv, der Funktionsumfang bewusst reduziert. Tricount bietet keine Benutzerkonten im klassischen Sinne – Gruppen werden über geteilte Links ohne Passwortschutz verwaltet. Dies macht die App einfach zu bedienen, stellt aber ein Sicherheitsrisiko dar, wenn sensible Ausgaben geteilt werden.

**Vergleich und Abgrenzung**

| Merkmal | Splid | Splitwise | Tricount | MoneyMates |
|---------|-------|-----------|----------|------------|
| Weboberfläche | Nein | Ja | Nein | Ja |
| Benutzerkonten | Ja | Ja | Nein | Ja |
| Lokale Installation | Nein | Nein | Nein | Ja |
| Open Source | Nein | Nein | Nein | Ja |
| Mehrwährung | Nein | Ja | Nein | Nein |
| Kostenlos | Ja (Basis) | Teils | Ja | Ja |
| Mobile App | Ja | Ja | Ja | Nein |

Der zentrale Vorteil von MoneyMates gegenüber den genannten Lösungen ist die vollständige lokale Ausführbarkeit ohne externe Abhängigkeiten. Für Hochschulprojekte, Lernzwecke oder kleine Gruppen ohne Cloud-Affinität ist dies ein relevantes Alleinstellungsmerkmal.

### 1.3 Projektabgrenzung

Da MoneyMates als Lehrprojekt mit begrenztem Zeitrahmen entwickelt wurde, war eine klare Abgrenzung des Projektumfangs notwendig. Die folgenden Funktionen wurden bewusst nicht umgesetzt:

| Nicht umgesetzte Funktion | Begründung |
|--------------------------|------------|
| OAuth / externe Authentifizierung | Integration mit Google, GitHub oder ähnlichen Diensten wäre unverhältnismäßig aufwändig und für eine lokale Anwendung nicht notwendig |
| Cloud-Datenbank (PostgreSQL, MySQL) | Für lokalen Betrieb reicht SQLite vollständig aus; eine Cloud-DB würde Serverbetrieb voraussetzen |
| Mobile App (iOS/Android) | Der Webbrowser ist auf allen Geräten verfügbar; eine native App würde den Entwicklungsaufwand vervielfachen |
| E-Mail-Benachrichtigungen | Das Einrichten eines Mailservers oder eines externen SMTP-Dienstes lag außerhalb des Projektscopes |
| Mehrwährungsunterstützung | Währungsumrechnung und Wechselkurse würden die Datenhaltung und die Berechnung erheblich komplizieren |
| Ausgaben löschen oder bearbeiten | Das nachträgliche Ändern von Ausgaben würde Inkonsistenzen in bereits berechneten Salden erzeugen; ein Audit-Trail wäre nötig |
| CSRF-Schutz für Produktionseinsatz | Die App ist ausschließlich für lokalen Betrieb gedacht; ein Produktions-CSRF-Schutz ist in diesem Kontext nicht erforderlich |
| Datenbankmigrationen (Alembic) | Da kein Produktivbetrieb geplant ist, reicht ein manueller Reset der SQLite-Datei |
| Export (PDF, CSV) | Ein Exportfeature würde zusätzliche Bibliotheken und Aufwand erfordern, ohne den Kernnutzen zu verbessern |

Diese Abgrenzung hat das Projekt fokussiert und sichergestellt, dass die Kernfunktionalität vollständig und korrekt implementiert werden konnte.

### 1.4 Anforderungen

Die Anforderungen wurden in funktionale und nicht-funktionale Anforderungen unterteilt.

**Funktionale Anforderungen**

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| FA-01 | Benutzer können sich registrieren (Benutzername, E-Mail, Passwort) | Muss |
| FA-02 | Benutzer können sich anmelden und abmelden | Muss |
| FA-03 | Benutzer können Gruppen erstellen | Muss |
| FA-04 | Benutzer können einer Gruppe über einen Einladungscode beitreten | Muss |
| FA-05 | Gruppenersteller und Mitglieder können Ausgaben erfassen | Muss |
| FA-06 | Ausgaben können gleichmäßig auf alle Beteiligten aufgeteilt werden | Muss |
| FA-07 | Ausgaben können mit individuellen Beträgen je Beteiligtem aufgeteilt werden | Muss |
| FA-08 | Das System berechnet den Saldo jedes Gruppenmitglieds | Muss |
| FA-09 | Das System schlägt Ausgleichszahlungen vor, die alle Schulden begleichen | Muss |
| FA-10 | Benutzer können tatsächlich geleistete Zahlungen als Begleichung eintragen | Muss |
| FA-11 | Eingetragene Begleichungen werden bei der Saldenberechnung berücksichtigt | Muss |
| FA-12 | Nur Gruppenmitglieder können Ausgaben und Salden der Gruppe sehen | Muss |

**Nicht-funktionale Anforderungen**

| ID | Anforderung | Kategorie |
|----|-------------|-----------|
| NFA-01 | Die Anwendung läuft lokal ohne externen Server oder Clouddienst | Betrieb |
| NFA-02 | Die Installation erfolgt mit wenigen Befehlen (Windows-Skript vorhanden) | Usability |
| NFA-03 | Geldbeträge werden präzise ohne Rundungsfehler gespeichert | Genauigkeit |
| NFA-04 | Passwörter werden sicher gehasht gespeichert (Werkzeug PBKDF2) | Sicherheit |
| NFA-05 | Zugriff auf Gruppen ist auf Mitglieder beschränkt (kein URL-Guessing) | Sicherheit |
| NFA-06 | Die Benutzeroberfläche ist auf Desktop-Browsern nutzbar | Kompatibilität |
| NFA-07 | Der Quellcode ist nachvollziehbar strukturiert und dokumentiert | Wartbarkeit |

---

## 2. Planung und Entwurf

### 2.1 Teamorganisation und Vorgehensweise

> **TODO:** Bitte ergänze hier die Namen, Matrikelnummern und die Aufgabenverteilung der Teammitglieder.

Das Projekt wurde von TODO Personen entwickelt. Die Aufgabenteilung erfolgte wie folgt:

| Teammitglied | Matrikelnummer | Aufgabenbereich |
|-------------|----------------|-----------------|
| TODO | TODO | TODO |
| TODO | TODO | TODO |

Die Entwicklung erfolgte iterativ: Zunächst wurden die Datenbankmodelle und die grundlegende Anwendungsstruktur aufgebaut, danach die Authentifizierung, anschließend Gruppen und Ausgaben, und zuletzt die Salden- und Ausgleichsberechnungen. Versionskontrolle erfolgte über Git.

### 2.2 Technologie-Stack

Die Technologieauswahl wurde bewusst auf ein schlankes, gut dokumentiertes Ökosystem beschränkt, das für ein Hochschulprojekt geeignet ist und keine komplexe Serverinfrastruktur erfordert.

| Technologie | Version | Einsatzgebiet | Begründung |
|-------------|---------|--------------|------------|
| Python | 3.10+ | Sprache | Gut lesbar, große Standardbibliothek, breite Hochschulnutzung |
| Flask | ≥ 3.0 | Web-Framework | Leichtgewichtig, minimalistisch, kein Boilerplate; ideal für kleine bis mittlere Projekte |
| Flask-SQLAlchemy | ≥ 3.1 | ORM / Datenbank | Abstrahiert SQL-Abfragen; ermöglicht Modellierung der Datenbank als Python-Klassen |
| SQLite | (integriert) | Datenbank | Kein separater Datenbankserver nötig; Datei-basiert; ideal für lokale Entwicklung |
| Flask-Login | ≥ 0.6 | Authentifizierung | Standardlösung für Flask-Session-Management; einfache Integration |
| Werkzeug | (Flask-Abhängigkeit) | Passwort-Hashing | Sicheres PBKDF2-Hashing; bereits in Flask enthalten |
| Jinja2 | (Flask-Abhängigkeit) | Template-Engine | In Flask integriert; ermöglicht dynamisches HTML mit Python-Ausdrücken |
| Bootstrap 5 | 5.x (CDN) | CSS-Framework | Schnelle, responsive UI ohne eigenes CSS schreiben zu müssen |

**Warum Flask und nicht Django?**  
Django ist ein vollständiges Web-Framework mit eigenem ORM, Admin-Interface, Migrationen und vielen weiteren Funktionen. Für ein Projekt mit diesem Umfang wäre Django überdimensioniert. Flask ermöglicht es, genau die Komponenten einzusetzen, die benötigt werden – nicht mehr und nicht weniger. Das macht den Code übersichtlicher und leichter verständlich.

**Warum SQLite und nicht PostgreSQL?**  
SQLite ist eine dateibasierte Datenbank, die ohne separaten Datenbankserver auskommt. Für eine lokale Anwendung mit wenigen Benutzern ist SQLite vollständig ausreichend. Der Wechsel zu PostgreSQL oder MySQL wäre bei Bedarf mit Flask-SQLAlchemy problemlos möglich, da der ORM-Code unverändert bleibt.

**Warum Bootstrap 5?**  
Das Ziel war eine funktionale, ansprechende Oberfläche ohne erheblichen CSS-Aufwand. Bootstrap 5 bietet fertige Komponenten (Formulare, Tabellen, Navigation, Karten, Badges), die direkt eingesetzt werden konnten. Da Bootstrap über CDN eingebunden wird, ist keine lokale Installation nötig.

### 2.3 Datenbankmodell

Das Datenbankmodell besteht aus fünf Tabellen, die gemeinsam das Kernkonzept der Anwendung abbilden: Benutzer bilden Gruppen, erfassen Ausgaben und teilen diese untereinander auf.

#### Übersicht der Modelle

| Modell | Tabelle | Beschreibung |
|--------|---------|--------------|
| `User` | `user` | Registrierte Benutzer mit Anmeldedaten |
| `Group` | `group` | Abrechnungsgruppen mit Einladungscode |
| `GroupMember` | `group_member` | Zuordnung von Benutzern zu Gruppen |
| `Expense` | `expense` | Erfasste Ausgaben inkl. Betrag und Typ |
| `ExpenseParticipant` | `expense_participant` | Anteil je Beteiligtem an einer Ausgabe |

#### Modell: User

Das `User`-Modell repräsentiert einen registrierten Benutzer der Anwendung.

| Feld | Typ | Eigenschaften | Beschreibung |
|------|-----|---------------|--------------|
| `id` | Integer | Primärschlüssel | Eindeutige Benutzer-ID |
| `username` | String(80) | Unique, Not Null | Anzeigename, für Login verwendet |
| `email` | String(120) | Unique, Not Null | E-Mail-Adresse, muss eindeutig sein |
| `password` | String(256) | Not Null | Gehashter Passwort-String (PBKDF2) |

Der `User` implementiert das `UserMixin`-Interface von Flask-Login, das die Methoden `is_authenticated`, `is_active`, `is_anonymous` und `get_id()` bereitstellt.

#### Modell: Group

Das `Group`-Modell repräsentiert eine Abrechnungsgruppe, der mehrere Benutzer angehören können.

| Feld | Typ | Eigenschaften | Beschreibung |
|------|-----|---------------|--------------|
| `id` | Integer | Primärschlüssel | Eindeutige Gruppen-ID |
| `name` | String(100) | Not Null | Anzeigename der Gruppe |
| `invite_code` | String(10) | Unique, Not Null | 6-Zeichen-Code zum Beitreten |
| `created_by` | Integer | Fremdschlüssel (User) | Ersteller der Gruppe |

Der `invite_code` wird beim Erstellen automatisch generiert (`secrets.token_urlsafe(6)`). Dieser Code ist URL-sicher und kann direkt in Links verwendet werden.

#### Modell: GroupMember

Das `GroupMember`-Modell ist eine Verbindungstabelle zwischen `User` und `Group`. Es stellt sicher, dass jeder Benutzer einer Gruppe nur einmal angehört.

| Feld | Typ | Eigenschaften | Beschreibung |
|------|-----|---------------|--------------|
| `id` | Integer | Primärschlüssel | Eindeutige Mitgliedschafts-ID |
| `user_id` | Integer | Fremdschlüssel (User) | Referenz auf den Benutzer |
| `group_id` | Integer | Fremdschlüssel (Group) | Referenz auf die Gruppe |

Die Kombination aus `user_id` und `group_id` unterliegt einem `UNIQUE`-Constraint, sodass doppelte Mitgliedschaften ausgeschlossen sind.

#### Modell: Expense

Das `Expense`-Modell speichert eine einzelne Ausgabe innerhalb einer Gruppe.

| Feld | Typ | Eigenschaften | Beschreibung |
|------|-----|---------------|--------------|
| `id` | Integer | Primärschlüssel | Eindeutige Ausgaben-ID |
| `title` | String(200) | Not Null | Bezeichnung der Ausgabe |
| `amount_cents` | Integer | Not Null | Betrag in Cent (z. B. 1250 für 12,50 €) |
| `date` | Date | Not Null | Datum der Ausgabe |
| `group_id` | Integer | Fremdschlüssel (Group) | Zugehörige Gruppe |
| `paid_by` | Integer | Fremdschlüssel (User) | Person, die bezahlt hat |
| `split_type` | String(20) | Not Null | `'equal'`, `'custom'` oder `'settlement'` |

Das Feld `split_type` unterscheidet drei Arten von Einträgen: gleichmäßig aufgeteilte Ausgaben (`equal`), individuell aufgeteilte Ausgaben (`custom`) und eingetragene Begleichungen (`settlement`). Die Verwendung eines einzigen Modells für alle drei Typen vereinfacht die Datenhaltung und die Saldenberechnung erheblich.

Das Modell stellt zusätzlich die berechnete Eigenschaft `amount_euro` bereit, die den Wert in Euro zurückgibt (`amount_cents / 100`).

#### Modell: ExpenseParticipant

Das `ExpenseParticipant`-Modell speichert den individuellen Anteil eines Benutzers an einer Ausgabe.

| Feld | Typ | Eigenschaften | Beschreibung |
|------|-----|---------------|--------------|
| `id` | Integer | Primärschlüssel | Eindeutige Teilnehmer-ID |
| `expense_id` | Integer | Fremdschlüssel (Expense) | Zugehörige Ausgabe |
| `user_id` | Integer | Fremdschlüssel (User) | Beteiligter Benutzer |
| `share_cents` | Integer | Not Null | Anteil dieses Benutzers in Cent |

Auch hier verhindert ein `UNIQUE`-Constraint auf `(expense_id, user_id)`, dass ein Benutzer zweimal als Teilnehmer derselben Ausgabe erscheint.

#### Beziehungen zwischen den Modellen

```
User ──────< GroupMember >────── Group
 │                                  │
 │                              Expense (group_id)
 │                                  │
 └──── paid_by (Expense)    ExpenseParticipant (expense_id, user_id)
           │
           └──── participants >────── User
```

- Ein `User` kann Mitglied in mehreren `Group`-Instanzen sein (über `GroupMember`).
- Eine `Group` hat viele `Expense`-Einträge, die nach Datum absteigend geordnet sind.
- Eine `Expense` hat einen `paid_by`-Bezug auf den zahlenden `User`.
- Jede `Expense` hat mehrere `ExpenseParticipant`-Einträge, die den Anteil jedes Beteiligten festhalten.
- Die Kombination aus `Expense` und `ExpenseParticipant` ermöglicht die vollständige Saldenberechnung ohne zusätzliche Aggregationstabellen.

### 2.4 Architektur und Projektstruktur

MoneyMates folgt dem Flask-Blueprint-Pattern, das eine klare Trennung von Verantwortlichkeiten ermöglicht. Anstatt alle Routen in einer einzigen Datei zu bündeln, sind sie in drei thematische Blueprints aufgeteilt.

```
AWMP/
├── run.py                    # Einstiegspunkt der Anwendung
├── setup.bat                 # Windows: Erstinstallation (venv + pip)
├── start.bat                 # Windows: Anwendung starten
├── requirements.txt          # Python-Abhängigkeiten
├── README.md                 # Kurzanleitung
├── instance/
│   └── moneymates.db         # SQLite-Datenbank (automatisch erstellt)
└── app/
    ├── __init__.py           # App-Factory: create_app()
    ├── models.py             # SQLAlchemy-Modelle
    ├── helpers.py            # Hilfsfunktion: get_member_group_or_403()
    ├── routes/
    │   ├── __init__.py
    │   ├── auth.py           # Blueprint: Authentifizierung
    │   ├── groups.py         # Blueprint: Gruppenverwaltung
    │   └── expenses.py       # Blueprint: Ausgaben und Salden
    ├── templates/
    │   ├── base.html         # Basis-Template mit Navigation
    │   ├── index.html        # Startseite
    │   ├── auth/
    │   │   ├── login.html
    │   │   └── register.html
    │   ├── groups/
    │   │   ├── dashboard.html
    │   │   ├── create.html
    │   │   ├── join.html
    │   │   ├── detail.html
    │   │   └── settlements.html
    │   └── expenses/
    │       ├── add.html
    │       └── add_settlement.html
    └── static/
        └── style.css         # Ergänzendes CSS
```

**App-Factory-Pattern**

Die Anwendung wird nicht direkt als globales Objekt erstellt, sondern über eine Fabrikfunktion `create_app()` in `app/__init__.py`. Dieses Muster hat mehrere Vorteile:

- Die Konfiguration kann je nach Umgebung (Entwicklung, Test) variieren.
- Abhängigkeiten wie Flask-SQLAlchemy und Flask-Login werden erst nach Erstellung der App initialisiert.
- Erweiterungen werden in der Fabrikfunktion mit `db.init_app(app)` und `login_manager.init_app(app)` angebunden.

**Blueprint-Struktur**

| Blueprint | Präfix | Inhalt |
|-----------|--------|--------|
| `auth` | `/` | Startseite, Registrierung, Login, Logout |
| `groups` | `/` | Dashboard, Gruppe erstellen/beitreten, Gruppendetail |
| `expenses` | `/groups/<id>/` | Ausgabe hinzufügen, Begleichung eintragen, Ausgleichsansicht |

---

## 3. Entwicklung

### 3.1 Übersicht der Hauptfunktionen

MoneyMates implementiert acht zentrale Funktionsbereiche, die den vollständigen Lebenszyklus einer Gruppenabrechnung abdecken: von der Registrierung über das Erfassen von Ausgaben bis zum Vorschlagen und Eintragen von Ausgleichszahlungen.

#### 3.1.1 Registrierung, Login und Logout

**Was:** Benutzer können sich mit Benutzername, E-Mail-Adresse und Passwort registrieren. Nach der Registrierung können sie sich anmelden und abmelden.

**Warum:** Ohne Benutzerkonten wäre kein Zugriffsschutz für Gruppen möglich. Erst durch die Zuordnung von Ausgaben zu einem bestimmten Benutzer lässt sich berechnen, wer wem Geld schuldet.

**Wie:** Die Registrierungsroute (`/register`) prüft bei einem POST-Request:

1. Ob Benutzername und E-Mail bereits in der Datenbank vorhanden sind (Eindeutigkeitsprüfung)
2. Ob das Passwort mindestens sechs Zeichen lang ist
3. Ob Passwort und Passwortwiederholung übereinstimmen

Ist die Validierung erfolgreich, wird das Passwort mit `werkzeug.security.generate_password_hash()` gehasht und ein neuer `User`-Datensatz gespeichert. Der Hash-Algorithmus ist PBKDF2-SHA256, der als sicher für Passwortanwendungen gilt.

Die Login-Route (`/login`) vergleicht das eingegebene Passwort mit `check_password_hash()` gegen den gespeicherten Hash. Bei Erfolg ruft sie `login_user()` von Flask-Login auf, das eine Session-Cookie im Browser setzt. Alle nachfolgenden Anfragen werden dadurch dem eingeloggten Benutzer zugeordnet.

Ein sicherer Redirect nach dem Login stellt sicher, dass nur Weiterleitungen innerhalb der eigenen Domain erlaubt sind – ein wichtiger Schutz gegen Open-Redirect-Angriffe.

Die Logout-Route (`/logout`) ist per POST-Methode erreichbar (nicht GET), um CSRF-ähnliche Angriffe zu erschweren, bei denen ein externer Link den Benutzer unbeabsichtigt ausloggen würde.

#### 3.1.2 Gruppen erstellen und beitreten

**Was:** Angemeldete Benutzer können neue Gruppen erstellen und erhalten dafür automatisch einen Einladungscode. Andere Benutzer können diesem Code eingeben, um der Gruppe beizutreten.

**Warum:** Gruppen sind das zentrale Organisationsprinzip der Anwendung. Alle Ausgaben und Salden sind einer Gruppe zugeordnet. Der Einladungscode ermöglicht es, Gruppen ohne Nutzerverwaltung durch den Admin zu teilen.

**Wie:** Beim Erstellen einer Gruppe (`/groups/create`) wird automatisch ein 6-Zeichen langer URL-sicherer Code generiert:

```python
invite_code = secrets.token_urlsafe(6)
```

`secrets.token_urlsafe()` aus der Python-Standardbibliothek erzeugt kryptografisch sichere Zufallsstrings, die aus Base64url-Zeichen bestehen. Die Länge von 6 Zeichen ergibt etwa 36 Bit Entropie, was für einen kurzen, leicht tippbaren Code ausreichend ist.

Nach dem Erstellen wird der Ersteller automatisch als `GroupMember` eingetragen. Beim Beitreten (`/groups/join`) sucht die Anwendung nach einer Gruppe mit dem eingegebenen Code. Falls der Benutzer bereits Mitglied ist, wird eine entsprechende Meldung angezeigt. Andernfalls wird ein neuer `GroupMember`-Datensatz angelegt.

#### 3.1.3 Ausgaben erfassen

**Was:** Mitglieder einer Gruppe können Ausgaben erfassen. Jede Ausgabe hat einen Titel, einen Betrag, ein Datum, einen Zahler und eine Liste von Beteiligten.

**Warum:** Das Erfassen von Ausgaben ist die Kernfunktion der Anwendung. Nur durch die vollständige Dokumentation aller Ausgaben kann die Saldenberechnung korrekte Ergebnisse liefern.

**Wie:** Das Formular zum Hinzufügen einer Ausgabe (`/groups/<id>/expenses/add`) enthält folgende Felder:

- **Titel:** Freitextfeld, Pflicht
- **Betrag:** Dezimalzahl im Format `12.50` oder `12,50` (deutsches Format wird unterstützt)
- **Datum:** Datum im ISO-Format (HTML `date`-Input)
- **Zahler:** Dropdown mit allen Gruppenmitgliedern
- **Aufteilungstyp:** Gleichmäßig oder individuell (JavaScript-Toggle)
- **Beteiligte:** Checkboxen für alle Gruppenmitglieder

Die Route validiert serverseitig, dass Zahler und alle ausgewählten Beteiligten tatsächlich Mitglieder der Gruppe sind. Dadurch wird verhindert, dass durch manipulierte Formulardaten fremde Benutzer eingebunden werden.

#### 3.1.4 Gleichmäßige Aufteilung

**Was:** Beim Aufteilungstyp `equal` wird der Gesamtbetrag gleichmäßig auf alle ausgewählten Beteiligten aufgeteilt.

**Warum:** Dies ist der häufigste Anwendungsfall: Jemand bezahlt für alle, und alle tragen den gleichen Anteil. Eine automatische Berechnung spart manuelle Rechnerei und vermeidet Rundungsfehler.

**Wie:** Der Betrag wird durch die Anzahl der Beteiligten geteilt. Da alle Werte intern als Cent-Integer gespeichert werden, ergibt sich folgendes Vorgehen:

```python
share = amount_cents // len(participants)
remainder = amount_cents % len(participants)
```

Der Quotient (`share`) ist der Grundanteil jeder Person. Der Rest (`remainder`) – also die Cent, die bei der Ganzzahldivision übrig bleiben – wird dem ersten Beteiligten (sortiert nach Benutzer-ID) zugeschlagen. Auf diese Weise summieren sich alle Anteile exakt zum Gesamtbetrag auf, ohne Rundungsungenauigkeiten.

**Beispiel:** Betrag 10,00 € (1000 Cent), 3 Beteiligte:
- Grundanteil: 333 Cent pro Person
- Restcent: 1 Cent (1000 % 3 = 1)
- Ergebnis: Person 1 zahlt 334 Cent, Personen 2 und 3 je 333 Cent

#### 3.1.5 Individuelle Betragsaufteilung

**Was:** Beim Aufteilungstyp `custom` kann für jeden Beteiligten ein eigener Betrag eingegeben werden.

**Warum:** In der Praxis teilen sich Gruppen Ausgaben häufig nicht gleichmäßig – etwa wenn jemand ein teureres Menü bestellt oder sich nur an einem Teil einer Bestellung beteiligt. Die individuelle Aufteilung bildet diese Realität korrekt ab.

**Wie:** Im Formular erscheint für jeden Beteiligten ein separates Betragseingabefeld (per JavaScript eingeblendet, wenn der Aufteilungstyp auf `custom` geändert wird). Beim Absenden des Formulars prüft der Server:

1. Ob alle eingegebenen Einzelbeträge gültige Zahlen sind
2. Ob die Summe der Einzelbeträge exakt dem Gesamtbetrag entspricht (auf Cent genau)

Wenn die Summe abweicht, wird das Formular mit einer Fehlermeldung zurückgegeben. Diese Validierung schützt vor inkonsistenten Datensätzen, bei denen die Summe der Anteile nicht dem tatsächlichen Betrag entsprechen würde.

#### 3.1.6 Saldenberechnung

**Was:** Für jedes Gruppenmitglied wird ein Netto-Saldo berechnet, der anzeigt, ob eine Person insgesamt Geld erhalten oder Geld schulden sollte.

**Warum:** Ohne automatische Saldenberechnung müssten Benutzer alle Ausgaben manuell addieren und subtrahieren. Bei größeren Gruppen und vielen Ausgaben ist dies fehleranfällig. Die Saldenberechnung liefert auf einen Blick den aktuellen Stand.

**Wie:** Die Funktion `calculate_balances(group)` in `app/routes/expenses.py` berechnet den Saldo für jedes Mitglied nach folgendem Prinzip:

- Für jede Ausgabe der Gruppe: Der Betrag wird dem Saldo des Zahlers **hinzugezählt** (er hat vorgestreckt).
- Für jeden `ExpenseParticipant`: Der Anteil wird vom Saldo des Beteiligten **abgezogen** (er schuldet diesen Anteil dem Zahler).
- Ein positiver Saldo bedeutet: Diese Person hat mehr bezahlt als sie schuldet – sie bekommt noch Geld.
- Ein negativer Saldo bedeutet: Diese Person schuldet der Gruppe noch Geld.

```
Saldo(Person) = Σ(Ausgaben, die Person bezahlt hat) − Σ(Anteile, die Person an Ausgaben hat)
```

Da sowohl normale Ausgaben als auch eingetragene Begleichungen (Typ `settlement`) in derselben Tabelle gespeichert sind, werden Begleichungen automatisch in der Berechnung berücksichtigt: Eine Begleichung erhöht den Saldo des Zahlers (der seine Schulden begleicht) und senkt den Saldo der empfangenden Person – was mathematisch korrekt ist.

#### 3.1.7 Ausgleichszahlungen berechnen

**Was:** Auf Basis der berechneten Salden schlägt das System eine minimale Menge von Zahlungen vor, die alle Schulden begleichen.

**Warum:** Die naïve Lösung wäre, dass jede Person, die Geld schuldet, jeweils direkt an jede Person zahlt, die Geld bekommt. Bei vier Schuldnern und vier Gläubigern könnten bis zu 16 Zahlungen nötig sein. Der Algorithmus reduziert dies auf das Minimum.

**Wie:** Die Funktion `calculate_settlements(group)` verwendet einen Greedy-Algorithmus:

1. Benutzer werden in Schuldner (negativer Saldo) und Gläubiger (positiver Saldo) aufgeteilt.
2. Schuldner werden aufsteigend nach Saldo sortiert (größte Schuld zuerst).
3. Gläubiger werden absteigend nach Saldo sortiert (größte Forderung zuerst).
4. In einer Schleife: Der größte Schuldner zahlt an den größten Gläubiger, und zwar den Minimumbetrag aus beiden Salden.
5. Sind beide Salden ausgeglichen, werden Schuldner und Gläubiger aus der Liste entfernt. Andernfalls wird der ausgeglichene Eintrag entfernt und mit dem nächsten weitergemacht.

Dieses Verfahren erzeugt maximal so viele Zahlungen wie es Beteiligte gibt (minus eins), was dem mathematischen Minimum entspricht.

**Beispiel:** Gruppe mit drei Personen:
- Alice: +80 € (hat 80 € mehr bezahlt als ihr Anteil)
- Bob: −50 € (schuldet 50 €)
- Clara: −30 € (schuldet 30 €)

Ergebnis: Bob zahlt 50 € an Alice, Clara zahlt 30 € an Alice. Zwei Zahlungen, alle ausgeglichen.

#### 3.1.8 Begleichungen eintragen

**Was:** Wenn ein Gruppenmitglied tatsächlich Geld an ein anderes überweist oder übergibt, kann diese Zahlung als Begleichung in der Anwendung eingetragen werden.

**Warum:** Ohne das Eintragen von Begleichungen würde der Saldo dauerhaft den ursprünglichen Stand anzeigen, auch nachdem Schulden bereits beglichen wurden. Erst durch das Erfassen von Begleichungen kann die Anwendung den aktuellen Stand korrekt berechnen.

**Wie:** Eine Begleichung wird als `Expense`-Datensatz mit `split_type='settlement'` gespeichert. Der Zahler (Schuldner) ist als `paid_by` eingetragen, der Empfänger als einziger `ExpenseParticipant` mit einem `share_cents` in Höhe des vollen Betrags. Dadurch wird die Begleichung in der Saldenberechnung korrekt verarbeitet:

- Der Zahler erhält einen positiven Beitrag zu seinem Saldo (er hat etwas bezahlt).
- Der Empfänger erhält einen negativen Beitrag (er hat einen Anteil „erhalten").

Das Netto-Ergebnis ist, dass sich die Schuld des Zahlers verringert und die Forderung des Empfängers ebenfalls sinkt.

---

### 3.2 Technische Herausforderungen

Während der Entwicklung traten mehrere technische Herausforderungen auf, die durchdachte Lösungen erforderten.

#### 3.2.1 Geldbeträge in Cent speichern

**Problem:** Gleitkommazahlen (Typ `float`) in Computern repräsentieren Dezimalzahlen nur näherungsweise. Berechnungen wie `0.1 + 0.2` ergeben in Python `0.30000000000000004`. Bei der Abrechnung von Geldbeträgen ist diese Ungenauigkeit inakzeptabel – ein falscher Cent kann zu einem falsch berechneten Saldo führen.

**Lösung:** Alle Geldbeträge werden als Integer in Cent gespeichert (Feldname: `amount_cents`, `share_cents`). Ein Betrag von 12,50 € wird als `1250` gespeichert. Ganzzahloperationen (Addition, Subtraktion, Division mit Ganzzahlresten) sind in Computern exakt.

**Eingabeverarbeitung:** Die Hilfsfunktion `parse_cents(euro_str)` wandelt den eingegebenen Eurostring in Cent um. Sie unterstützt sowohl den Punkt als auch das Komma als Dezimaltrenner (für deutsche Eingaben), verwendet dabei den `Decimal`-Typ für Zwischenberechnungen und rundet mit `ROUND_HALF_UP` kaufmännisch auf ganze Cent.

#### 3.2.2 Rest-Cent-Verteilung bei gleichmäßiger Aufteilung

**Problem:** Bei gleichmäßiger Aufteilung eines Betrags auf mehrere Personen bleibt bei Beträgen, die sich nicht restlos teilen lassen, ein Rest übrig. Beispiel: 10,00 € auf 3 Personen → 3,33 € pro Person, aber 3 × 333 Cent = 999 Cent ≠ 1000 Cent.

**Lösung:** Der Rest wird dem ersten Beteiligten zugeschlagen (sortiert nach Benutzer-ID, um deterministisches Verhalten zu garantieren). Die Summe aller Anteile entspricht dadurch immer exakt dem Gesamtbetrag, was die Saldenberechnung konsistent hält.

#### 3.2.3 Validierung individueller Beträge

**Problem:** Bei individueller Aufteilung können Nutzer beliebige Beträge eingeben. Es muss sichergestellt werden, dass die Summe der Einzelbeträge exakt dem Gesamtbetrag entspricht, bevor die Ausgabe gespeichert wird.

**Lösung:** Der Server konvertiert alle eingegebenen Einzelbeträge nach `parse_cents()`. Anschließend wird geprüft, ob `sum(shares) == amount_cents`. Weicht die Summe ab, wird das Formular mit einer Fehlermeldung zurückgegeben. Diese serverseitige Validierung ist unabhängig von der clientseitigen Darstellung und schützt auch vor manipulierten Formular-Requests.

#### 3.2.4 Zugriffsschutz bei Gruppen

**Problem:** Da Gruppen über ihre numerische ID in der URL abrufbar sind (`/groups/1`, `/groups/2`, …), könnte ein angemeldeter Benutzer durch bloßes Ausprobieren verschiedener IDs auf Gruppen zugreifen, denen er nicht angehört.

**Lösung:** Die Hilfsfunktion `get_member_group_or_403(group_id)` in `app/helpers.py` prüft bei jedem Aufruf einer gruppenspezifischen Route, ob der aktuell eingeloggte Benutzer ein `GroupMember` dieser Gruppe ist. Ist er kein Mitglied, gibt die Funktion einen HTTP-403-Fehler (Forbidden) zurück. Diese Funktion wird in allen gruppenspezifischen Routen konsistent aufgerufen.

#### 3.2.5 Begleichungen ohne zusätzliche Datenbankstruktur

**Problem:** Begleichungen (tatsächliche Zahlungen zwischen Mitgliedern) sind konzeptionell verschieden von Ausgaben, müssen aber in der Saldenberechnung mitberücksichtigt werden. Eine separate Tabelle für Begleichungen hätte die Saldenberechnung kompliziert.

**Lösung:** Begleichungen werden als `Expense`-Datensatz mit `split_type='settlement'` gespeichert. Da die Funktion `calculate_balances()` alle Ausgaben der Gruppe durchläuft (unabhängig von ihrem Typ), werden Begleichungen automatisch korrekt verarbeitet. Der Zahler einer Begleichung erhält einen positiven Saldo-Beitrag, der Empfänger einen negativen – mathematisch äquivalent zu einer echten Zahlung.

---

## 4. Anforderungen und User Stories

Ergänzend zu den technischen Anforderungen aus Abschnitt 1.4 werden hier die Anforderungen aus Benutzersicht als User Stories formuliert. Jede Story folgt dem Format: *Als [Rolle] möchte ich [Ziel], damit [Mehrwert].*

| ID | User Story | Akzeptanzkriterien |
|----|------------|-------------------|
| US-01 | Als neuer Benutzer möchte ich mich registrieren, damit ich die Anwendung nutzen kann. | Formular mit Benutzername, E-Mail, Passwort und Bestätigung; Fehlermeldung bei ungültigem oder bereits vergebenem Namen; Weiterleitung zum Dashboard nach Erfolg |
| US-02 | Als registrierter Benutzer möchte ich mich anmelden, damit ich auf meine Gruppen zugreifen kann. | Anmeldeformular mit Benutzername und Passwort; Fehlermeldung bei falschen Anmeldedaten; Weiterleitung zur ursprünglich aufgerufenen Seite |
| US-03 | Als angemeldeter Benutzer möchte ich mich abmelden, damit meine Sitzung sicher beendet wird. | Abmelden-Schaltfläche in der Navigation; Session-Cookie wird gelöscht; Weiterleitung zur Startseite |
| US-04 | Als Benutzer möchte ich eine neue Gruppe erstellen, damit ich Ausgaben mit anderen teilen kann. | Eingabe des Gruppennamens; Gruppencode wird automatisch generiert; Ersteller ist automatisch Mitglied |
| US-05 | Als Benutzer möchte ich einer bestehenden Gruppe beitreten, damit ich an der Abrechnung teilnehmen kann. | Eingabe des Einladungscodes; Fehlermeldung bei ungültigem Code oder bereits bestehendem Mitgliedschaft; Weiterleitung zur Gruppendetailseite |
| US-06 | Als Gruppenmitglied möchte ich eine Ausgabe erfassen, damit die Abrechnung vollständig ist. | Eingabe von Titel, Betrag, Datum, Zahler und Beteiligten; gleichmäßige oder individuelle Aufteilung wählbar; Fehlermeldung bei fehlenden Pflichtfeldern |
| US-07 | Als Gruppenmitglied möchte ich alle Ausgaben meiner Gruppe sehen, damit ich nachvollziehen kann, wer was bezahlt hat. | Tabelle aller Ausgaben mit Titel, Betrag, Zahler, Datum und Beteiligten; chronologisch absteigend sortiert |
| US-08 | Als Gruppenmitglied möchte ich meinen aktuellen Saldo sehen, damit ich weiß, ob ich Geld bekomme oder schulde. | Anzeige des Saldos je Mitglied; positiv = Geld wird erwartet; negativ = Geld wird geschuldet |
| US-09 | Als Gruppenmitglied möchte ich sehen, welche Ausgleichszahlungen nötig sind, damit ich weiß, an wen ich wie viel zahlen muss. | Liste von Zahlungsvorschlägen mit Schuldner, Gläubiger und Betrag; Anzahl der Vorschläge ist minimal |
| US-10 | Als Gruppenmitglied möchte ich eine geleistete Zahlung eintragen, damit der Saldo aktualisiert wird. | Formular mit Zahler, Empfänger, Betrag und Datum; eingetragene Begleichungen erscheinen in der Liste und beeinflussen die Saldenberechnung |
| US-11 | Als Benutzer möchte ich keine fremden Gruppen sehen oder bearbeiten können, damit meine Daten sicher sind. | Zugriff auf Gruppen nur für Mitglieder; 403-Fehler bei unberechtigtem Zugriff; Dashboard zeigt nur eigene Gruppen |

---

## 5. Benutzeroberfläche und Nutzerführung

Die Benutzeroberfläche von MoneyMates basiert auf Bootstrap 5 und ist bewusst schlicht gehalten. Das Ziel war eine funktionale, übersichtliche Oberfläche, die ohne Einarbeitung nutzbar ist.

### Navigation

Die globale Navigation ist im `base.html`-Template definiert und erscheint auf jeder Seite. Für eingeloggte Benutzer sind folgende Links sichtbar: Dashboard, Gruppe erstellen, Gruppe beitreten, Abmelden. Für nicht eingeloggte Benutzer sind Login und Registrierung sichtbar. Flash-Nachrichten (z. B. Fehlermeldungen oder Erfolgsbestätigungen) werden direkt unterhalb der Navigation angezeigt.

### Startseite

Die Startseite (`index.html`) präsentiert die drei Kernfunktionen der App (Gruppen erstellen, Ausgaben tracken, automatische Berechnung) in Form von Bootstrap-Karten. Eingeloggte Benutzer werden automatisch zum Dashboard weitergeleitet.

### Login-Seite

Die Login-Seite enthält ein zentriertes Formular mit Feldern für Benutzername und Passwort sowie einem Link zur Registrierung.

![Login-Seite](images/login.png)
*Abbildung 1: Die Login-Seite mit Formular für Benutzername und Passwort. Nach erfolgreichem Login wird der Benutzer zum Dashboard weitergeleitet.*

Die Login-Seite ist der erste Kontaktpunkt für wiederkehrende Nutzer. Das Formular ist bewusst minimal gehalten, um die Zugangshürde gering zu halten. Fehlermeldungen (z. B. bei falschem Passwort) werden als Bootstrap-Alert über dem Formular angezeigt.

### Dashboard

Das Dashboard zeigt alle Gruppen, in denen der Benutzer Mitglied ist, als Bootstrap-Karten an. Jede Karte zeigt den Gruppennamen, die Anzahl der Mitglieder und die Anzahl der Ausgaben.

![Dashboard](images/dashboard.png)
*Abbildung 2: Das Dashboard zeigt alle Gruppen des eingeloggten Benutzers als Karten. Jede Karte enthält den Gruppennamen, die Mitgliederanzahl und die Ausgabenanzahl.*

Das Dashboard ist der zentrale Einstiegspunkt nach dem Login. Von hier aus kann der Benutzer direkt in eine bestehende Gruppe wechseln oder eine neue Gruppe erstellen bzw. einer beitreten.

### Gruppe erstellen

Das Formular zum Erstellen einer Gruppe enthält lediglich ein Textfeld für den Gruppennamen. Der Einladungscode wird automatisch generiert und nach dem Erstellen auf der Detailseite angezeigt.

![Gruppe erstellen](images/group-create.png)
*Abbildung 3: Das Formular zur Gruppenerstellung mit einem einzigen Pflichtfeld: dem Gruppennamen. Der Einladungscode wird automatisch generiert.*

### Gruppendetailseite

Die Gruppendetailseite ist die informationsreichste Seite der Anwendung. Sie zeigt in mehreren Bereichen:

- **Mitgliederliste:** Alle Mitglieder mit einem „Ersteller"-Badge für den Gruppenersteller
- **Ausgabentabelle:** Alle Ausgaben der Gruppe chronologisch absteigend, mit Titel, Betrag, Zahler, Datum und Beteiligten (bei individueller Aufteilung werden die Einzelbeträge angezeigt)
- **Begleichungen:** Liste bereits eingetragener Begleichungen
- **Saldenübersicht:** Netto-Saldo je Mitglied mit farblicher Hervorhebung (positiv = grün, negativ = rot)
- **Link zur Ausgleichsseite**

![Gruppendetailseite](images/group-detail.png)
*Abbildung 4: Die Gruppendetailseite zeigt Mitglieder, Ausgaben, eingetragene Begleichungen und die Saldenübersicht in einer kompakten Ansicht.*

Diese Seite ist der Dreh- und Angelpunkt der Gruppenabrechnung. Alle relevanten Informationen sind auf einer Seite zugänglich, ohne dass zwischen mehreren Unterseiten gewechselt werden muss.

### Ausgabe hinzufügen

Das Formular zum Hinzufügen einer Ausgabe enthält:

- Titel (Freitext)
- Betrag (Dezimalzahl)
- Datum (HTML date-Input)
- Zahler (Dropdown mit Gruppenmitgliedern)
- Aufteilungstyp (Radio-Buttons: gleichmäßig / individuell)
- Beteiligte (Checkboxen für alle Mitglieder)

![Ausgabe hinzufügen](images/expense-add.png)
*Abbildung 5: Das Formular zum Hinzufügen einer Ausgabe mit Auswahl des Aufteilungstyps und der Beteiligten.*

Der Aufteilungstyp steuert die Darstellung der Beteiligten-Auswahl. Bei gleichmäßiger Aufteilung sind nur Checkboxen sichtbar. Bei individueller Aufteilung erscheint zusätzlich ein Betragseingabefeld pro Beteiligtem.

### Individuelle Aufteilung

Beim Wechsel auf den Aufteilungstyp „individuell" blendet JavaScript für jeden ausgewählten Beteiligten ein zusätzliches Betragseingabefeld ein.

![Individuelle Aufteilung](images/custom-split.png)
*Abbildung 6: Die individuelle Betragsaufteilung ermöglicht es, für jeden Beteiligten einen eigenen Betrag einzugeben. Die Summe der Einzelbeträge muss dem Gesamtbetrag entsprechen.*

Falls die Summe der eingegebenen Einzelbeträge nicht mit dem Gesamtbetrag übereinstimmt, wird das Formular mit einer Fehlermeldung zurückgegeben. Diese Rückmeldung ist klar formuliert und zeigt die Abweichung in Euro an.

### Saldenübersicht

Die Saldenübersicht ist sowohl auf der Gruppendetailseite als auch auf der Ausgleichsseite zu sehen. Sie zeigt den Netto-Saldo jedes Mitglieds in Tabellenform.

![Saldenübersicht](images/balances.png)
*Abbildung 7: Die Saldenübersicht zeigt den Netto-Saldo jedes Gruppenmitglieds. Positive Salden (grün) bedeuten, dass die Person noch Geld erhalten sollte. Negative Salden (rot) bedeuten, dass die Person noch Geld schuldet.*

### Ausgleichszahlungen

Die Ausgleichsseite zeigt links die aktuellen Salden und rechts die vorgeschlagenen Zahlungen. Jede Zahlung zeigt den Schuldner, den Gläubiger und den Betrag.

![Ausgleichszahlungen](images/settlements.png)
*Abbildung 8: Die Seite mit Ausgleichszahlungen zeigt die berechneten Netto-Salden links und die vorgeschlagenen Zahlungen rechts. Ein Button ermöglicht das direkte Eintragen einer Begleichung.*

Über einen Button auf dieser Seite kann eine Begleichung direkt eingetragen werden, was einen nahtlosen Workflow ermöglicht: Zahlungsvorschlag sehen → Zahlung leisten → Begleichung eintragen.

### Begleichung eintragen

Das Formular zum Eintragen einer Begleichung enthält Felder für Zahler, Empfänger, Betrag, Datum und eine optionale Notiz (Standard: „Begleichung").

![Begleichung eintragen](images/settlement-add.png)
*Abbildung 9: Das Formular zum Eintragen einer Begleichung. Nach dem Speichern wird die Begleichung in der Saldenberechnung berücksichtigt.*

Nach dem Eintragen einer Begleichung ändert sich der Saldo beider beteiligten Personen entsprechend. Die eingetragene Begleichung erscheint außerdem in der Liste auf der Gruppendetailseite.

---

## 6. Inbetriebnahme

### 6.1 Voraussetzungen

Für die lokale Installation von MoneyMates werden benötigt:

| Voraussetzung | Mindestversion | Prüfen mit |
|--------------|----------------|------------|
| Python | 3.10 | `python --version` |
| pip | (mit Python) | `pip --version` |
| Internetverbindung | – | Für CDN (Bootstrap); einmalig beim ersten Aufruf |

Eine Internetverbindung ist beim ersten Aufruf im Browser nötig, da Bootstrap 5 über CDN eingebunden ist. Für rein lokale Nutzung ohne Netz könnte Bootstrap lokal gespeichert werden, was aber nicht zur Standardinstallation gehört.

Die Anwendung läuft auf Windows, Linux und macOS. Für Windows sind zusätzlich `.bat`-Skripte vorhanden, die die Installation und den Start vereinfachen.

### 6.2 Installation

**Option A: Windows (empfohlen)**

```
setup.bat
```

Das Skript erstellt automatisch eine virtuelle Python-Umgebung (`.venv`) und installiert alle Abhängigkeiten aus `requirements.txt`.

**Option B: Manuell (Windows, Linux, macOS)**

```bash
# Virtuelle Umgebung erstellen
python -m venv .venv

# Aktivieren (Windows)
.venv\Scripts\activate

# Aktivieren (Linux/macOS)
source .venv/bin/activate

# Abhängigkeiten installieren
pip install -r requirements.txt
```

Die installierten Pakete sind:

```
Flask>=3.0
Flask-SQLAlchemy>=3.1
Flask-Login>=0.6
```

Werkzeug und Jinja2 werden automatisch als Abhängigkeiten von Flask installiert.

### 6.3 Anwendung starten

Die Datenbank wird automatisch beim ersten Start angelegt. Die SQLite-Datei `instance/moneymates.db` wird durch `db.create_all()` in `run.py` erstellt.

![README oder Startanleitung](images/setup.png)
*Abbildung 10: Die lokale Inbetriebnahme erfordert nur wenige Befehle. Das Windows-Skript `start.bat` automatisiert diesen Prozess.*

**Option A: Windows**

```
start.bat
```

**Option B: Manuell**

```bash
# Virtuelle Umgebung aktivieren (falls noch nicht aktiv)
.venv\Scripts\activate     # Windows
source .venv/bin/activate  # Linux/macOS

# Anwendung starten
python run.py
```

Die Anwendung ist danach unter **http://127.0.0.1:5000** im Browser erreichbar. Der Entwicklungsserver startet im Debug-Modus (`debug=True`), was bedeutet, dass Codeänderungen automatisch einen Neustart auslösen und Fehlermeldungen direkt im Browser angezeigt werden.

> **Hinweis:** Der Flask-Entwicklungsserver ist nicht für Produktionseinsatz geeignet. Er ist nicht für hohe Last ausgelegt und hat keine produktionstaugliche Sicherheitskonfiguration.

**Datenbank zurücksetzen**

Falls das Datenbankschema geändert wurde (z. B. nach einer Code-Anpassung), muss die Datenbankdatei manuell gelöscht und neu erstellt werden:

```bash
del instance\moneymates.db   # Windows
rm instance/moneymates.db    # Linux/macOS
python run.py                # Erstellt die Datei neu
```

### 6.4 Anwendung testen

Zur manuellen Überprüfung aller Kernfunktionen empfiehlt sich folgendes Testvorgehen:

**Schritt 1 – Registrierung und Login**

1. http://127.0.0.1:5000 öffnen
2. „Registrieren" auswählen und einen Benutzer `alice` mit beliebiger E-Mail und Passwort anlegen
3. Einen zweiten Benutzer `bob` in einem anderen Browser-Tab oder Inkognito-Fenster anlegen
4. Beide Benutzer erfolgreich einloggen

**Schritt 2 – Gruppe erstellen und beitreten**

1. Als `alice` eingeloggt: „Gruppe erstellen" → Name z. B. „Urlaub 2025"
2. Auf der Gruppendetailseite den generierten Einladungscode notieren
3. Als `bob` eingeloggt: „Gruppe beitreten" → Code eingeben
4. Prüfen: Beide Benutzer erscheinen in der Mitgliederliste

**Schritt 3 – Ausgabe mit gleichmäßiger Aufteilung**

1. Als `alice`: Ausgabe hinzufügen → Titel „Supermarkt", Betrag 30,00 €, Zahler Alice, beide Beteiligten auswählen, Aufteilung „gleichmäßig"
2. Prüfen: Ausgabe erscheint in der Ausgabentabelle
3. Prüfen: Alice hat Saldo +15,00 €, Bob hat Saldo −15,00 €

**Schritt 4 – Ausgabe mit individueller Aufteilung**

1. Ausgabe hinzufügen → Titel „Restaurant", Betrag 40,00 €, Zahler Bob, Aufteilung „individuell"
2. Alice: 10,00 €, Bob: 30,00 € eingeben
3. Prüfen: Ausgabe gespeichert
4. Prüfen: Salden wurden aktualisiert (Alice: 15 − 10 = +5 €, Bob: −15 + 10 = −5 €)

**Schritt 5 – Ausgleichszahlungen prüfen**

1. „Ausgleich" auf der Gruppendetailseite auswählen
2. Prüfen: System schlägt vor „Bob zahlt 5,00 € an Alice"

**Schritt 6 – Begleichung eintragen**

1. „Begleichung eintragen" → Bob zahlt an Alice 5,00 €
2. Prüfen: Begleichung erscheint in der Liste
3. Prüfen: Alle Salden sind 0,00 €
4. Prüfen: Ausgleichsseite zeigt keine offenen Zahlungen mehr

**Schritt 7 – Zugriffsschutz prüfen**

1. Als `alice` eingeloggt: URL einer nicht beigetretenen Gruppe manuell eingeben (z. B. `/groups/99`)
2. Prüfen: 403-Fehler wird angezeigt (kein Zugriff)

---

## 7. Fazit

### 7.1 Persönlicher Eindruck

> **TODO:** Bitte ergänze hier deine persönliche Reflexion. Mögliche Leitfragen:
> - Was habe ich beim Entwickeln von MoneyMates gelernt?
> - Welcher Teil der Entwicklung war am anspruchsvollsten?
> - Was würde ich beim nächsten Projekt anders machen?
> - Was hat gut funktioniert?
> - Wie war die Zusammenarbeit im Team? (falls Gruppenarbeit)

Die Entwicklung von MoneyMates hat gezeigt, dass sich ein vollständig funktionsfähiges Webanwendungsprojekt mit einem kleinen, gut gewählten Technologie-Stack in begrenzter Zeit umsetzen lässt. Die bewusste Entscheidung, Flask statt Django zu verwenden, hat den Code verständlich und leicht nachvollziehbar gehalten. Die größte Herausforderung war TODO.

### 7.2 Grenzen der aktuellen Lösung und Ausblick

MoneyMates erfüllt die gesteckten Ziele als Hochschulprojekt vollständig. Es gibt jedoch eine Reihe von Bereichen, in denen die aktuelle Lösung an ihre Grenzen stößt und in zukünftigen Versionen erweitert werden könnte:

**Aktuelle Grenzen**

| Bereich | Einschränkung |
|---------|---------------|
| Mehrbenutzerbetrieb | Der Flask-Entwicklungsserver ist nicht für parallele Zugriffe ausgelegt |
| Ausgaben bearbeiten | Eingetragene Ausgaben können nicht nachträglich korrigiert werden |
| Ausgaben löschen | Ausgaben können nicht gelöscht werden; inkonsistente Einträge müssen durch Datenbankrücksetzung beseitigt werden |
| Datenmigration | Schemaänderungen erfordern das Löschen und Neuerstellen der Datenbank |
| Sicherheit | Kein CSRF-Token-Schutz; der `SECRET_KEY` ist im Code hartcodiert (für Produktion inakzeptabel) |
| Skalierung | SQLite ist für viele gleichzeitige Schreibzugriffe nicht geeignet |
| Kein Export | Es gibt keine Möglichkeit, Ausgaben oder Salden als PDF oder CSV zu exportieren |
| Keine Benachrichtigungen | Benutzer werden nicht informiert, wenn neue Ausgaben eingetragen werden |

**Mögliche Erweiterungen**

- **REST API:** Statt HTML-Seiten eine JSON-API anbieten, die von einer mobilen App oder einer Single-Page-Application konsumiert werden kann
- **PostgreSQL-Unterstützung:** Da Flask-SQLAlchemy datenbankagnostisch ist, wäre ein Wechsel zu PostgreSQL für Produktionsbetrieb mit wenigen Konfigurationsänderungen möglich
- **Datenmigration mit Alembic:** Flask-Migrate (basierend auf Alembic) würde Schema-Updates ohne Datenverlust ermöglichen
- **Mehrwährungsunterstützung:** Ausgaben in verschiedenen Währungen mit automatischer Umrechnung
- **Mobile App:** Eine native iOS/Android-App, die die REST API konsumiert
- **E-Mail-Benachrichtigungen:** Benutzer werden per E-Mail informiert, wenn neue Ausgaben eingetragen werden
- **Ausgaben bearbeiten / löschen:** Mit einem Audit-Trail, der Änderungen nachvollziehbar macht
- **Gruppenstatistiken:** Diagramme zur Ausgabenentwicklung über Zeit oder Aufteilung nach Kategorien
- **Export:** PDF- oder CSV-Export der Gruppenabrechnung

MoneyMates ist als bewusstes Minimalprodukt konzipiert worden. Die Architektur – Blueprint-Struktur, App-Factory, SQLAlchemy-ORM – ist so aufgebaut, dass diese Erweiterungen ohne grundlegende Umstrukturierung möglich wären.

---

*Ende der Dokumentation*
