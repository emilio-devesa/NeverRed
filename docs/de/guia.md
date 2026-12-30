---
layout: page
title: Anleitung
lang: de
ref: /guia/
permalink: /de/guia/
eyebrow: Dokumentation
description: Installation auf macOS, Windows und Linux, erste Schritte und ein Rundgang durch die Ansichten von NeverRed.
---

<div class="doc-grid">
  <a class="doc-card" href="#instalar-en-macos-primera-vez">
    <h3>macOS</h3>
    <p>Erster Start, Gatekeeper und die Abkürzung über das Terminal.</p>
    <span aria-hidden="true">Zum Abschnitt →</span>
  </a>
  <a class="doc-card" href="#instalar-en-windows-primera-vez">
    <h3>Windows</h3>
    <p>Installer ohne Administratorrechte, SmartScreen und portables ZIP.</p>
    <span aria-hidden="true">Zum Abschnitt →</span>
  </a>
  <a class="doc-card" href="#entrar">
    <h3>Erste Schritte</h3>
    <p>Anmelden, registrieren, die Demo ausprobieren und die doppelte Buchführung verstehen.</p>
    <span aria-hidden="true">Zum Abschnitt →</span>
  </a>
  <a class="doc-card" href="#diario">
    <h3>Journal und Hauptbuch</h3>
    <p>Buchungen, Filter, wiederkehrende Buchungen, CSV-Import und Salden je Konto.</p>
    <span aria-hidden="true">Zum Abschnitt →</span>
  </a>
  <a class="doc-card" href="#informes">
    <h3>Berichte und Werkzeuge</h3>
    <p>Bilanz, GuV, Budgets, Markt und Rechner.</p>
    <span aria-hidden="true">Zum Abschnitt →</span>
  </a>
  <a class="doc-card" href="#sincronizacion-entre-dispositivos">
    <h3>Synchronisierung</h3>
    <p>Status zwischen Geräten, Konflikte und Arbeiten ohne Verbindung.</p>
    <span aria-hidden="true">Zum Abschnitt →</span>
  </a>
  <a class="doc-card" href="#telemetria">
    <h3>Telemetrie</h3>
    <p>Was gesendet wird, wenn du zustimmst, an wen und wie du sie abschaltest.</p>
    <span aria-hidden="true">Zum Abschnitt →</span>
  </a>
</div>

## Installation auf macOS (erstes Mal) {#instalar-en-macos-primera-vez}

1. Lade das `.dmg` von den [Releases](https://github.com/emilio-devesa/NeverRed/releases) herunter (es funktioniert auf Intel und Apple Silicon), öffne es und zieh **NeverRed** in **Programme**.
2. Doppelklicke auf NeverRed. Da die App noch keine kostenpflichtige Apple-Signatur hat, blockiert macOS sie mit der Meldung **„NeverRed.app“ wurde nicht geöffnet**. Das ist kein Virus: Klicke auf **Fertig**.

   ![Gatekeeper-Warnung]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Alerta.png' | relative_url }})
3. Öffne **Systemeinstellungen → Datenschutz & Sicherheit**, scrolle zum Abschnitt Sicherheit, dort siehst du den Hinweis auf die Blockierung mit der Taste **Dennoch öffnen**. Klicke darauf und bestätige noch einmal.

   ![Dennoch öffnen unter Datenschutz & Sicherheit]({{ '/assets/screenshots/NeverRed-MacOS-Ajustes-Privacidad-y-seguridad.png' | relative_url }})

   ![Bestätigung]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Confirmación.png' | relative_url }})
4. Die App startet ihren Server und öffnet sich in deinem Browser. Das passiert nur beim ersten Mal.

Sie braucht **Python 3**. Öffnet sich die App nicht, installiere es von [python.org](https://www.python.org/downloads/) oder gib `xcode-select --install` im Terminal ein und öffne sie erneut.

Danach öffnet sich die App ganz normal. Spätere Updates kommen direkt über die App und erfordern diesen Schritt nicht noch einmal.

> **Abkürzung über das Terminal**: Wenn du die Schritte 2 und 3 überspringen willst, führe vor dem ersten Doppelklick einmal `xattr -cr /Applications/NeverRed.app` aus (das entfernt die Markierung als Download aus dem Internet).

## Installation auf Windows (erstes Mal) {#instalar-en-windows-primera-vez}

1. Lade `NeverRed-setup-*.exe` von den [Releases](https://github.com/emilio-devesa/NeverRed/releases) herunter und doppelklicke darauf. Der Assistent erscheint in der Sprache deines Windows (oder fragt dich, wenn er sie nicht hat) und **installiert ohne Administratorrechte** (für deinen Benutzer), mit Verknüpfungen im Startmenü und, wenn du sie ankreuzt, auf dem Desktop.
2. Öffne NeverRed über das Startmenü: Es startet seinen Server und öffnet sich in deinem Browser. Du musst weder Python noch sonst etwas installieren.
3. Beim ersten Start kann die SmartScreen-Warnung erscheinen (**„Der Computer wurde durch Windows geschützt“**). Das ist kein Virus: Klicke auf **Weitere Informationen → Trotzdem ausführen**. Das passiert nur beim ersten Mal. Das Programm hat absichtlich kein Authenticode-Zertifikat, so wie wir auch nicht mit einem Apple-Zertifikat signieren; die Integrität garantiert die Ed25519-Signatur, die jedes Release begleitet.

Deine Daten liegen in `%APPDATA%\NeverRed` und **bleiben erhalten**, falls du irgendwann deinstallierst (Apps und Features → NeverRed entfernt das Programm, nicht die Daten). Updates kommen direkt über die App.

Es gibt auch ein **portables ZIP** (`NeverRed-windows-*-portable.zip`), um sie ohne Installation in einem Ordner mitzunehmen; es braucht Python 3.12 auf dem Rechner (Start mit `NeverRed.bat`, Beenden mit `NeverRed-stop.bat`).

## Anmelden {#entrar}

Zuerst kommt die Anmeldung mit dem Kästchen **Beim nächsten Mal an mich erinnern**.
Darüber siehst du, wer die App in diesem Browser benutzt hat, mit Avatar, Name
und maskierter E-Mail (`dem***@...`): Ein Klick, und sie fragt nur noch nach dem Passwort.
Neu? Tab **Registrieren**. Neugierig? **Demo ausprobieren**, immer der letzte
Eintrag der Liste: Du kommst direkt mit 6 Monaten Beispieldaten hinein, ohne
Passwort. Jeder Besucher bekommt eine eigene Demo, die nach einigen Stunden gelöscht wird.

Nimm auf einem gemeinsam genutzten Computer das Häkchen bei **Beim nächsten Mal
an mich erinnern** weg. Seit 2.17.0 speichert der Browser dann weder deinen
Namen noch deine E-Mail-Adresse noch eine Kopie deines Buchs (nur Änderungen,
die noch nicht hochgeladen sind), und die Sitzung endet, wenn du ihn schließt.

Antwortet der Server nicht, öffnet **Offline arbeiten** die Kopie deines Buchs,
ohne nach dem Passwort zu fragen. Seit 2.18.0 geht das, wenn du dich in diesem
Browser mit **Beim nächsten Mal an mich erinnern** angemeldet, dich nicht
abgemeldet und die App in den letzten 30 Tagen mit Verbindung benutzt hast.
Deine Änderungen werden hochgeladen, sobald die Verbindung wieder da ist.

Die Taste mit Sonne oder Mond, auf der Anmeldeseite und in der Kopfzeile,
wechselt zwischen hellem und dunklem Design. Standardmäßig gilt das des
Systems; wählst du das andere, merkt es sich dieser Browser.

Seit 2.15.0 gibt es die App in zehn Sprachen: Spanisch, Galicisch, Englisch,
Portugiesisch, Deutsch, Französisch, Italienisch, Japanisch, Chinesisch und
Russisch. Standardmäßig nimmt sie die Sprache deines Browsers; du änderst sie
auf der Anmeldeseite oder im Menü deines Kontos → **Sprache**, und dein Konto
merkt sie sich auf allen deinen Geräten und für die E-Mails. Zahlen, Datumsangaben
und Monate folgen der gewählten Sprache. Deine Konten und Buchungen werden
nicht übersetzt: Das sind deine Daten.

## Erste Schritte {#primeros-pasos}

Seit 2.21.0 zeigt dir ein Rundgang in neun Schritten, wie du NeverRed mit deinem eigenen Buch benutzt, wenn du dich zum ersten Mal mit einem neuen Konto anmeldest. Eine Karte sagt, was zu tun ist, zeigt, wo, und dunkelt den Rest ab:

1. Deine Konten und ihre Anfangssalden.
2. Deine Ausgabenkategorien.
3. Eine Buchung zwischen zwei oder mehr Konten.
4. Das Journal.
5. Das Hauptbuch.
6. Die Berichte.
7. Die Budgets.
8. Der Markt und die Rechner.
9. Die übrigen Optionen im Menü deines Kontos.

Was du anlegst, wird in deinem Buch gespeichert, und danach geht der Rundgang zum nächsten Schritt weiter. Mit **Überspringen** lässt du einen Schritt aus, mit **Rundgang beenden** oder Escape hörst du auf. Wird er unterbrochen, geht er beim nächsten Mal an derselben Stelle weiter, auch auf einem anderen Gerät; beendest du ihn, öffnet er sich nicht mehr von selbst. Um ihn zu wiederholen, oder wenn du NeverRed schon benutzt hast, wähle **Erste Schritte** im [Menü deines Kontos](#tu-cuenta).

## Die Idee in 30 Sekunden {#la-idea-en-30-segundos}

Jede Bewegung wird **zweimal** mit demselben Betrag erfasst: einmal im **Soll** und einmal im **Haben**. Beispiel: Du bekommst 1.500 € → `Soll: Bank 1.500` / `Haben: Gehälter 1.500`. Geht etwas nicht auf, lässt NeverRed dich nicht speichern. Jeder Betrag erlaubt zwei Nachkommastellen und höchstens 9.999.999.999.999,99. Gib ihn ohne Tausendertrennzeichen ein, zum Beispiel 1234,56.

## Tabs {#pestanas}

Oben gibt es vier Tabs: **Start**, **Buchhaltung**, **Budgets** und **Werkzeuge**. Buchhaltung fasst Journal, Hauptbuch, Konten und Berichte zusammen und öffnet beim Zurückkehren das zuletzt benutzte. Mit den Pfeiltasten wechselst du zwischen den Tabs. Rechts: die Anzeigen für Synchronisierung und Ausgleich, die Design-Taste und das Menü mit deinem Namen (siehe [Dein Konto](#tu-cuenta)).

## Start {#inicio}

Überblick: Schnellzugriffe (neue Buchung, Gehalt, Ausgabe, Umbuchung) und darunter die Hinweise zu Sicherung und Budget. Danach die Kennzahlen (Reinvermögen, Vermögen, Verbindlichkeiten und Ergebnis des Monats) mit ihrer Veränderung zum Vormonat; das Ergebnis wird mit dem Vormonat bis zum selben Tag verglichen. Darunter das Diagramm Einnahmen und Ausgaben (6 Monate) mit der Sparquote des Monats, **Wohin geht das Geld?** (die Ausgaben des Monats nach Kategorie, mit einem Strich beim Durchschnitt der drei vorherigen Monate bis zum selben Tag), und ganz unten die letzten Buchungen, jede mit Soll und Haben und einer Taste **Bearbeiten**, neben der Bilanzgleichung live mit der Erklärung der doppelten Buchführung. Hast du seit mehr als 30 Tagen keine Sicherung exportiert, siehst du eine Erinnerung mit direkter Taste (Exportieren zählt als erledigt). Seit 2.22.0 schlagen die Schnellzugriffe die Konten mit den kleinsten Nummern vor (570 und 700, 600 und 570 …) und merken sich in diesem Browser die, die du beim Speichern verwendest (ohne **Beim nächsten Mal an mich erinnern** nur, bis du die Seite schließt).

## Journal {#diario}

Das Buch aller deiner Buchungen: anlegen (mit beliebig vielen Zeilen), bearbeiten, **duplizieren**, als **↻ Monatlich** markieren, löschen und suchen. Sie werden Monat für Monat angezeigt, mit **‹ Vorheriger Monat / Nächster Monat ›** über der Liste (50 auf einmal, mit der Taste **Mehr anzeigen**, wenn es mehr gibt). Wählst du einen Zeitraum **Von/Bis** (auch über Monate hinweg), wird die Monatsnavigation ausgeblendet und der Titel zeigt den Zeitraum; **Zurück zum laufenden Monat** hebt den Filter auf. Mit der Taste **CSV importieren** holst du Bewegungen von der Bank (`datum;beschreibung;betrag`): Die App erkennt Trennzeichen, Zeichenkodierung, Datumsangaben und Spalten und zeigt vor dem Speichern die Summen, die Zeilen, die sie nicht versteht, und mögliche Duplikate.

Darunter liegen die **Wiederkehrenden Buchungen**: monatliche Vorlagen (Gehalt, Miete) und die Taste **Ausstehende erzeugen**, die anlegt, was fehlt, ohne etwas doppelt zu erzeugen.

Hast du NeverRed über den Browser installiert, halte das Symbol gedrückt (am Computer: Rechtsklick) und wähle **Neue Buchung** (seit 2.23.0; iPhone und iPad lassen das nicht zu).

## Hauptbuch {#mayor}

Bewegungen und laufender Saldo jedes Kontos, mit seiner Natur (**Soll**: Vermögen/Aufwand; **Haben**: Verbindlichkeiten/Eigenkapital/Ertrag) und einem Textfilter. Beim Öffnen erscheint das Konto mit den meisten Bewegungen. Bei Vermögen und Verbindlichkeiten zeigt ein Diagramm den Verlauf des Saldos; tippe oder zeige darauf, um den Saldo jedes Tages zu sehen. Der Link **Monatsansicht** zeigt einen Monat mit seiner Navigation (‹ Vorheriger Monat / Nächster Monat ›) und einer Zeile mit dem **Anfangssaldo**; **Gesamtansicht** bringt dich zur vollständigen Liste zurück.

## Konten {#cuentas}

Dein Kontenplan in 5 Arten. Lege Konten an, bearbeite oder archiviere sie: Archivieren blendet das Konto in den Auswahllisten aus, sein Saldo zählt aber in allen Berichten weiter. Bearbeitest oder duplizierst du eine Buchung mit einem archivierten Konto, bleibt es erhalten und wird als „archiviert“ markiert. Seit 2.21.0 kannst du beim Anlegen eines Vermögens- oder Verbindlichkeitskontos seinen **Anfangssaldo** angeben: wie viel heute da ist oder wie viel du heute schuldest. Er wird als Buchung mit dem heutigen Datum gegen „Startkapital“ gespeichert. Hat das Konto noch keine Buchungen, kannst du ihn auch beim Bearbeiten angeben.

## Berichte {#informes}

Oben Bilanz und GuV nebeneinander. Darunter **Von den Einnahmen zum Sparen** (jede Ausgabe des Monats von den Einnahmen abgezogen bis zu dem, was übrig bleibt, mit eigener Monatsauswahl), die **Sparquote** der letzten 12 Monate und die **Ausgaben pro Tag** der letzten 26 Wochen (tippe auf einen Tag, um seinen Betrag zu sehen; auch als Tabelle, nach Tagen und Wochen). Danach **Entwicklung des Vermögens** und **Entwicklung der Verbindlichkeiten** (täglicher Saldo über ~180 Tage plus Summe, mit Wert unter dem Zeiger und Tabelle der Monatsenden) und die **Summen- und Saldenliste** (als CSV herunterladbar): Die drei Karten lassen sich einklappen, damit die Seite übersichtlicher bleibt. Der Link **Monatsansicht** beim Ergebnis zeigt einen Monat mit seiner Navigation (‹ Vorheriger Monat / Nächster Monat ›); **Zurück zur kumulierten Ansicht** bringt die Summe zurück.

## Budgets {#presupuestos}

Ein eigener Tab mit den **Budgets des Monats**: Setze für jedes Aufwandskonto ein Limit, und du wirst bei 80 % und beim Überschreiten gewarnt. Ein Strich auf jedem Balken markiert, wie viel vom Monat schon vergangen ist: Geht der Balken darüber hinaus, bist du dem Tempo voraus, wenn man gleichmäßig verteilte Ausgaben annimmt (eine Miete am Monatsanfang zieht ihn nach vorn). Die Warnungen erscheinen auch auf Start, mit den Worten „Nahe am Limit“ oder „Überschritten“; der Balken eines überschrittenen Budgets ist gestreift.

## Werkzeuge {#herramientas}

Drei Hilfsmittel, die deine Buchhaltung nicht anrühren.

**Markt**: Füge Ticker börsennotierter Werte hinzu (AAPL, GOOG, AIR.MC…) und sieh ihr Diagramm der letzten Monate in Grün (steigend), Rot (fallend) oder Weiß (seitwärts), mit Hoch, Tief und Veränderung im Zeitraum; der Name jedes Tickers verlinkt auf seine Seite bei Yahoo Finance. Dafür brauchst du deinen **kostenlosen Alpha-Vantage-Schlüssel** (25 Abfragen/Tag): Du bekommst ihn in einer Minute unter [alphavantage.co/support](https://www.alphavantage.co/support/) und fügst ihn unten im Tab ein. Jeder Nutzer speichert seinen eigenen; die App zeigt dir, wie viel Tageskontingent noch übrig ist, und speichert jede Reihe 24 h im Cache, um es zu schonen. Die Ticker lassen sich per Ziehen (oder mit ↑/↓) umsortieren, und die Reihenfolge bleibt erhalten. Wenn etwas schiefgeht, sagt dir die Meldung, ob es an der Verbindung, an der Abfragerate oder am Tageskontingent liegt.

**Kreditrechner**: Betrag, Sollzins pro Jahr, Jahre, Verzinsung (täglich, monatlich, vierteljährlich, halbjährlich oder jährlich) und Ratenrhythmus → Annuitätenrate, Gesamtbetrag, Zinsen und Effektivzins, mit gestapeltem Jahresdiagramm (Tilgung/Zinsen) und Tabelle Jahr für Jahr. Unter **Tilgungsfreie Zeit, Gebühren und Sondertilgungen**: tilgungsfreie Monate, Bearbeitungs- und Vorfälligkeitsgebühren, Sondertilgungen (mit niedrigerer Rate oder kürzerer Laufzeit) und vollständige Ablösung in einem bestimmten Monat.

**Anlagerechner**: Startkapital, Sparbeitrag (mit Rhythmus und Zeitpunkt), jährliche Rendite, Verzinsung und Jahre → eingezahlt, Endwert und Gewinn mit Zinseszins, mit gestapeltem Jahresdiagramm und Tabelle Jahr für Jahr. Unter **Erhöhung der Einzahlungen, Entnahmen, Gebühren, Steuern und Inflation**: jährliche Erhöhung, Entnahmen, Verwaltungsgebühr, Steuer auf den Gewinn und Inflation.

Beide rechnen bei jeder Änderung von selbst neu (auch mit der Eingabetaste oder der Taste **Berechnen**). Es sind Schätzungen.

Alles wird in deinem Browser berechnet: Nichts wird gespeichert oder gesendet.

## Dein Konto {#tu-cuenta}

Die Taste mit deinem Namen oben rechts öffnet das Menü deines Kontos. Ganz oben wiederholt **Erste Schritte** den [Rundgang](#primeros-pasos). Unter **Konto**: Namen, E-Mail-Adresse oder Passwort ändern, die [Bestätigung in zwei Schritten](#dos-pasos), die Sprache, aktive Sitzungen mit Browser und System ansehen (und die anderen beenden), die Telemetrie und in der Desktop-App **Beim Öffnen nach Updates suchen**. Ist dein Konto Administrator, auch [**Benutzerkonten verwalten**](#administrar-cuentas). Unter **Daten**: Exportieren, Importieren, Verlauf, Währung und die [automatischen Sicherungen](#copias-automaticas) der Desktop-App. Abgesetzt und in Rot die **Aktionen, die Daten löschen**: alles löschen oder dein Konto mit allen Daten entfernen. **Abmelden** beendet die Sitzung. Das Menü schließt sich mit Escape oder einem Tipp daneben. Passwort vergessen? Der Wiederherstellungslink von der Anmeldeseite kommt per E-Mail, und nur, wenn der Server SMTP eingerichtet hat (`NEVERRED_SMTP_*`, siehe [Betrieb]({{ '/de/despliegue/' | relative_url }}#variables)). Die Desktop-App kann ihn nicht senden: Folge den Schritten im [nächsten Abschnitt](#recuperar-sin-correo).

Seit 2.23.0 gibst du bei **E-Mail ändern** die neue Adresse und dein Passwort ein (und deinen Code, wenn du die Bestätigung nutzt). Sendet der Server E-Mails, kommt ein Code an die neue Adresse, und nichts ändert sich, bis du ihn eingibst; die bisherige Adresse wird benachrichtigt.

Ebenfalls seit 2.23.0 bekommst du, wenn der Server E-Mails sendet, eine Nachricht, sobald sich dein Passwort, deine E-Mail-Adresse, deine Bestätigung in zwei Schritten oder deine Wiederherstellungscodes ändern, dein Konto gelöscht wird oder sich jemand mit einem neuen Browser anmeldet. Warst du das nicht, ändere dein Passwort: Alle anderen Sitzungen werden beendet.

Ein Passwort hat mindestens 8 Zeichen. Seit 2.23.0 kannst du keines wählen, das zuerst ausprobiert wird: die häufigsten, eine Tastenreihe, etwas Wiederholtes, deinen Namen oder deine E-Mail-Adresse. Drei oder vier Wörter hintereinander sind ein gutes.

## Passwort ohne E-Mail zurücksetzen {#recuperar-sin-correo}

Ist ein anderes Konto dieser Installation Administrator, kann es dir den Link unter [Benutzerkonten verwalten](#administrar-cuentas) erstellen (seit 2.22.0). Sonst folge diesen Schritten.

Die Desktop-App kann keine E-Mails senden, aber seit 2.18.0 kann sie den Link in eine Datei auf deinem Computer schreiben:

1. Beende NeverRed, warte eine halbe Minute, bis es ganz beendet ist, und öffne es mit `NEVERRED_DEBUG=1`:
   - macOS, im Terminal: `NEVERRED_DEBUG=1 /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_DEBUG=1 ./NeverRed-X.Y.Z.AppImage`
   - Windows, in der **Eingabeaufforderung**: zuerst `set NEVERRED_DEBUG=1`, dann `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Wähle auf der Anmeldeseite **Passwort vergessen?**, gib die E-Mail-Adresse deines Kontos ein und drücke **Link senden**.
3. Öffne `server.log` und kopiere den Link mit `#reset=` in den Browser. Er gilt eine Stunde und nur einmal. Die Datei liegt in `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) oder `%APPDATA%\NeverRed` (Windows).
4. Gib das neue Passwort ein, beende NeverRed und öffne es wie gewohnt.

## Bestätigung in zwei Schritten {#dos-pasos}

Seit 2.20.0 kannst du zusätzlich zum Passwort einen 6-stelligen Code verlangen, der auf deinem Handy erscheint und alle 30 Sekunden wechselt: So kommt niemand allein mit deinem Passwort hinein. Sie wird beim Erstellen des Kontos angeboten und, wenn du schon eines hattest, bei der nächsten Anmeldung. **Jetzt nicht** verschiebt sie auf später; einschalten kannst du sie jederzeit im Menü deines Kontos → **Bestätigung in zwei Schritten**. Auf einem öffentlichen Server ist sie Pflicht.

1. Installiere auf dem Handy eine Authenticator-App: Google Authenticator, Microsoft Authenticator, Aegis…
2. Scanne damit den QR-Code. Ist NeverRed auf demselben Handy geöffnet, nutze **Kannst du ihn nicht scannen?**.
3. Gib die 6 Ziffern ein und drücke **Aktivieren**. Die anderen Sitzungen werden beendet.
4. Bewahre die zehn **Wiederherstellungscodes** außerhalb des Handys auf. Mit jedem kannst du dich einmal ohne die App anmelden, und sie werden nicht noch einmal angezeigt.

Ein Code wird auch verlangt, um alles zu löschen, das Konto zu löschen, das Passwort zu ändern oder eine Version wiederherzustellen. Jeder Code gilt nur einmal: Für zwei Dinge nacheinander warte auf den nächsten. Wird ein richtiger Code nicht angenommen, prüfe, ob die Uhren von Handy und Computer stimmen.

An derselben Stelle kannst du das **Handy wechseln**, **Neue Wiederherstellungscodes** erstellen oder die **Bestätigung ausschalten**.

## Ohne Handy und Codes anmelden {#sin-movil}

Ohne Handy meldest du dich mit einem Wiederherstellungscode an: Wenn der Code verlangt wird, drücke **Wiederherstellungscode verwenden**. Hast du auch die nicht und NeverRed läuft auf deinem Computer:

1. Beende NeverRed, warte eine halbe Minute, bis es ganz beendet ist, und öffne es mit `NEVERRED_2FA_OFF` und der E-Mail-Adresse deines Kontos:
   - macOS, im Terminal: `NEVERRED_2FA_OFF=du@beispiel.de /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_2FA_OFF=du@beispiel.de ./NeverRed-X.Y.Z.AppImage`
   - Windows, in der **Eingabeaufforderung**: zuerst `set NEVERRED_2FA_OFF=du@beispiel.de`, dann `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Melde dich mit deinem Passwort an, das sich nicht ändert.
3. Beende NeverRed und öffne es wie gewohnt. Im Menü deines Kontos kannst du sie wieder einschalten.

Läuft NeverRed auf einem Server, wende dich an die Person, die ihn verwaltet. Seit 2.22.0 kann sie die Bestätigung unter [Benutzerkonten verwalten](#administrar-cuentas) ausschalten. **Passwort vergessen?** schaltet sie nicht aus.

## Benutzerkonten verwalten {#administrar-cuentas}

Seit 2.22.0 ist das erste Konto jeder Installation **Administrator** (gab es schon mehrere, das älteste). In seinem Menü steht **Benutzerkonten verwalten**: die Liste aller Konten mit Name, E-Mail-Adresse, belegtem Speicherplatz und der Angabe, ob sie die Bestätigung in zwei Schritten nutzen. Seit 2.23.0 kann man nach Name oder E-Mail-Adresse suchen. Von der Buchhaltung der anderen ist nichts weiter zu sehen. Für jedes Konto gibt es:

- **Zum Administrator machen** oder **Zum Standardkonto machen**. Dem ersten Konto kann die Rolle nicht entzogen werden.
- **Passwort zurücksetzen**: erstellt einen Link, um ein neues zu wählen. Er gilt eine Stunde und nur einmal. Sendet der Server E-Mails, bekommt ihn diese Person; sonst, wie in der Desktop-App, wird er angezeigt, damit du ihn weitergeben kannst.
- **Bestätigung ausschalten**: für alle, die weder ihr Handy noch ihre Codes haben.
- **Sperren** (seit 2.23.0): beendet die Sitzungen des Kontos und lässt keine Anmeldung mehr zu. Die Daten bleiben unangetastet, und **Entsperren** macht es rückgängig.
- **Löschen** (seit 2.23.0): löscht das Konto und seine gesamte Buchhaltung, zum Beispiel auf Wunsch einer Person, die sich nicht mehr anmelden kann. Das lässt sich nicht rückgängig machen.

Jede Änderung verlangt das Passwort der Person, die sie vornimmt, und ihren Code, wenn sie die Bestätigung nutzt. Ist E-Mail eingerichtet, wird die andere Person benachrichtigt. Das einzige Administratorkonto lässt sich nicht löschen, solange es andere Konten gibt. Administratoren lassen sich weder sperren noch löschen: Mach sie vorher zu Standardkonten.

Betreibst du einen Server, lies unter Betrieb, [was beim ersten Konto zu tun ist]({{ '/de/despliegue/' | relative_url }}#primera-cuenta).

## Synchronisierung zwischen Geräten {#sincronizacion-entre-dispositivos}

Die Synchronisierungsanzeige in der Kopfzeile zeigt den Status: ✓ synchronisiert, ● wird hochgeladen, ⚠ prüfen. Bearbeitest du an zwei Stellen gleichzeitig, warnt dich die App, und du wählst: diese Daten neu laden oder deine behalten. Der Hinweis sagt, wie viele Buchungen sich in jeder Kopie unterscheiden, und die verworfene kommt vorher in den [Verlauf](#historial). Und wenn auf einem anderen Gerät alles gelöscht wurde, fragt dich die App, bevor sie deine Kopie wieder hochlädt. Seit 2.23.0 siehst du beim Zurückkehren zur App, was du auf einem anderen Gerät geändert hast.

Antwortet der Server beim Anmelden nicht, bietet die Anmeldeseite **Verbindung erneut versuchen** und **Offline arbeiten** an ([wann das geht](#entrar)). Bricht die Verbindung während der Arbeit ab, sagt es ein Hinweis, deine Änderungen bleiben in diesem Browser, und die App sucht alle 20 Sekunden nach dem Server und lädt sie hoch, sobald die Verbindung wieder da ist. Hat sich das Buch auch anderswo geändert, fragt sie dich vorher: Deine Daten werden nie von selbst ersetzt. Meldest du dich mit nicht synchronisierten Änderungen ab, warnt sie dich.

## Verlauf und Sicherungen {#historial}

Die Gruppe **Daten** im Menü deines Kontos enthält Exportieren, Importieren und **Verlauf**, der die auf dem Server gespeicherten Versionen zeigt: höchstens eine automatische pro Stunde, eine beim Importieren, eine von der Kopie, die du in einem Konflikt verwirfst, und eine vor dem Wiederherstellen. Du kannst sie herunterladen oder wiederherstellen. Die letzten 20 werden aufbewahrt (5 MB pro Nutzer) oder weniger, wenn dem Server der Platz für den Verlauf ausgeht. **Alles löschen** fragt nach deinem Passwort und löscht sie alle bis auf eine Kopie dessen, was du löschst, falls du es dir anders überlegst. Trotzdem ersetzen sie keine Sicherung: Exportiere dein JSON ab und zu.

Werden deine gespeicherten Daten beschädigt, erklärt die App das und bietet an, die letzte gültige Version wiederherzustellen. Importierst du eine ungültige Datei, ändern sich deine Daten nicht. Enthält sie doppelte Buchungsnummern, nummeriert die App diese neu, und die Zusammenfassung sagt, wie viele.

## Automatische Sicherungen (Desktop-App) {#copias-automaticas}

Seit 2.23.0 speichert die Desktop-App an jedem Tag, an dem sie benutzt wird, eine Sicherung aller Konten im Ordner `backups` deiner Daten und behält die letzten 14. Im Menü deines Kontos → **Automatische Sicherungen** kann ein Administrator einen anderen Ordner wählen, am besten auf einem anderen Laufwerk oder in deiner Cloud, oder sie ausschalten. Dort hat jeder Computer seinen eigenen. Fehlt der Ordner, sagt es die App unter „Start“. Sie sind nicht verschlüsselt: Wer den Ordner öffnen kann, kann sie lesen.

## Eine automatische Sicherung wiederherstellen {#recuperar-copia}

Die Sicherung enthält alle Konten, wie sie an diesem Tag waren; später Gebuchtes fehlt. Willst du nur etwas Eigenes rückgängig machen, sieh zuerst im **Verlauf** nach.

1. Schließe NeverRed und warte eine halbe Minute, bis es beendet ist.
2. Benenne im Ordner deiner Daten `neverred.db` in `neverred-vorher.db` um, ebenso `neverred.db-wal` und `neverred.db-shm`, falls vorhanden. Er heißt `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) oder `%APPDATA%\NeverRed` (Windows).
3. Kopiere die gewünschte Sicherung dorthin, zum Beispiel `backups/neverred-20261230-101500.db` (Jahr, Monat, Tag und Uhrzeit), und nenne sie `neverred.db`.
4. Öffne NeverRed und melde dich mit der E-Mail-Adresse und dem Passwort von diesem Tag an. Meldet die App zwei Versionen, wähle **Diese Daten neu laden**.

Auf einem anderen Computer verlangt die Bestätigung in zwei Schritten einen Wiederherstellungscode, und der Alpha-Vantage-Schlüssel muss neu eingegeben werden.

## Telemetrie (optional) {#telemetria}

Sie ist **aus**, bis du zustimmst. Tust du das, wird erfasst, wie oft du jede Funktion nutzt und zu welcher Uhrzeit, die App-Version, das Betriebssystem und die Zahl der Sendungen. Seit 2.13.0 werden außerdem fehlgeschlagene Speichervorgänge und Importe (nur die Art des Fehlers), Lade- und Speicherzeiten in Stufen, deine ersten Schritte (Willkommen, erstes Konto, erste Buchung, erste Sicherung), die Buchungen der Demo getrennt, die Installationsart (Desktop, Docker oder Server), die Hauptversion des Systems, die aktiven Konten pro Tag und die Größe des Buchs in Stufen gezählt. Seit 2.15.0 zusätzlich die Sprache der Oberfläche und das ungefähre Land, das der Empfänger aus der IP-Adresse jeder Sendung ableitet, ohne die Adresse zu speichern. Niemals Beträge, Texte, Namen, E-Mails oder Fehlermeldungen.

In den offiziellen Paketen werden diese Daten mit einer zufälligen, festen Kennung deiner Installation an die Person gesendet, die NeverRed pflegt: Sie sind pseudonym, nicht anonym. Sie werden unbefristet gespeichert, um zu vergleichen, wie NeverRed von einem Jahr zum nächsten genutzt wird. Aus dem Quellcode oder mit Docker gibt es keinen Empfänger, und nichts verlässt deinen Server.

Du kannst es im Menü deines Kontos → **Telemetrie** ändern. Beim Abschalten wird gelöscht, was auf deinem Rechner gespeichert ist, aber bereits Gesendetes bleibt beim Empfänger. Seit 2.9.2 wird erneut gefragt, wer zugestimmt hatte, weil jetzt besser erklärt wird, was gesendet wird, und noch einmal in 2.13.0 und 2.15.0, weil mehr Daten gesendet werden. Bis du antwortest, wird nichts erfasst.

## Die App schließen (macOS und Windows) {#cerrar-la-app}

Auf macOS lebt NeverRed im Dock, solange es geöffnet ist. Beendest du es (cmd+Q oder Rechtsklick → Beenden), stoppt der Server, ohne im Hintergrund etwas laufen zu lassen. Unter Windows schließt du das Browserfenster: In deinem Benutzerkonto läuft dann nichts weiter. Auf beiden Systemen fährt alles in etwa 20 Sekunden von selbst herunter, wenn du den **letzten Tab** von NeverRed im Browser schließt. Deine anderen Tabs sind nicht betroffen.

## Wenn Port 8000 belegt ist {#puerto}

Seit 2.18.0 öffnet sich die Desktop-App auf dem ersten freien Port bis 8009, wenn ein anderes Programm Port 8000 benutzt. Der Browser speichert für jeden Port getrennt (das gewählte Design und die Kopie zum Offline-Arbeiten); deine Daten sind immer dieselben.

## Updates (alle Plattformen) {#actualizaciones}

Beim Öffnen prüft die App, ob es eine neue Version gibt: Du siehst den Systemdialog mit den Änderungen und drei Optionen: **Installieren** (lädt herunter, ersetzt und öffnet sich neu), **Version überspringen** oder **Später**.

Dafür fragt die App bei GitHub nach, das deine IP-Adresse sieht, aber keine deiner Daten; bei schlechter Verbindung wartet sie höchstens 6 Sekunden. Seit 2.18.0 kannst du das im Menü deines Kontos → **Beim Öffnen nach Updates suchen** ausschalten: Es gilt für alle, die diese Installation benutzen, und seit 2.23.0 kann es nur ein Administrator ändern.
