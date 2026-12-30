---
layout: page
title: API
lang: de
ref: /api/
permalink: /de/api/
eyebrow: Dokumentation
description: HTTP-Endpunkte, Sitzungsauthentifizierung, Markt, Telemetrie und Antwortcodes.
---

Sitzung im `HttpOnly`-Cookie; für Skripte wird auch `Authorization: Bearer` akzeptiert. CORS ist auf denselben Ursprung beschränkt. Seit 2.17.0 heißt das Cookie bei HTTPS `__Host-nr_session`, und die Desktop-App antwortet mit `421`, wenn der `Host` nicht `127.0.0.1`, `localhost` oder `::1` ist. Seit 2.18.0 sendet die App `X-NeverRed-User` mit der `id` des Kontos, dessen Daten sie hält: Gehört die Sitzung zu einem anderen, lautet die Antwort `401`. Der Header ist optional.

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>Authentifizierung und Konto</h3>
    <p>Registrierung, Anmeldung, Passwort-Wiederherstellung, Demo und Löschen des Kontos.</p>
    <span aria-hidden="true">Endpunkte ansehen →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>Sitzungen</h3>
    <p>Eigene Sitzungen abfragen und rotieren, um die anderen zu beenden.</p>
    <span aria-hidden="true">Endpunkte ansehen →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>Verwaltung</h3>
    <p>Konten der Installation: Liste, Rolle, Passwort und Bestätigung in zwei Schritten.</p>
    <span aria-hidden="true">Endpunkte ansehen →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>Buchhaltung</h3>
    <p>Konten, Buchungen, Budgets und wiederkehrende Buchungen lesen und speichern.</p>
    <span aria-hidden="true">Endpunkte ansehen →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>Markt</h3>
    <p>Alpha-Vantage-Schlüssel, Ticker, eigene Reihenfolge und Verlauf.</p>
    <span aria-hidden="true">Endpunkte ansehen →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>System und Telemetrie</h3>
    <p>Zustand des Dienstes, Lebenszeichen des Tabs und Zustimmung zur Telemetrie.</p>
    <span aria-hidden="true">Endpunkte ansehen →</span>
  </a>
</div>

## Authentifizierung und Konto {#autenticacion}

| Methode | Pfad | Beschreibung |
|---|---|---|
| POST | `/api/register` | `{name, email, password}` (und seit 2.15.0 optional `lang`) → `201 {token, user}` (409, wenn es existiert). Mit `NEVERRED_VERIFY_EMAIL=1` zählen nur `{email, lang}`, und die Antwort ist immer `202 {pending: true}` ohne Sitzung: Der Link kommt per E-Mail |
| POST | `/api/verify` | `{token}` aus dem Bestätigungslink → `200 {pending: true, email}`, ohne etwas zu ändern. Mit `{token, name, password, terms}` (und optional `lang`) wird das Konto mit diesen Daten erstellt → `200 {token, user}` und eine Sitzung geöffnet. `terms` ist die Version aus `/api/health`. 400 mit `code: "link"`, wenn der Link ungültig ist, und mit `code: "terms"`, wenn die Bedingungen fehlen |
| POST | `/api/terms` | `{version}` nimmt die geltenden Bedingungen an; sie werden verlangt, wenn `user.terms_required` ihre Version enthält (409, wenn sie nicht mehr gilt) |
| POST | `/api/login` | `{email, password}` → `200 {token, user}` (401 bei Fehler, 429 beim Rate-Limit; 403 mit `code: "unverified"` bei einem unbestätigten Konto von vor 2.16.0, und der Link wird erneut gesendet). Mit der Bestätigung in zwei Schritten (2.20.0) `401` mit `code: "second_factor"` und einem `ticket` für 5 Minuten: Der Code fehlt noch. Seit 2.23.0 `403` mit `code: "suspended"`, wenn das Konto gesperrt ist. Sendet der Server E-Mails, setzt die Anmeldung das Cookie `nr_device`: Ein Programm, das es nicht aufbewahrt, gilt jedes Mal als neuer Browser, und das Konto bekommt eine Nachricht (höchstens 5 am Tag) |
| POST | `/api/login/code` | `{ticket, code}` (2.20.0) → `200 {token, user}`. `code` ist der aus der App oder ein Wiederherstellungscode; bei diesem sagt `recovery_left`, wie viele übrig sind. `403` mit `code: "ticket"`, wenn die Freigabe abgelaufen ist |
| POST | `/api/logout` | Beendet die aktuelle Sitzung |
| POST | `/api/password` | `{current, new, code}` ändert das Passwort und beendet die anderen Sitzungen; seit 2.23.0 verfallen damit auch offene Wiederherstellungslinks |
| POST | `/api/email` | `{current, code, email}` ändert die E-Mail-Adresse des Kontos (2.23.0). Sendet der Server E-Mails, `202 {ticket}`: Noch ändert sich nichts, und ein 6-stelliger Code geht an die neue Adresse (`429` nach 5 am selben Tag). Sonst `200 {user}` (`409`, wenn sie einem anderen Konto gehört) |
| POST | `/api/email/confirm` | `{ticket, code}` schließt die Änderung ab → `200 {user}`. `403` mit `code: "mail_code"`, wenn der Code nicht stimmt, und mit `code: "ticket"` nach mehr als einer Stunde |
| GET | `/api/second-factor` | Stand der Bestätigung in zwei Schritten (2.20.0) → `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}` und, wenn sie schon eingeschaltet ist, `code` → `200 {secret, ticket}`: ein neuer Schlüssel für die App. Bis zum nächsten Schritt ändert sich nichts |
| POST | `/api/second-factor/enable` | `{ticket, code}` schaltet sie mit einem Code aus der App ein oder tauscht den Schlüssel → `200 {user, recovery_codes}` und beendet die anderen Sitzungen |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`: zehn neue Codes; die vorherigen gelten nicht mehr |
| POST | `/api/second-factor/disable` | `{current, code}` schaltet sie aus (403 auf einem öffentlichen Server) |
| POST | `/api/second-factor/later` | Bietet sie beim Anmelden nicht mehr an |
| POST | `/api/reset-request` | `{email}` sendet einen Wiederherstellungslink (1 h); an ein unbestätigtes Konto den Link zum Erstellen |
| POST | `/api/reset-confirm` | `{token, new}` schließt die Wiederherstellung ab |
| POST | `/api/demo` | Legt eine eigene, vorübergehende Demo an (`user.demo: true`) und öffnet eine Sitzung, ohne Registrierung; sie wird nach 4 h gelöscht. `503`, wenn es zu viele gleichzeitig gibt. `{lang}`, optional (2.18.0), ist die Sprache ihrer Daten |
| DELETE | `/api/account` | `{current, code}`: löscht den Nutzer und alle seine Daten (auch spurlos im internen Ereignisprotokoll). `409`, wenn es der einzige Administrator ist und es weitere Konten gibt (2.22.0) |
| GET | `/api/me` | Aktueller Nutzer + `last_export` (letzte manuelle Sicherung). `user.remember` (2.17.0) ist `false`, wenn die Anmeldung ohne „Beim nächsten Mal an mich erinnern“ erfolgte. `user.tour` (2.21.0) ist der Schritt des Rundgangs „Erste Schritte“: `0` nicht begonnen, `-1` abgeschlossen oder beendet. `user.admin` (2.22.0) ist `true`, wenn das Konto Administrator ist; sonst fehlt es |
| PUT | `/api/me` | `{name}` ändert den Namen des Kontos (1 bis 40 Zeichen); `{lang}` (2.15.0) die Sprache der Oberfläche und der E-Mails: `es`, `gl`, `en`, `pt`, `de`, `fr`, `it`, `ja`, `zh` oder `ru` (400 bei anderen); `{tour}` (2.21.0) den Schritt des Rundgangs, eine ganze Zahl von -1 bis 99 |

`code` ist nur nötig, wenn das Konto die Bestätigung in zwei Schritten nutzt (2.20.0): ein Code aus der App oder ein Wiederherstellungscode, der einmal gilt. Fehlt er oder ist er falsch, lautet die Antwort `403` mit `code: "second_factor"` (`429` nach zu vielen Fehlversuchen); ist das Passwort falsch, `403` ohne `code`. Auf einem öffentlichen Server antwortet fast alles mit `403` und `code: "second_factor_required"`, bis sie eingeschaltet ist.

## Sitzungen {#sesiones}

| Methode | Pfad | Beschreibung |
|---|---|---|
| GET | `/api/sessions` | Eigene Sitzungen. `device` (2.18.0) nennt Browser und System, etwa `Firefox · Windows`, oder `""`, wenn sie unbekannt sind |
| POST | `/api/sessions/rotate` | Beendet die anderen Sitzungen |

## Verwaltung {#administracion}

Seit 2.22.0 und nur für Administratorkonten: Alle anderen erhalten `403` mit `code: "admin"`. `current` und `code` sind die der Person, die verwaltet.

| Methode | Pfad | Beschreibung |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | Konten der Installation, vom ältesten zum neuesten, je 20 → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`. `next` ist das `after` der nächsten Seite oder `null`; `book_max` das Kontingent (`0` = ohne). Demos und unbestätigte Registrierungen erscheinen nicht. `suspended` (2.23.0) sagt, seit wann es gesperrt ist (`0` = nicht gesperrt) |
| POST | `/api/admin/accounts` | `{q, after}` (2.23.0): dasselbe, nur Konten mit `q` im Namen oder in der E-Mail-Adresse |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` gibt (`true`) oder entzieht (`false`) die Rolle. `409`, wenn es das erste Konto oder der einzige Administrator ist |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` erstellt einen einmaligen Link zum Wählen eines Passworts → `200 {sent: true}`, wenn er per E-Mail gesendet wurde (`502`, wenn das scheitert), oder `200 {link, expires_at}`, wenn der Server keine E-Mail hat |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` schaltet für dieses Konto die Bestätigung in zwei Schritten aus (`409`, wenn es sie nicht nutzt) |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}` (2.23.0) sperrt das Konto (`true`) oder entsperrt es (`false`). `409`, wenn es Administrator ist |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}` (2.23.0) löscht das Konto mit allen Daten. `409`, wenn es Administrator ist |

## Buchhaltung {#contabilidad}

| Methode | Pfad | Beschreibung |
|---|---|---|
| GET | `/api/data` | Buchhaltung des Nutzers, mit Dezimalbeträgen und `ETag`. Sind die gespeicherten Daten beschädigt, `500` mit `code: "data_unreadable"`. Seit 2.17.0 lautet die Antwort `{data, etag}`, auf Wunsch komprimiert, und `304` mit `If-None-Match`. Nimm das `etag` aus dem Body: Ein komprimierender Proxy ändert den Header |
| PUT | `/api/data` | Speichert `{accounts, entries, seq, currency, budgets, recurring}` vollständig oder gar nicht (400, wenn etwas ungültig ist). Mit `If-Match` 409, wenn ein anderes Gerät vorher gespeichert oder (seit 2.16.1) die Daten gelöscht hat. `413` mit `code: "quota"`, wenn es `NEVERRED_USER_MAX_BYTES` überschreitet und das Buch wachsen lässt |
| DELETE | `/api/data` | `{current, code}`: Mit deinem Passwort löscht es deine Buchhaltungsdaten und deinen Verlauf; es bleibt eine Version „Vor dem Löschen“, die du wiederherstellen kannst (403, wenn das Passwort falsch ist) |
| GET | `/api/data/snapshots` | Versionsverlauf: Datum, Anlass und Größe |
| POST | `/api/data/snapshots` | `{reason: "import"}` speichert vor dem Importieren eine Kopie; seit 2.16.1 `{reason: "conflict"}` vor dem Lösen eines Konflikts. Mit `data` (2.17.0) werden diese Daten statt der vom Server gespeichert. Ist der Inhalt nicht lesbar oder größer als 10 MB, `400` (2.23.0) |
| POST | `/api/data/snapshots/<id>/restore` | `{code}`: stellt diese Version wieder her; verlangt `If-Match` und speichert vorher die aktuelle |
| GET | `/api/data/snapshots/<id>/download` | Lädt diese Version als JSON herunter |
| GET | `/api/diagnose` | Diagnose deiner Daten, nur lesend |
| POST | `/api/export-log` | Vermerkt einen manuellen Export (für die Erinnerung an die Sicherung) |

Beträge werden mit Ziffern und Dezimalpunkt geschrieben, mit höchstens zwei Nachkommastellen und bis `9999999999999.99`. Exponenten (`1e3`), Tausendertrennzeichen und größere Beträge erhalten eine 400.

Ist der Server mit anderen großen Büchern beschäftigt, antwortet er seit 2.23.0 mit `503` und `Retry-After`: Wiederhole die Anfrage nach so vielen Sekunden.

## Markt {#mercado}

| Methode | Pfad | Beschreibung |
|---|---|---|
| GET | `/api/market/status` | Gibt es einen eigenen Schlüssel? + Anzahl der Ticker + verbleibendes Tageskontingent |
| POST | `/api/market/key` | `{key}` speichert deinen persönlichen Alpha-Vantage-Schlüssel (er liegt nur auf dem Server) |
| DELETE | `/api/market/key` | Vergisst deinen Alpha-Vantage-Schlüssel |
| GET | `/api/market/tickers` | Deine Ticker mit letztem Schlusskurs und Tendenz (aus dem Cache, ohne Kontingent zu verbrauchen) |
| POST | `/api/market/tickers` | `{symbol}` fügt einen Ticker hinzu (prüft ihn und lädt seine Reihe; antwortet Alpha Vantage nicht, 429 „antwortet nicht“, ohne Kontingent zu verbrauchen) |
| PUT | `/api/market/order` | `{order}` speichert deine eigene Reihenfolge der Ticker (Liste deiner Symbole) |
| DELETE | `/api/market/tickers?symbol=X` | Entfernt einen Ticker |
| GET | `/api/market/history?symbol=X` | Tägliche Schlusskurse (~100 Handelstage; nicht bereinigt, die bereinigte ist Premium) + Min/Max/Veränderung + Dividenden/Splits (`&refresh=1` erzwingt den Download) |

## System und Telemetrie {#sistema}

| Methode | Pfad | Beschreibung |
|---|---|---|
| POST | `/api/ping` | `{tab}` Lebenszeichen des Tabs für das automatische Beenden (ohne Auth). Seit 2.16.1 auch `hidden` und `closing` (optional): `true`, wenn der Tab verborgen ist oder geschlossen wird. Antwortet mit `quit_when_idle` (2.17.0): Bei `false` sind keine weiteren Lebenszeichen nötig |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`. `disk` ist `"low"` bei weniger als 500 MB frei; im öffentlichen Dienst antwortet er dann mit `503` und `ok: false`. Mit `NEVERRED_BACKUP_DIR` sagt `backup` (2.17.0), wie die letzte Kopie verlief: `ok`, `failed` oder `pending`. Seit 2.18.0 sagt `mail`, ob er E-Mails senden kann, und in der Desktop-App `updates`, ob sie beim Öffnen nach Updates sucht. Seit 2.23.0 steht `backup` auch in der Desktop-App, mit `off`, wenn die automatischen Sicherungen ausgeschaltet sind, und `copies: true`, wenn sie sich einstellen lassen |
| POST | `/api/telemetry` | Erfasst die Nutzung der Funktionen (403 ohne Zustimmung; 400 bei einem Ereignis außerhalb des Katalogs oder einem dem Server vorbehaltenen wie `modo_*`, `so_*`, `libro_*` oder `cuenta_activa_dia`; seit 2.17.0 429 bei mehr als 2000 Ereignissen pro Konto und Tag) |
| GET | `/api/telemetry-consent` | Status der Telemetrie-Option |
| PUT | `/api/telemetry-consent` | `{enabled}` schaltet sie ein oder aus. Ausschalten löscht, was auf deinem Server gespeichert ist, nicht bereits Gesendetes |
| GET | `/api/telemetry-summary` | Deine auf diesem Server gespeicherten Ereignisse der letzten 30 Tage → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | Status der Übertragungen an den Empfänger: ob es ein Ziel gibt, die letzte erfolgreiche, die Fehler und der nächste Versuch |
| POST | `/api/telemetry-forward` | Sendet sofort, was aussteht → `200 {configured, pending, sent}` (403 in der Demo; 429, wenn vor weniger als einer Minute gesendet wurde) |
| PUT | `/api/updates` | `{enabled}` (2.18.0): ob die Desktop-App beim Öffnen nach Updates sucht. Gilt für die ganze Installation. `404` außerhalb der Desktop-App. Seit 2.23.0 nur für Administratoren (`403` mit `code: "admin"`) |
| GET | `/api/backups` | Automatische Sicherungen der Desktop-App (2.23.0), nur für Administratoren → `200 {enabled, folder, path, last, problem}`: der gewählte Ordner (`""` = der deiner Daten), wo sie liegen, das Datum der letzten (`0` = keine) und was nicht stimmt (`""`, `missing`, wenn der Ordner fehlt, oder `failed`). `404` außerhalb der Desktop-App oder mit `NEVERRED_BACKUP_DIR` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` speichert die Einstellung und antwortet dasselbe. Vorher legt es die fällige Sicherung an: Geht das nicht, `400` mit `code: "folder"`, und nichts ändert sich |
