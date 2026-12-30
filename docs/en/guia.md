---
layout: page
title: User guide
lang: en
ref: /guia/
permalink: /en/guia/
eyebrow: Documentation
description: Installing on macOS, Windows and Linux, first steps and a tour of NeverRed's screens.
---

<div class="doc-grid">
  <a class="doc-card" href="#instalar-en-macos-primera-vez">
    <h3>macOS</h3>
    <p>First launch, Gatekeeper and the Terminal shortcut.</p>
    <span aria-hidden="true">Go to section →</span>
  </a>
  <a class="doc-card" href="#instalar-en-windows-primera-vez">
    <h3>Windows</h3>
    <p>Installer without administrator rights, SmartScreen and the portable ZIP.</p>
    <span aria-hidden="true">Go to section →</span>
  </a>
  <a class="doc-card" href="#entrar">
    <h3>First steps</h3>
    <p>Signing in, signing up, trying the demo and understanding double entry.</p>
    <span aria-hidden="true">Go to section →</span>
  </a>
  <a class="doc-card" href="#diario">
    <h3>Journal and ledger</h3>
    <p>Entries, filters, recurring entries, CSV import and balances per account.</p>
    <span aria-hidden="true">Go to section →</span>
  </a>
  <a class="doc-card" href="#informes">
    <h3>Reports and tools</h3>
    <p>Balance sheet, income statement, budgets, markets and simulators.</p>
    <span aria-hidden="true">Go to section →</span>
  </a>
  <a class="doc-card" href="#sincronizacion-entre-dispositivos">
    <h3>Sync</h3>
    <p>Status across devices, conflicts and working offline.</p>
    <span aria-hidden="true">Go to section →</span>
  </a>
  <a class="doc-card" href="#telemetria">
    <h3>Telemetry</h3>
    <p>What is sent if you accept it, to whom and how to turn it off.</p>
    <span aria-hidden="true">Go to section →</span>
  </a>
</div>

## Installing on macOS (first time) {#instalar-en-macos-primera-vez}

1. Download the `.dmg` from [Releases](https://github.com/emilio-devesa/NeverRed/releases) (it works on Intel and Apple Silicon), open it and drag **NeverRed** to **Applications**.
2. Double-click NeverRed. Since the app does not carry Apple's paid signature yet, macOS blocks it with the message **"NeverRed.app Not Opened"**. It is not a virus: click **Done**.

   ![Gatekeeper warning]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Alerta.png' | relative_url }})
3. Open **System Settings → Privacy & Security**, scroll down to the security section and you will see the block notice with an **Open Anyway** button. Click it and confirm once more.

   ![Open Anyway in Privacy & Security]({{ '/assets/screenshots/NeverRed-MacOS-Ajustes-Privacidad-y-seguridad.png' | relative_url }})

   ![Confirmation]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Confirmación.png' | relative_url }})
4. The app starts its server and opens in your browser. This only happens the first time.

It needs **Python 3**. If the app does not open, install it from [python.org](https://www.python.org/downloads/) or type `xcode-select --install` in Terminal, then open the app again.

From then on the app opens normally. Later updates arrive from the app itself and do not need this step again.

> **Terminal shortcut**: if you prefer to skip steps 2 and 3, run `xattr -cr /Applications/NeverRed.app` once before the first double-click (it removes the downloaded-from-the-internet flag).

## Installing on Windows (first time) {#instalar-en-windows-primera-vez}

1. Download `NeverRed-setup-*.exe` from [Releases](https://github.com/emilio-devesa/NeverRed/releases) and double-click it. The wizard uses your Windows language (or asks you, if it does not have it) and **installs without administrator rights** (it installs for your user), with shortcuts in the Start menu and, if you tick them, on the desktop.
2. Open NeverRed from the Start menu: it starts its server and opens in your browser. You do not need to install Python or anything else.
3. The first run may show the SmartScreen warning (**"Windows protected your PC"**). It is not a virus: click **More info → Run anyway**. This only happens the first time. The program ships without an Authenticode certificate on purpose, just as we do not sign with an Apple certificate; integrity is guaranteed by the Ed25519 signature that comes with every release.

Your data is stored in `%APPDATA%\NeverRed` and **is kept** if you ever uninstall (Apps & features → NeverRed removes the program, not the data). Updates arrive from the app itself.

There is also a **portable ZIP** (`NeverRed-windows-*-portable.zip`) to carry it in a folder without installing anything; it needs Python 3.12 on the computer (start with `NeverRed.bat`, stop with `NeverRed-stop.bat`).

## Signing in {#entrar}

The first screen is the sign-in, with a **Remember me next time** box. Above it you will
see who has used the app in that browser, with avatar, name and masked email
(`dem***@...`): one click and it only asks for the password.
New? The **Sign up** tab. Curious? **Try the demo**, always the last one in the
list: it goes straight in with 6 months of sample data, without asking for a
password. Each visitor gets their own demo, which is deleted within a few hours.

On a shared computer, untick **Remember me next time**. Since 2.17.0, the
browser then keeps neither your name, your email nor a copy of your book (only
changes not uploaded yet), and the session ends when you close it.

If the server does not respond, **Work offline** opens the copy of your book
without asking for the password. Since 2.18.0 it works if you signed in with
**Remember me next time** in that browser, have not signed out and have used it
online in the last 30 days. Your changes are uploaded when the connection
returns.

The sun or moon button, on the sign-in screen and in the header, switches
between the light and dark themes. By default it uses your system's; if you
choose the other one, that browser remembers it.

Since 2.15.0 the app is available in ten languages: Spanish, Galician,
English, Portuguese, German, French, Italian, Japanese, Chinese and Russian.
By default it uses your browser's language; you can change it on the sign-in
screen or in your account menu → **Language**, and your account remembers it
on all your devices and for emails. Numbers, dates and months follow the
chosen language. Your accounts and entries are not translated: they are your
data.

## Getting started {#primeros-pasos}

Since 2.21.0, the first time you sign in with a new account, a nine-step tour teaches you to use NeverRed with your own books. A card says what to do, points to where and dims the rest:

1. Your accounts and their opening balances.
2. Your expense categories.
3. An entry between two or more accounts.
4. The journal.
5. The ledger.
6. The reports.
7. The budgets.
8. The market and the simulators.
9. The other options, in your account menu.

What you add is saved in your books, and once it is saved the tour moves on to the next step. You can **Skip step** or **Leave the tour**, also with Escape. If it is interrupted, it carries on from the same step next time, on another device too; if you leave it, it does not open by itself again. To repeat it, or if you already used NeverRed, choose **Getting started** in [your account menu](#tu-cuenta).

## The idea in 30 seconds {#la-idea-en-30-segundos}

Every movement is recorded **twice** for the same amount: a **debit** and a **credit**. Example: you are paid €1,500 → `Debit: Bank 1,500` / `Credit: Salaries 1,500`. If something does not balance, NeverRed will not let you save it. Each amount accepts two decimals and a maximum of 9,999,999,999,999.99. Type it without thousands separators, like 1234.56.

## Tabs {#pestanas}

At the top there are four tabs: **Home**, **Bookkeeping**, **Budgets** and **Tools**. Bookkeeping groups the Journal, Ledger, Accounts and Reports and, when you come back, opens the last one you used. The arrow keys move between tabs. On the right: the sync and balance pills, the theme button and the menu with your name (see [Your account](#tu-cuenta)).

## Home {#inicio}

An overview: shortcuts (new entry, salary, expense, transfer) and, below them, the backup and budget alerts. Then the indicators (net worth, assets, liabilities and the month's result) with their change from the previous month; the result is compared with the previous month up to the same day. Below, the income vs expenses chart (6 months) with the month's savings rate, **Where does the money go?** (the month's spending by category, with a mark at the average of the three previous months up to the same day), and, at the end, the latest entries, each with its debit and credit and an **Edit** button, next to the live accounting equation with an explanation of double entry. If you have gone more than 30 days without exporting a backup, you will see a reminder with a direct button (exporting counts as done). Since 2.22.0, the shortcuts suggest the accounts with the lowest numbers (570 and 700, 600 and 570…) and remember in that browser the ones you use when you save (without **Remember me next time**, until you close the page).

## Journal {#diario}

The book of all your entries: create (with any number of lines), edit, **duplicate**, mark as **↻ monthly**, delete and search. They are shown month by month with **‹ Previous month / Next month ›** above the list (50 at a time, with a **Show more** button if there are more). If you choose a **From/To** date range (even across months), the month navigation is hidden and the title shows the range; **Back to the current month** turns the filter off. The **Import CSV** button brings in movements from your bank (`date;description;amount`): it recognises the separator, the encoding, the dates and the columns, and before saving it shows the totals, the rows it does not understand and possible duplicates.

Below lives **Recurring entries**: monthly templates (salary, rent) and the **Generate pending** button, which creates whatever is missing without duplicating anything.

If you installed NeverRed from the browser, press and hold its icon (on a computer, right-click it) and choose **New entry** (since 2.23.0; iPhone and iPad do not allow it).

## Ledger {#mayor}

Movements and running balance of each account, with its nature (**debit**: Assets/Expenses; **credit**: Liabilities/Equity/Income) and a text filter. On entering, the account with the most movements opens. For assets and liabilities, a chart shows the balance over time; tap or point at it to see each day's balance. The **Monthly view** link shows one month with its navigation (‹ Previous month / Next month ›) and an **opening balance** row; **Global view** returns to the full list.

## Accounts {#cuentas}

Your chart of accounts in 5 families. Create, edit or archive accounts: archiving hides the account from the drop-downs, but its balance still counts in every report. If you edit or duplicate an entry that uses an archived account, it keeps it and shows it marked as "archived". Since 2.21.0, when you create an asset or liability account you can set its **opening balance**: how much there is or how much you owe today. It is saved as an entry dated today against "Initial capital". If the account has no transactions yet, you can also set it when editing the account.

## Reports {#informes}

The balance sheet and income statement side by side at the top. Below, **From income to savings** (each of the month's expenses subtracted from income down to what is left, with its own month selector), the **savings rate** for the last 12 months and **daily spending** for the last 26 weeks (tap a day to see its amount; also as a table, by day and by week). Then **Assets over time** and **Liabilities over time** (daily balance over ~180 days plus their total, with the value under the pointer and a month-end table) and the **Trial balance** (downloadable as CSV): the three cards are collapsible for a tidier page. The **Monthly view** link of the result shows one month with its navigation (‹ Previous month / Next month ›); **Back to the cumulative view** returns to the total.

## Budgets {#presupuestos}

A tab of its own with the **month's budgets**: set a limit for each expense account and you get a warning at 80 % and when you go over it. A mark on each bar shows how much of the month has passed: if the bar goes beyond it, you are ahead of pace, assuming spending spread evenly (rent at the start of the month moves it ahead). The warnings also appear on Home, with the words "Close to the limit" or "Exceeded"; the bar of an exceeded budget is striped.

## Tools {#herramientas}

Three utilities that do not touch your books.

**Market**: add tickers of listed securities (AAPL, GOOG, AIR.MC…) and see their chart for the last few months in green (up), red (down) or white (flat), with highs, lows and the change over the period; each ticker's name links to its Yahoo Finance page. It needs your **free Alpha Vantage key** (25 requests/day): you can get one in a minute at [alphavantage.co/support](https://www.alphavantage.co/support/) and paste it at the bottom of the tab. Each user keeps their own; the app shows how much of the daily quota you have left and caches each series for 24 h so as not to spend it. Tickers can be reordered by dragging them (or with ↑/↓) and the order is kept. If something fails, the message tells you whether it is the connection, the request rate or the daily quota.

**Loan simulator**: amount, annual nominal rate, years, compounding (daily, monthly, quarterly, half-yearly or yearly) and instalment frequency → French-method instalment, total, interest and APR, with a stacked yearly chart (principal/interest) and a year-by-year table. Under **Grace period, fees and early repayments**: grace months, arrangement and early-repayment fees, partial prepayments (reducing the instalment or the term) and full repayment in a given month.

**Investment simulator**: starting capital, contribution (with its frequency and timing), annual return, compounding and years → contributed, final value and gain with compound interest, with a stacked yearly chart and a year-by-year table. Under **Contribution increase, withdrawals, fees, taxes and inflation**: yearly increase, withdrawals, management fee, tax on gains and inflation.

Both recalculate as soon as you change any value (also with Enter or the **Calculate** button). They are estimates.

Everything is calculated in your browser: nothing is saved or sent.

## Your account {#tu-cuenta}

The button with your name, at the top right, opens your account menu. At the very top, **Getting started** repeats the [tour](#primeros-pasos). Under **Account**: change your name, email or password, [two-step verification](#dos-pasos), the language, see active sessions, with the browser and system of each one (and sign out the others), telemetry and, in the desktop app, **Check for updates when opening**. If your account is an administrator, also [**Manage user accounts**](#administrar-cuentas). Under **Data**: export, import, history, the desktop app’s [automatic backups](#copias-automaticas) and the currency. Separately and in red, **Actions that delete data**: delete everything or delete your account with all its data. **Sign out** ends the session. The menu closes with Escape or by tapping outside it. Forgot your password? The recovery link from the sign-in screen arrives by email, and only if the server has SMTP configured (`NEVERRED_SMTP_*`, see [Deployment]({{ '/en/despliegue/' | relative_url }}#variables)). The desktop app cannot send it: follow the steps in the [next section](#recuperar-sin-correo).

Since 2.23.0, to **Change email** you enter the new one and your password (and your code, if you use two-step verification). If the server sends emails, a code goes to the new address and nothing changes until you enter it; the old address is told.

Also since 2.23.0, if the server sends emails, you get one when your password, your email, your two-step verification or your recovery codes change, when your account is deleted and when someone signs in to it from a new browser. If it was not you, change your password: every other session is closed.

A password has 8 characters or more. Since 2.23.0 you cannot choose one of those that are tried first: the most common ones, a row of the keyboard, something repeated, or your name or email. Three or four words in a row make a good one.

## Recover your password without email {#recuperar-sin-correo}

If another account in that installation is an administrator, it can create the link for you in [Manage user accounts](#administrar-cuentas) (since 2.22.0). If not, follow these steps.

The desktop app cannot send emails, but since 2.18.0 it can write the link to a file on your computer:

1. Quit NeverRed, wait half a minute for it to shut down and open it with `NEVERRED_DEBUG=1`:
   - macOS, in Terminal: `NEVERRED_DEBUG=1 /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_DEBUG=1 ./NeverRed-X.Y.Z.AppImage`
   - Windows, in the **Command Prompt**: first `set NEVERRED_DEBUG=1`, then `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. On the sign-in screen, choose **Forgot your password?**, type your account’s email and press **Send link**.
3. Open `server.log` and copy the link that contains `#reset=` into your browser. It works for one hour and only once. The file is in `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) or `%APPDATA%\NeverRed` (Windows).
4. Type the new password, quit NeverRed and open it as usual.

## Two-step verification {#dos-pasos}

Since 2.20.0 you can ask, on top of the password, for a 6-digit code that appears on your phone and changes every 30 seconds, so nobody gets in with your password alone. It is offered when you create the account and, if you already had one, the next time you sign in. **Not now** leaves it for later; turn it on whenever you like in your account menu → **Two-step verification**. On a public server it is mandatory.

1. Install an authenticator app on your phone: Google Authenticator, Microsoft Authenticator, Aegis…
2. Scan the QR code with it. If NeverRed is open on that same phone, use **Can't scan it?**.
3. Type the 6 digits and press **Turn on**. Your other sessions are signed out.
4. Keep the ten **recovery codes** somewhere other than your phone. Each one lets you sign in once without the app, and they are not shown again.

A code is also needed to delete everything, delete the account, change the password or restore a version. Each code works only once: for two things in a row, wait for the next one. If a correct code is not accepted, check that the clocks of the phone and the computer are right.

In the same place you can **Change phone**, create **New recovery codes** or **Turn off verification**.

## Signing in without your phone or codes {#sin-movil}

Without your phone, sign in with a recovery code: when you are asked for the code, press **Use a recovery code**. If you do not have those either and NeverRed is on your computer:

1. Quit NeverRed, wait half a minute for it to shut down and open it with `NEVERRED_2FA_OFF` and your account’s email:
   - macOS, in Terminal: `NEVERRED_2FA_OFF=you@example.com /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_2FA_OFF=you@example.com ./NeverRed-X.Y.Z.AppImage`
   - Windows, in the **Command Prompt**: first `set NEVERRED_2FA_OFF=you@example.com`, then `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Sign in with your password, which does not change.
3. Quit NeverRed and open it as usual. You can turn it on again in your account menu.

If NeverRed is on a server, ask whoever runs it: since 2.22.0 they can turn it off in [Manage user accounts](#administrar-cuentas). **Forgot your password?** does not turn it off.

## Manage user accounts {#administrar-cuentas}

Since 2.22.0, the first account of each installation is an **administrator** (if there were several already, the oldest one). Its account menu has **Manage user accounts**: the list of all of them, with their name, email, the space they take up and whether they use two-step verification. Since 2.23.0 you can search by name or email. It shows nothing else about other people’s books. For each account, an administrator can:

- **Make administrator** or **Make standard**. The first account cannot lose the role.
- **Reset password**: creates a link to choose a new one, which works for one hour and only once. If the server sends emails, it goes to that person; if not, as in the desktop app, it is shown so that you can pass it on.
- **Turn off verification** in two steps for someone who has lost both their phone and their codes.
- **Suspend** (since 2.23.0): closes the account’s sessions and stops it from signing in. Its data is not touched, and **Reactivate** undoes it.
- **Delete** (since 2.23.0): deletes the account and all its books, for example when someone who can no longer sign in asks for it. This cannot be undone.

Every change asks for the password of the person making it, and their code if they use two-step verification. If email is set up, the other person is told. The only administrator account cannot be deleted while there are others. Administrators cannot be suspended or deleted: make them standard first.

If you run a server, see [what to do with the first account]({{ '/en/despliegue/' | relative_url }}#primera-cuenta) in Deployment.

## Sync across devices {#sincronizacion-entre-dispositivos}

The sync pill in the header shows the status: ✓ synced, ● uploading, ⚠ check. If you edit in two places at once, the app warns you and you choose: reload that data or keep yours. The notice tells you how many entries differ in each copy, and the one you discard goes to the [history](#historial) first. And if everything was deleted from another device, the app asks you before uploading your copy again. Since 2.23.0, when you come back to the app you see what you changed on another device.

If the server does not respond when you sign in, the sign-in screen offers **Retry connection** and **Work offline** ([when you can use it](#entrar)). If the connection drops while you work, a notice says so, your changes stay in that browser and the app, which looks for the server every 20 seconds, uploads them when it returns. If the book has also changed somewhere else, it asks you first: your data is never replaced on its own. If you sign out with unsynced changes, it warns you.

## History and backups {#historial}

The **Data** group in your account menu holds Export, Import and **History**, which shows the versions saved on the server: at most one automatic version per hour, another when importing, another of the copy you discard in a conflict and another before restoring. You can download or restore them. The last 20 are kept (5 MB per user), or fewer if the server runs out of room for the history. **Delete everything** asks for your password and deletes them all except a copy of what you delete, in case you change your mind. Even so, they do not replace a backup: export your JSON every now and then.

If your saved data gets damaged, the app explains it and offers to restore the last valid version. If you import a file that is not valid, your data does not change. If it has repeated entry numbers, the app renumbers them and the summary says how many.

## Automatic backups (desktop app) {#copias-automaticas}

Since 2.23.0, on every day it is used, the desktop app saves a backup of all accounts in the `backups` folder of your data and keeps the last 14. In your account menu → **Automatic backups**, an administrator can choose another folder, ideally on another disk or in your cloud’s, or turn them off. Each computer has its own there. If the folder is missing, the app says so on Home. They are not encrypted: anyone who can open the folder can read them.

## Recover an automatic backup {#recuperar-copia}

The backup holds every account as it was that day; anything recorded later is not in it. If you only want to undo something of your own, look in **History** first.

1. Close NeverRed and wait half a minute for it to shut down.
2. In your data folder, rename `neverred.db` to `neverred-before.db`, and do the same with `neverred.db-wal` and `neverred.db-shm` if they are there. The folder is `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) or `%APPDATA%\NeverRed` (Windows).
3. Copy the one you want there, for example `backups/neverred-20261230-101500.db` (year, month, day and time), and name it `neverred.db`.
4. Open NeverRed and sign in with the email and password you had that day. If it says that there are two versions, choose **Reload that data**.

On another computer, two-step verification asks for a recovery code and you have to enter the Alpha Vantage key again.

## Telemetry (optional) {#telemetria}

It is **off** until you accept it. If you do, it records how many times you use each feature and at what time, the app version, the operating system and the send count. Since 2.13.0 it also counts failed saves and imports (only the type of error), load and save times in ranges, your first steps (welcome, first account, first entry, first backup), demo entries separately, the installation type (desktop, Docker or server), the major system version, active accounts per day and the size of the book in ranges. Since 2.15.0, also the interface language and the approximate country, which the receiver infers from the IP address of each send without storing the address. Never amounts, texts, names, emails or error messages.

In the official packages that data is sent to whoever maintains NeverRed with a random, fixed identifier for your installation: it is pseudonymous, not anonymous. It is kept with no time limit, to compare how NeverRed is used from one year to the next. From the source code or with Docker there is no receiver and nothing leaves your server.

You can change it in your account menu → **Telemetry**. Turning it off deletes what is stored on your computer, but anything already sent stays with the receiver. Since 2.9.2 people who had accepted it are asked again, because what is sent is now explained better, and again in 2.13.0 and 2.15.0, because more data is sent. Until you answer, nothing is recorded.

## Closing the app (macOS and Windows) {#cerrar-la-app}

On macOS NeverRed lives in the Dock while it is open. When you quit it (cmd+Q or right-click → Quit) the server stops without leaving anything running in the background. On Windows, close the browser window: nothing else keeps running in your user account. On both systems, if you close the **last tab** of NeverRed in the browser, everything shuts down on its own in about 20 seconds. Your other tabs are not affected.

## If port 8000 is in use {#puerto}

Since 2.18.0, if another program uses port 8000, the desktop app opens on the first free one up to 8009. The browser keeps what belongs to each port separately (the theme you chose and the copy for working offline); your data is always the same.

## Updates (all platforms) {#actualizaciones}

When the app opens it checks for a new version: you will see the system dialog with the changes and three options: **Install** (downloads, replaces and reopens on its own), **Skip version** or **Later**.

To find out, the app asks GitHub, which sees your IP address but none of your data; on a slow connection it waits 6 seconds at most. Since 2.18.0 you can turn this off in your account menu → **Check for updates when opening**: it applies to everyone who uses that installation and, since 2.23.0, only an administrator can change it.
