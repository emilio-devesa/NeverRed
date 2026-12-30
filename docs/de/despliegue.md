---
layout: page
title: Betrieb
lang: de
ref: /despliegue/
permalink: /de/despliegue/
eyebrow: Dokumentation
description: Docker, VPS mit Python, Umgebungsvariablen und Sicherungen.
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">Kopieren</button>
    </header>
    <p>Das Image wird mit jedem Release auf GHCR veröffentlicht. Die Datenbank bleibt im Volume <code>neverred-data</code> erhalten.</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Eigener Server</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Kopieren</button>
    </header>
    <p>Starte den Server mit Python und veröffentliche ihn nur über HTTPS, hinter Caddy oder mit direktem TLS.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

Das Image baut und veröffentlicht der Release-Workflow zu jedem Tag (`ghcr.io/emilio-devesa/neverred:2.23.0`). `:2.23` und `:latest` zeigen erst auf dieses Image, wenn das Release veröffentlicht ist. Du kannst auch die mitgelieferte `compose.yaml` nutzen: `docker compose up -d --build`. Die Datenbank bleibt im Volume erhalten.

Seit 2.19.0 läuft das Image auch auf `arm64` (Raspberry Pi und ARM-Server mit 64-Bit-System). Mit `compose.yaml` darf der Container außerdem nur in `/data` und `/tmp` schreiben und belegt höchstens 512 MB Speicher (`mem_limit`): Liegen die Sicherungen oder der Schlüssel in einem anderen Ordner, binde ihn als Volume ein. Bei einem öffentlichen Dienst, wo viele große Bücher gleichzeitig gespeichert werden können, erhöhe dieses Limit auf 1 GB.

Das Beispiel lauscht nur auf deinem Rechner. Für den Zugriff von einem anderen setze einen Proxy mit TLS davor: Öffne den Port nicht unverschlüsselt. Lass den Port auch hinter Caddy auf `127.0.0.1`: Im ganzen Netz veröffentlicht, wäre er unverschlüsselt und an Caddy (und `ufw`) vorbei erreichbar.

## Klassischer VPS {#vps}

Liefere immer über **HTTPS** aus: hinter Caddy mit automatischem TLS (Beispiel in `Caddyfile`) oder mit direktem TLS über `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## Das erste Konto {#primera-cuenta}

Seit 2.22.0 ist das erste angelegte Konto der Administrator, und die Rolle kann ihm nicht entzogen werden: Lege es selbst an, bevor du jemandem die Adresse gibst. Ist auf einem Server, den du schon hattest, das älteste nicht deins, starte ihn einmal mit `NEVERRED_ADMIN` und der E-Mail-Adresse deines Kontos; das erste bleibt ebenfalls Administrator. [Was es kann]({{ '/de/guia/' | relative_url }}#administrar-cuentas).

## Umgebungsvariablen {#variables}

| Variable | Standard | Wofür |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Adresse und Port |
| `NEVERRED_DB` | `backend/neverred.db` | Pfad der Datenbank (`/data/neverred.db` in Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | Direktes HTTPS |
| `NEVERRED_SESSION_DAYS` | `30` | Gültigkeit der Sitzungen |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Ablauf bei Inaktivität |
| `NEVERRED_TRUST_PROXY` | — | `1` nur, wenn dein Proxy (Caddy, nginx) vertrauenswürdig ist und niemand den Server an ihm vorbei erreichen kann: Dann gilt das Rate-Limit für die echte IP, den letzten Wert von `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = Latenzmetriken pro Anfrage (JSON auf der Konsole); `NEVERRED_LOG_FILE` schreibt sie in eine Datei. Ohne Inhalte und ohne `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Server-Schlüssel für Werkzeuge → Markt (jeder Nutzer kann auch seinen eigenen speichern) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = beendet den Server, wenn der letzte Tab geschlossen wird (Modus `.app` auf macOS) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Sekunden zwischen dem Schließen des letzten Tabs und dem Beenden des Servers |
| `NEVERRED_NO_UPDATE` | — | `1` = die Desktop-App sucht nicht nach Updates und blendet diese Einstellung aus |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Schutz vor Brute Force, pro IP und pro Aktion (anmelden, registrieren, Passwort wiederherstellen …). Ein IPv6-Netz /64 zählt als ein Client |
| `NEVERRED_BACKUP_DIR` | — | Ordner, in dem der Server täglich eine Kopie der Datenbank anlegt (behält 14). Am besten außerhalb des Volumes oder der Platte der Datenbank. Seit 2.17.0 prüft er jede Kopie, bevor er sie übernimmt. In der Desktop-App hat sie Vorrang vor der Einstellung **Automatische Sicherungen** (2.23.0) |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | E-Mails des Kontos: Wiederherstellung, Bestätigung und seit 2.23.0 Sicherheitsnachrichten. Ohne SMTP wird keine gesendet. Port 587 (STARTTLS) oder seit 2.23.0 465 (von Anfang an verschlüsselt) |
| `NEVERRED_DEBUG` | — | `1` = ohne SMTP wird der Wiederherstellungslink auf der Konsole angezeigt. Nur für den lokalen Gebrauch |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Links in den E-Mails |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = öffentlicher Dienst: E-Mail vor dem Erstellen des Kontos bestätigen, Bedingungen annehmen, verpflichtende Bestätigung in zwei Schritten (2.20.0) und Kontingent pro Buch. Zum Starten sind SMTP und `NEVERRED_APP_URL` nötig |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | Seit 2.23.0 die Angaben zum Anbieter des Dienstes für die Datenschutzerklärung und die Bedingungen: Name, Steuernummer, Anschrift, Kontakt, Anbieter und Land des Hostings und des E-Mail-Versands sowie die Tage, die das Besuchsprotokoll und die Sicherungen aufbewahrt werden. Mit `NEVERRED_VERIFY_EMAIL=1` weist der Server beim Start auf fehlende hin |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | Neue Konten pro IP und Tag mit `NEVERRED_VERIFY_EMAIL=1` (`0` = kein Limit). Erhöhe es, wenn viele Nutzer dieselbe IP teilen |
| `NEVERRED_USER_MAX_BYTES` | `0` (5 MB mit `NEVERRED_VERIFY_EMAIL=1`) | Maximale Größe des Buchs jedes Nutzers. Ein Speichern darüber wird nur abgelehnt, wenn es das Buch wachsen lässt |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | Seit 2.17.0: MB, die der Versionsverlauf des ganzen Servers belegen darf (`0` = ohne Grenze). Darüber werden die ältesten Versionen des Nutzers entfernt, der am meisten belegt, nie die letzte eines Nutzers |
| `NEVERRED_INACTIVE_DAYS` | `0` (nie) | Tage ohne Anmeldung, nach denen per E-Mail gewarnt wird; das Konto wird 30 Tage später gelöscht, wenn sich niemand anmeldet. Gilt nicht für Administratoren (2.22.0) und gesperrte Konten (2.23.0) |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | `secret.key` neben der Datenbank | Schlüssel, der in der Datenbank die Alpha-Vantage-Schlüssel und seit 2.20.0 die der Bestätigung in zwei Schritten verschlüsselt. Bewahre ihn außerhalb des Volumes der Sicherungen auf und sichere ihn getrennt: Ohne ihn hilft beim Anmelden nur ein Wiederherstellungscode |
| `NEVERRED_2FA_OFF` | — | Seit 2.20.0 die E-Mail-Adresse des Kontos, dessen Bestätigung in zwei Schritten beim Start ausgeschaltet wird. Entferne die Variable danach. [Wann du sie brauchst]({{ '/de/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | Seit 2.22.0 die E-Mail-Adresse des Kontos, das beim Start Administrator wird, wenn das erste nicht deins ist. Entferne die Variable danach. [Das erste Konto](#primera-cuenta) |
| `NEVERRED_VERSION` | (aus `backend/config.py`) | Überschreibt die Version, die `/api/health` meldet; besser nicht anfassen |

Seit 2.15.0 gehen die E-Mails des Kontos in der Sprache jedes Nutzers hinaus (auf Spanisch, wenn er keine gewählt hat).

## Telemetrie {#telemetria}

Ein aus dem Quellcode oder mit Docker gestarteter Server hat keinen Telemetrie-Empfänger: Er sendet nichts. Die offiziellen Desktop-Pakete bringen einen mit, kontaktieren ihn aber erst, wenn jemand in der Installation zustimmt. Mehr dazu in der [Anleitung]({{ '/de/guia/' | relative_url }}#telemetria).

## Sicherungen {#copias}

```bash
python3 backend/backup.py   # backend/backups/, behält die letzten 14
```

Automatisiere sie jede Nacht per cron (siehe Kopf des Skripts) oder lass den Server das mit `NEVERRED_BACKUP_DIR` erledigen. In Docker lässt du diesen Ordner auf ein zweites Volume oder einen Ordner des Hosts zeigen: Im Volume der Datenbank ginge er mit ihr verloren. Die App exportiert JSON auch von Hand.

Der Versionsverlauf der App ersetzt diese Sicherungen nicht: Er liegt in derselben Datenbank.

Bis 2.22.0 konnten gelöschte Daten in der Datenbank und in danach erstellten Sicherungen verbleiben (mit Docker nicht). Seit 2.23.0 werden sie überschrieben, und der erste Start bereinigt die Reste: Dafür muss auf der Festplatte doppelt so viel Platz frei sein, wie die Datenbank belegt. Alte Sicherungen ändern sich nicht: Lösche die, die du nicht mehr brauchst.
