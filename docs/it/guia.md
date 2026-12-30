---
layout: page
title: Guida all’uso
lang: it
ref: /guia/
permalink: /it/guia/
eyebrow: Documentazione
description: Installazione su macOS, Windows e Linux, primi passi e giro delle schermate di NeverRed.
---

<div class="doc-grid">
  <a class="doc-card" href="#instalar-en-macos-primera-vez">
    <h3>macOS</h3>
    <p>Prima apertura, Gatekeeper e scorciatoia dal Terminale.</p>
    <span aria-hidden="true">Vai alla sezione →</span>
  </a>
  <a class="doc-card" href="#instalar-en-windows-primera-vez">
    <h3>Windows</h3>
    <p>Installer senza permessi di amministratore, SmartScreen e ZIP portatile.</p>
    <span aria-hidden="true">Vai alla sezione →</span>
  </a>
  <a class="doc-card" href="#entrar">
    <h3>Primi passi</h3>
    <p>Accedere, registrarsi, provare la demo e capire la partita doppia.</p>
    <span aria-hidden="true">Vai alla sezione →</span>
  </a>
  <a class="doc-card" href="#diario">
    <h3>Giornale e mastro</h3>
    <p>Scritture, filtri, ricorrenti, importazione CSV e saldi per conto.</p>
    <span aria-hidden="true">Vai alla sezione →</span>
  </a>
  <a class="doc-card" href="#informes">
    <h3>Report e strumenti</h3>
    <p>Stato patrimoniale, conto economico, budget, mercato e simulatori.</p>
    <span aria-hidden="true">Vai alla sezione →</span>
  </a>
  <a class="doc-card" href="#sincronizacion-entre-dispositivos">
    <h3>Sincronizzazione</h3>
    <p>Stato tra dispositivi, conflitti e lavoro offline.</p>
    <span aria-hidden="true">Vai alla sezione →</span>
  </a>
  <a class="doc-card" href="#telemetria">
    <h3>Telemetria</h3>
    <p>Cosa viene inviato se la accetti, a chi e come disattivarla.</p>
    <span aria-hidden="true">Vai alla sezione →</span>
  </a>
</div>

## Installare su macOS (la prima volta) {#instalar-en-macos-primera-vez}

1. Scarica il `.dmg` dalle [Releases](https://github.com/emilio-devesa/NeverRed/releases) (funziona su Intel e Apple Silicon), aprilo e trascina **NeverRed** in **Applicazioni**.
2. Fai doppio clic su NeverRed. Poiché l’app non ha ancora una firma Apple a pagamento, macOS la blocca con il messaggio **Impossibile aprire “NeverRed.app”**. Non è un virus: fai clic su **Fine**.

   ![Avviso di Gatekeeper]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Alerta.png' | relative_url }})
3. Apri **Impostazioni di Sistema → Privacy e sicurezza**, scorri fino alla sezione sicurezza e vedrai l’avviso del blocco con il pulsante **Apri comunque**. Premilo e conferma ancora una volta.

   ![Apri comunque in Privacy e sicurezza]({{ '/assets/screenshots/NeverRed-MacOS-Ajustes-Privacidad-y-seguridad.png' | relative_url }})

   ![Conferma]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Confirmación.png' | relative_url }})
4. L’app avvia il suo server e si apre nel browser. Succede solo la prima volta.

Serve **Python 3**. Se l’app non si apre, installalo da [python.org](https://www.python.org/downloads/) oppure scrivi `xcode-select --install` nel Terminale e riaprila.

Da lì in poi si apre normalmente. Gli aggiornamenti successivi arrivano da soli dall’app e non richiedono di ripetere questo passaggio.

> **Scorciatoia dal Terminale**: se preferisci saltare i passaggi 2 e 3, esegui una sola volta `xattr -cr /Applications/NeverRed.app` prima del primo doppio clic (rimuove il segno di download da Internet).

## Installare su Windows (la prima volta) {#instalar-en-windows-primera-vez}

1. Scarica `NeverRed-setup-*.exe` dalle [Releases](https://github.com/emilio-devesa/NeverRed/releases) e fai doppio clic. La procedura guidata usa la lingua del tuo Windows (o te la chiede, se non ce l’ha) e **installa senza permessi di amministratore** (per il tuo utente), con collegamenti nel menu Start e, se li selezioni, sul desktop.
2. Apri NeverRed dal menu Start: avvia il suo server e si apre nel browser. Non serve installare Python né altro.
3. Al primo avvio può comparire l’avviso di SmartScreen (**“PC protetto da Windows”**). Non è un virus: fai clic su **Ulteriori informazioni → Esegui comunque**. Succede solo la prima volta. Il programma non ha di proposito un certificato Authenticode, così come non firmiamo con un certificato Apple; l’integrità è garantita dalla firma Ed25519 che accompagna ogni release.

I tuoi dati restano in `%APPDATA%\NeverRed` e **si conservano** se un giorno disinstalli (App e funzionalità → NeverRed rimuove il programma, non i dati). Gli aggiornamenti arrivano da soli dall’app.

C’è anche uno **ZIP portatile** (`NeverRed-windows-*-portable.zip`) per portarlo in una cartella senza installare; richiede Python 3.12 sul computer (si avvia con `NeverRed.bat` e si chiude con `NeverRed-stop.bat`).

## Accedere {#entrar}

Si parte dall’accesso, con la casella **Ricordami la prossima volta**.
Sopra vedi chi ha usato l’app in questo browser, con avatar, nome ed email
mascherata (`dem***@...`): un clic e chiede solo la password.
Sei nuovo? Scheda **Registrati**. Curioso? **Prova la demo**, sempre l’ultima
della lista: entri subito con 6 mesi di dati di esempio, senza password.
Ogni visitatore ha la propria demo, che viene cancellata dopo qualche ora.

Su un computer condiviso, togli la spunta a **Ricordami la prossima volta**.
Dalla 2.17.0, così il browser non conserva il tuo nome, la tua email né una
copia del tuo libro (solo le modifiche non ancora caricate), e la sessione
termina quando lo chiudi.

Se il server non risponde, **Lavora offline** apre la copia del tuo libro senza
chiedere la password. Dalla 2.18.0 funziona se hai fatto l’accesso con
**Ricordami la prossima volta** in questo browser, non hai chiuso la sessione e
l’hai usata online negli ultimi 30 giorni. Le modifiche vengono caricate quando
torna la connessione.

Il pulsante con il sole o la luna, nella schermata di accesso e nell’intestazione,
passa dal tema chiaro a quello scuro. Per impostazione predefinita si usa quello
del sistema; se scegli l’altro, questo browser lo ricorda.

Dalla 2.15.0 l’app è disponibile in dieci lingue: spagnolo, galiziano, inglese,
portoghese, tedesco, francese, italiano, giapponese, cinese e russo. Per
impostazione predefinita usa quella del browser; la cambi nella schermata di
accesso o nel menu del tuo account → **Lingua**, e il tuo account la ricorda su
tutti i dispositivi e per le email. Numeri, date e mesi seguono la lingua scelta.
I tuoi conti e le tue scritture non vengono tradotti: sono i tuoi dati.

## Primi passi {#primeros-pasos}

Dalla 2.21.0, la prima volta che entri con un account nuovo, un tour in nove passi ti insegna a usare NeverRed con il tuo libro. Una scheda dice che cosa fare, indica dove e oscura il resto:

1. I tuoi conti e i loro saldi iniziali.
2. Le tue categorie di spesa.
3. Una scrittura tra due o più conti.
4. Il libro giornale.
5. Il libro mastro.
6. I report.
7. I budget.
8. Il mercato e i simulatori.
9. Le altre opzioni, nel menu del tuo account.

Ciò che aggiungi si salva nel tuo libro e, una volta salvato, il tour va al passo successivo. **Salta il passo** ne salta uno; **Esci dal tour** o Esc lo chiudono. Se si interrompe, la volta dopo riprende da dove era, anche su un altro dispositivo; se esci, non si riapre da solo. Per ripeterlo, o se usavi già NeverRed, scegli **Primi passi** nel [menu del tuo account](#tu-cuenta).

## L’idea in 30 secondi {#la-idea-en-30-segundos}

Ogni movimento si registra **due volte** per lo stesso importo: una in **dare** e una in **avere**. Esempio: ricevi 1.500 € → `Dare: Banca 1.500` / `Avere: Stipendi 1.500`. Se qualcosa non quadra, NeverRed non ti lascia salvare. Ogni importo ammette due decimali e al massimo 9.999.999.999.999,99. Scrivilo senza separare le migliaia, per esempio 1234,56.

## Schede {#pestanas}

In alto ci sono quattro schede: **Home**, **Contabilità**, **Budget** e **Strumenti**. Contabilità raggruppa Giornale, Mastro, Conti e Report e, quando ci torni, apre l’ultimo usato. Le frecce della tastiera passano da una scheda all’altra. A destra: gli indicatori di sincronizzazione e di quadratura, il pulsante del tema e il menu con il tuo nome (vedi [Il tuo account](#tu-cuenta)).

## Home {#inicio}

Panoramica: scorciatoie (nuova scrittura, stipendio, spesa, trasferimento) e, sotto, gli avvisi di backup e di budget. Poi gli indicatori (patrimonio netto, attività, passività e risultato del mese) con la variazione rispetto al mese precedente; il risultato si confronta con il mese precedente fino allo stesso giorno. Sotto, il grafico entrate vs uscite (6 mesi) con il tasso di risparmio del mese, **Dove vanno i soldi?** (la spesa del mese per categoria, con un segno sulla media dei tre mesi precedenti fino allo stesso giorno), e, in fondo, le ultime scritture, ognuna con dare e avere e un pulsante **Modifica**, accanto all’equazione contabile dal vivo con la spiegazione della partita doppia. Se non esporti un backup da più di 30 giorni, vedrai un promemoria con un pulsante diretto (esportare conta come fatto). Dalla 2.22.0, le scorciatoie propongono i conti con il numero più piccolo (570 e 700, 600 e 570…) e ricordano in questo browser quelli che usi quando salvi (senza **Ricordami la prossima volta**, finché non chiudi la pagina).

## Giornale {#diario}

Il libro di tutte le tue scritture: creale (con N righe), modificale, **duplicale**, segnale come **↻ Mensile**, eliminale e cercale. Si mostrano mese per mese con **‹ Mese precedente / Mese successivo ›** sopra l’elenco (50 alla volta, con il pulsante **Mostra altri** se ce ne sono di più). Se scegli un intervallo di **date Dal/Al** (anche a cavallo di più mesi), la navigazione per mese si nasconde e il titolo mostra l’intervallo; **Torna al mese in corso** toglie il filtro. Il pulsante **Importa CSV** serve a importare i movimenti della banca (`data;descrizione;importo`): riconosce il separatore, la codifica, le date e le colonne, e prima di salvare mostra i totali, le righe che non capisce e i possibili duplicati.

Sotto ci sono le **Scritture ricorrenti**: modelli mensili (stipendio, affitto) e il pulsante **Genera in sospeso**, che crea ciò che manca senza duplicati.

Se hai installato NeverRed dal browser, tieni premuta la sua icona (su un computer, clic con il tasto destro) e scegli **Nuova scrittura** (dalla 2.23.0; iPhone e iPad non lo permettono).

## Mastro {#mayor}

Movimenti e saldo progressivo di ogni conto, con la sua natura (**dare**: Attività/Costo; **avere**: Passività/Patrimonio netto/Ricavo) e un filtro di testo. All’ingresso si apre il conto con più movimenti. Nelle attività e nelle passività un grafico mostra l’andamento del saldo; toccalo o puntalo per vedere il saldo di ogni giorno. Il link **Vista mensile** mostra un mese con la sua navigazione (‹ Mese precedente / Mese successivo ›) e una riga di **saldo iniziale**; **Vista globale** torna all’elenco completo.

## Conti {#cuentas}

Il tuo piano dei conti in 5 tipi. Crea, modifica o archivia conti: archiviare nasconde il conto dagli elenchi a discesa, ma il suo saldo conta comunque in tutti i report. Se modifichi o duplichi una scrittura che usa un conto archiviato, lo conserva e appare segnato come “archiviato”. Dalla 2.21.0, quando crei un conto di attività o di passività puoi indicare il suo **saldo iniziale**: quanto c’è o quanto devi oggi. Si salva come una scrittura con la data di oggi in contropartita di “Capitale iniziale”. Se il conto non ha ancora movimenti, puoi indicarlo anche modificandolo.

## Report {#informes}

Stato patrimoniale e conto economico affiancati in alto. Sotto, **Dalle entrate al risparmio** (ogni spesa del mese sottratta dalle entrate fino a ciò che resta, con il proprio selettore del mese), il **tasso di risparmio** degli ultimi 12 mesi e la **spesa giornaliera** delle ultime 26 settimane (tocca un giorno per vederne l’importo; anche in tabella, per giorni e settimane). Poi **Andamento delle attività** e **Andamento delle passività** (saldo giornaliero su ~180 giorni più il totale, con il valore sotto il puntatore e una tabella di fine mese) e il **Bilancio di verifica** (scaricabile in CSV): le tre schede si richiudono per una pagina più compatta. Il link **Vista mensile** del risultato mostra un mese con la sua navigazione (‹ Mese precedente / Mese successivo ›); **Torna alla vista cumulata** ripristina il totale.

## Budget {#presupuestos}

Una scheda propria con i **budget del mese**: fissa un limite a ogni conto di costo e ricevi un avviso all’80 % e quando lo superi. Un segno su ogni barra indica quanta parte del mese è già passata: se la barra lo supera, vai più veloce del ritmo, supponendo una spesa distribuita in modo uniforme (un affitto a inizio mese la fa avanzare). Gli avvisi compaiono anche in Home, con le parole “Vicino al limite” o “Superato”; la barra di un budget superato è a righe.

## Strumenti {#herramientas}

Tre utilità che non toccano la tua contabilità.

**Mercato**: aggiungi ticker di titoli quotati (AAPL, GOOG, AIR.MC…) e vedi il loro grafico degli ultimi mesi in verde (in rialzo), rosso (in ribasso) o bianco (laterale), con massimi, minimi e variazione del periodo; il nome di ogni ticker rimanda alla sua scheda su Yahoo Finance. Serve la tua **chiave gratuita di Alpha Vantage** (25 richieste/giorno): la chiedi in un minuto su [alphavantage.co/support](https://www.alphavantage.co/support/) e la incolli in fondo alla scheda. Ogni utente salva la propria; l’app ti mostra quanta quota giornaliera ti resta e tiene in cache ogni serie per 24 h per non sprecarla. I ticker si riordinano trascinandoli (o con ↑/↓) e l’ordine si conserva. Se qualcosa non va, il messaggio ti dice se è la connessione, il ritmo delle richieste o la quota giornaliera.

**Simulatore di prestiti**: importo, TAN annuo, anni, capitalizzazione (giornaliera, mensile, trimestrale, semestrale o annuale) e periodicità della rata → rata costante (alla francese), totale, interessi e TAEG, con un grafico annuale impilato (capitale/interessi) e una tabella anno per anno. In **Preammortamento, commissioni ed estinzioni anticipate**: mesi di preammortamento, commissioni di apertura e di estinzione anticipata, rimborsi parziali (riducendo la rata o la durata) ed estinzione totale in un mese dato.

**Simulatore di investimento**: capitale iniziale, versamento (con la sua frequenza e il suo momento), rendimento annuo, capitalizzazione e anni → versato, valore finale e guadagno con interesse composto, con un grafico annuale impilato e una tabella anno per anno. In **Aumento dei versamenti, prelievi, commissioni, imposte e inflazione**: aumento annuo, prelievi, commissione di gestione, imposta sul guadagno e inflazione.

Entrambi ricalcolano da soli quando cambi un dato (anche con Invio o con il pulsante **Calcola**). Sono stime.

Tutto si calcola nel tuo browser: non si salva né si invia nulla.

## Il tuo account {#tu-cuenta}

Il pulsante con il tuo nome, in alto a destra, apre il menu del tuo account. In cima, **Primi passi** ripete il [tour](#primeros-pasos). In **Conto**: cambiare nome, email o password, la [verifica in due passaggi](#dos-pasos), la lingua, vedere le sessioni attive, con il browser e il sistema di ciascuna (e chiudere le altre), la telemetria e, nell’app desktop, **Cerca aggiornamenti all’apertura**. Se il tuo account è amministratore, anche [**Gestisci gli account**](#administrar-cuentas). In **Dati**: esportare, importare, la cronologia, i [backup automatici](#copias-automaticas) dell’app desktop e la valuta. A parte e in rosso, le **Azioni che cancellano dati**: cancellare tutto o eliminare il tuo account con tutti i suoi dati. **Esci** chiude la sessione. Il menu si chiude con Esc o toccando fuori. Password dimenticata? Il link di recupero della schermata di accesso arriva per email, e solo se il server ha SMTP configurato (`NEVERRED_SMTP_*`, vedi [Distribuzione]({{ '/it/despliegue/' | relative_url }}#variables)). L’app desktop non può inviarlo: segui i passaggi della [sezione seguente](#recuperar-sin-correo).

Dalla 2.23.0, per **Cambia email** scrivi quella nuova e la tua password (e il tuo codice, se usi la verifica). Se il server invia email, arriva un codice al nuovo indirizzo e non cambia nulla finché non lo scrivi; quello precedente viene avvisato.

Sempre dalla 2.23.0, se il server invia email, ne ricevi una quando cambiano la tua password, la tua email, la tua verifica in due passaggi o i tuoi codici di recupero, quando il tuo account viene eliminato e quando si accede da un browser nuovo. Se non sei stato tu, cambia la password: le altre sessioni si chiudono.

Una password ha almeno 8 caratteri. Dalla 2.23.0 non puoi sceglierne una di quelle che si provano per prime: le più comuni, una riga della tastiera, qualcosa di ripetuto, oppure il tuo nome o la tua email. Tre o quattro parole di seguito ne fanno una buona.

## Recuperare la password senza e-mail {#recuperar-sin-correo}

Se un altro account di questa installazione è amministratore, può crearti il link in [Gestisci gli account](#administrar-cuentas) (dalla 2.22.0). Altrimenti, segui questi passaggi.

L’app desktop non può inviare email, ma dalla 2.18.0 può scrivere il link in un file del tuo computer:

1. Chiudi NeverRed, aspetta mezzo minuto che si spenga e aprila con `NEVERRED_DEBUG=1`:
   - macOS, nel Terminale: `NEVERRED_DEBUG=1 /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_DEBUG=1 ./NeverRed-X.Y.Z.AppImage`
   - Windows, nel **Prompt dei comandi**: prima `set NEVERRED_DEBUG=1` e poi `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Nella schermata di accesso, premi **Hai dimenticato la password?**, scrivi l’email del tuo account e premi **Invia link**.
3. Apri `server.log` e copia nel browser il link che contiene `#reset=`. Vale un’ora e una sola volta. Il file si trova in `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) o `%APPDATA%\NeverRed` (Windows).
4. Scrivi la nuova password, chiudi NeverRed e aprila come sempre.

## Verifica in due passaggi {#dos-pasos}

Dalla 2.20.0 puoi richiedere, oltre alla password, un codice di 6 cifre che appare sul tuo telefono e cambia ogni 30 secondi: così nessuno entra con la sola password. Viene proposta quando crei l’account e, se ne avevi già uno, al prossimo accesso. **Non ora** la rimanda; la attivi quando vuoi nel menu del tuo account → **Verifica in due passaggi**. Su un server pubblico è obbligatoria.

1. Installa sul telefono un’app di autenticazione: Google Authenticator, Microsoft Authenticator, Aegis…
2. Inquadra con quella il codice QR. Se NeverRed è aperta sullo stesso telefono, usa **Non riesci a inquadrarlo?**.
3. Scrivi le 6 cifre e premi **Attiva**. Le altre sessioni vengono chiuse.
4. Conserva i dieci **codici di recupero** lontano dal telefono. Ognuno permette di entrare una volta senza l’app, e non verranno più mostrati.

Un codice viene chiesto anche per cancellare tutto, eliminare l’account, cambiare la password o ripristinare una versione. Ogni codice vale una sola volta: per due operazioni di seguito, aspetta il successivo. Se un codice giusto non viene accettato, controlla che telefono e computer abbiano l’ora esatta.

Nello stesso posto puoi scegliere **Cambia telefono**, creare **Nuovi codici di recupero** o usare **Togli la verifica**.

## Entrare senza telefono né codici {#sin-movil}

Senza il telefono, entra con un codice di recupero: quando ti viene chiesto il codice, premi **Usa un codice di recupero**. Se non hai nemmeno quelli e NeverRed è sul tuo computer:

1. Chiudi NeverRed, aspetta mezzo minuto che si spenga e aprila con `NEVERRED_2FA_OFF` e l’e-mail del tuo account:
   - macOS, nel Terminale: `NEVERRED_2FA_OFF=tu@esempio.it /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_2FA_OFF=tu@esempio.it ./NeverRed-X.Y.Z.AppImage`
   - Windows, nel **Prompt dei comandi**: prima `set NEVERRED_2FA_OFF=tu@esempio.it` e poi `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Entra con la tua password, che non cambia.
3. Chiudi NeverRed e aprila come sempre. Puoi riattivarla nel menu del tuo account.

Se NeverRed è su un server, chiedi a chi lo amministra: dalla 2.22.0 può toglierla in [Gestisci gli account](#administrar-cuentas). **Hai dimenticato la password?** non la toglie.

## Gestisci gli account {#administrar-cuentas}

Dalla 2.22.0, il primo account di ogni installazione è **amministratore** (se ce n’erano già diversi, il più vecchio). Nel menu del suo account trova **Gestisci gli account**: l’elenco di tutti, con nome, email, spazio occupato e se usano la verifica in due passaggi. Dalla 2.23.0 si può cercare per nome o per email. Della contabilità degli altri non vede altro. Per ogni account può:

- **Rendi amministratore** o **Rendi normale**. Al primo non si può togliere il ruolo.
- **Reimposta password**: crea un link per sceglierne un’altra, che vale un’ora e una sola volta. Se il server invia email, arriva a quella persona; altrimenti, come nell’app desktop, viene mostrato perché glielo dia tu.
- **Togli la verifica** in due passaggi a chi è rimasto senza telefono e senza codici.
- **Sospendi** (dalla 2.23.0): chiude le sue sessioni e impedisce l’accesso. I suoi dati non si toccano, e **Riattiva** lo annulla.
- **Elimina** (dalla 2.23.0): cancella l’account e tutta la sua contabilità, per esempio se lo chiede chi non può più accedere. Non si può annullare.

Ogni modifica chiede la password di chi la fa, e il suo codice se usa la verifica. Se l’email è configurata, l’altra persona viene avvisata. L’unico account amministratore non si può eliminare finché ce ne sono altri. Gli amministratori non si possono sospendere né eliminare: prima bisogna renderli normali.

Se hai un server, guarda in Distribuzione [che cosa fare con il primo account]({{ '/it/despliegue/' | relative_url }}#primera-cuenta).

## Sincronizzazione tra dispositivi {#sincronizacion-entre-dispositivos}

L’indicatore di sincronizzazione, nell’intestazione, mostra lo stato: ✓ sincronizzato, ● caricamento in corso, ⚠ da controllare. Se modifichi in due posti contemporaneamente, l’app ti avvisa e scegli tu: ricaricare quei dati o mantenere i tuoi. L’avviso dice quante scritture cambiano in ogni copia, e quella che scarti passa prima nella [cronologia](#historial). E se da un altro dispositivo è stato cancellato tutto, l’app te lo chiede prima di ricaricare la tua copia sul server. Dalla 2.23.0, tornando all’app vedi ciò che hai cambiato su un altro dispositivo.

Se il server non risponde all’accesso, la schermata di accesso offre **Riprova la connessione** e **Lavora offline** ([quando si può](#entrar)). Se la connessione cade mentre lavori, un avviso lo dice, le modifiche restano in quel browser e l’app, che cerca il server ogni 20 secondi, le carica quando torna. Se il libro è cambiato anche altrove, te lo chiede prima: i tuoi dati non vengono mai sostituiti da soli. Se esci con modifiche non sincronizzate, ti avvisa.

## Cronologia e backup {#historial}

Il gruppo **Dati** del menu del tuo account riunisce Esporta, Importa e **Cronologia**, che mostra le versioni salvate sul server: al massimo una automatica all’ora, un’altra all’importazione, un’altra della copia che scarti in un conflitto e un’altra prima di ripristinare. Puoi scaricarle o ripristinarle. Si conservano le ultime 20 (5 MB per utente), o meno se il server esaurisce lo spazio per la cronologia. **Cancella tutto** chiede la password e le elimina tutte tranne una copia di ciò che cancelli, nel caso cambiassi idea. Comunque non sostituiscono un backup: esporta il tuo JSON ogni tanto.

Se i tuoi dati salvati si danneggiano, l’app lo spiega e ti propone di ripristinare l’ultima versione valida. Se importi un file non valido, i tuoi dati non cambiano. Se contiene numeri di scrittura ripetuti, l’app li rinumera e il riepilogo dice quanti.

## Backup automatici (app desktop) {#copias-automaticas}

Dalla 2.23.0, ogni giorno in cui si usa, l’app desktop salva un backup di tutti gli account nella cartella `backups` dei tuoi dati e conserva gli ultimi 14. Nel menu del tuo account → **Backup automatici**, un account amministratore può scegliere un’altra cartella, meglio su un altro disco o in quella del tuo cloud, o disattivarli. Lì ogni computer ha la sua. Se la cartella non si trova, l’app lo segnala in Home. Non sono cifrati: chi può aprire la cartella può leggerli.

## Recuperare un backup automatico {#recuperar-copia}

Il backup contiene tutti gli account com’erano quel giorno; ciò che è stato registrato dopo non c’è. Se vuoi solo annullare qualcosa di tuo, guarda prima la **Cronologia**.

1. Chiudi NeverRed e aspetta mezzo minuto che si spenga.
2. Nella cartella dei tuoi dati, rinomina `neverred.db` in `neverred-prima.db` e fai lo stesso con `neverred.db-wal` e `neverred.db-shm`, se ci sono. È `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) o `%APPDATA%\NeverRed` (Windows).
3. Copia lì quello che vuoi, per esempio `backups/neverred-20261230-101500.db` (anno, mese, giorno e ora), e chiamalo `neverred.db`.
4. Apri NeverRed e accedi con l’email e la password che avevi quel giorno. Se avvisa che ci sono due versioni, scegli **Ricarica quei dati**.

Su un altro computer, la verifica in due passaggi chiede un codice di recupero e bisogna inserire di nuovo la chiave di Alpha Vantage.

## Telemetria (facoltativa) {#telemetria}

È **disattivata** finché non la accetti. Se la accetti, si registra quante volte usi ogni funzione e a che ora, la versione dell’app, il sistema operativo e il numero di invii. Dalla 2.13.0 si contano anche i salvataggi e le importazioni non riusciti (solo il tipo di errore), i tempi di caricamento e di salvataggio per fasce, i tuoi primi passi (benvenuto, primo conto, prima scrittura, primo backup), le scritture della demo a parte, la modalità di installazione (desktop, Docker o server), la versione principale del sistema, gli account attivi al giorno e la dimensione del libro per fasce. Dalla 2.15.0 anche la lingua dell’interfaccia e il paese approssimativo, che il ricevitore deduce dall’indirizzo IP di ogni invio senza conservare l’indirizzo. Mai importi, testi, nomi, email né messaggi di errore.

Nei pacchetti ufficiali questi dati si inviano a chi mantiene NeverRed con un identificatore casuale e fisso della tua installazione: sono pseudonimi, non anonimi. Si conservano senza limiti di tempo, per confrontare come si usa NeverRed da un anno all’altro. Dal codice sorgente o con Docker non c’è ricevitore e nulla esce dal tuo server.

Puoi cambiarla nel menu del tuo account → **Telemetria**. Disattivarla cancella ciò che è salvato sul tuo computer, ma ciò che è già stato inviato resta al ricevitore. Dalla 2.9.2 si richiede di nuovo a chi l’aveva accettata, perché ora si spiega meglio cosa si invia, e di nuovo nella 2.13.0 e nella 2.15.0, perché si inviano più dati. Finché non rispondi non si registra nulla.

## Chiudere l’app (macOS e Windows) {#cerrar-la-app}

Su macOS NeverRed vive nel Dock mentre è aperta. Quando la chiudi (cmd+Q o clic destro → Esci) il server si ferma senza lasciare attività in background. Su Windows chiudi la finestra del browser: nel tuo utente non resta nulla in esecuzione. Su entrambi i sistemi, se chiudi l’**ultima scheda** di NeverRed nel browser, tutto si spegne da solo in circa 20 secondi. Le altre schede non ne risentono.

## Se la porta 8000 è occupata {#puerto}

Dalla 2.18.0, se un altro programma usa la porta 8000, l’app desktop si apre sulla prima libera fino alla 8009. Il browser conserva separatamente ciò che riguarda ogni porta (il tema scelto e la copia per lavorare offline); i tuoi dati sono sempre gli stessi.

## Aggiornamenti (tutte le piattaforme) {#actualizaciones}

All’apertura l’app controlla se c’è una nuova versione: vedrai la finestra di dialogo del sistema con le modifiche e tre opzioni: **Installa** (scarica, sostituisce e si riapre da sola), **Salta questa versione** o **Più tardi**.

Per saperlo, l’app chiede a GitHub, che vede il tuo indirizzo IP ma nessun tuo dato; con una connessione lenta aspetta al massimo 6 secondi. Dalla 2.18.0 puoi disattivarlo nel menu del tuo account → **Cerca aggiornamenti all’apertura**: vale per tutti quelli che usano quell’installazione e, dalla 2.23.0, può cambiarlo solo un account amministratore.
