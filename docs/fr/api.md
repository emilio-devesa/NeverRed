---
layout: page
title: API
lang: fr
ref: /api/
permalink: /fr/api/
eyebrow: Documentation
description: Endpoints HTTP, authentification par session, marché, télémétrie et codes de réponse.
---

Session dans un cookie `HttpOnly` ; pour les scripts, `Authorization: Bearer` est aussi accepté. CORS limité à la même origine. Depuis la 2.17.0, en HTTPS le cookie s’appelle `__Host-nr_session`, et l’app de bureau répond `421` si le `Host` n’est pas `127.0.0.1`, `localhost` ou `::1`. Depuis la 2.18.0, l’app envoie `X-NeverRed-User` avec l’`id` du compte dont elle a les données : si la session appartient à un autre, la réponse est `401`. Cet en-tête est facultatif.

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>Authentification et compte</h3>
    <p>Inscription, connexion, récupération du mot de passe, démo et suppression du compte.</p>
    <span aria-hidden="true">Voir les endpoints →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>Sessions</h3>
    <p>Consulter ses sessions et les renouveler pour fermer les autres.</p>
    <span aria-hidden="true">Voir les endpoints →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>Administration</h3>
    <p>Comptes de l’installation : liste, rôle, mot de passe et vérification en deux étapes.</p>
    <span aria-hidden="true">Voir les endpoints →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>Comptabilité</h3>
    <p>Lecture et enregistrement des comptes, écritures, budgets et récurrentes.</p>
    <span aria-hidden="true">Voir les endpoints →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>Marché</h3>
    <p>Clé Alpha Vantage, tickers, ordre personnalisé et historique.</p>
    <span aria-hidden="true">Voir les endpoints →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>Système et télémétrie</h3>
    <p>Santé du service, signal d’onglet et consentement à la télémétrie.</p>
    <span aria-hidden="true">Voir les endpoints →</span>
  </a>
</div>

## Authentification et compte {#autenticacion}

| Méthode | Route | Description |
|---|---|---|
| POST | `/api/register` | `{name, email, password}` (et, depuis la 2.15.0, `lang` facultatif) → `201 {token, user}` (409 s’il existe). Avec `NEVERRED_VERIFY_EMAIL=1`, seuls `{email, lang}` comptent et la réponse est toujours `202 {pending: true}`, sans session : le lien arrive par e-mail |
| POST | `/api/verify` | `{token}` du lien de confirmation → `200 {pending: true, email}`, sans rien changer. Avec `{token, name, password, terms}` (et `lang` facultatif), crée le compte avec ces données → `200 {token, user}` et ouvre une session. `terms` est la version de `/api/health`. 400 avec `code: "link"` si le lien n’est pas valide et avec `code: "terms"` s’il manque les conditions |
| POST | `/api/terms` | `{version}` accepte les conditions en vigueur ; elles sont demandées quand `user.terms_required` porte leur version (409 si elle n’est plus en vigueur) |
| POST | `/api/login` | `{email, password}` → `200 {token, user}` (401 en cas d’échec, 429 avec la limitation ; 403 avec `code: "unverified"` pour un compte non confirmé antérieur à la 2.16.0, et le lien est renvoyé). Avec la vérification en deux étapes (2.20.0), `401` avec `code: "second_factor"` et un `ticket` de 5 minutes : il manque le code. Depuis la 2.23.0, `403` avec `code: "suspended"` si le compte est suspendu. Si le serveur envoie des e-mails, la connexion pose le cookie `nr_device` : un programme qui ne le garde pas est à chaque fois un nouveau navigateur, et le compte reçoit un avis (5 par jour au maximum) |
| POST | `/api/login/code` | `{ticket, code}` (2.20.0) → `200 {token, user}`. `code` est celui de l’application ou un code de récupération ; avec ce dernier, `recovery_left` dit combien il en reste. `403` avec `code: "ticket"` si l’autorisation a expiré |
| POST | `/api/logout` | Ferme la session en cours |
| POST | `/api/password` | `{current, new, code}` change le mot de passe et ferme les autres sessions ; depuis la 2.23.0, annule aussi les liens de récupération en attente |
| POST | `/api/email` | `{current, code, email}` change l’e-mail du compte (2.23.0). Si le serveur envoie des e-mails, `202 {ticket}` : rien ne change encore et un code à 6 chiffres arrive à la nouvelle adresse (`429` au-delà de 5 par jour). Sinon, `200 {user}` (`409` si elle appartient à un autre compte) |
| POST | `/api/email/confirm` | `{ticket, code}` termine le changement → `200 {user}`. `403` avec `code: "mail_code"` si ce n’est pas le bon code et avec `code: "ticket"` après plus d’une heure |
| GET | `/api/second-factor` | État de la vérification en deux étapes (2.20.0) → `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}`, et `code` si elle est déjà activée → `200 {secret, ticket}` : une nouvelle clé pour l’application. Rien ne change avant l’étape suivante |
| POST | `/api/second-factor/enable` | `{ticket, code}` l’active, ou change la clé, avec un code de l’application → `200 {user, recovery_codes}`, et ferme les autres sessions |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}` : dix nouveaux codes ; les précédents ne servent plus |
| POST | `/api/second-factor/disable` | `{current, code}` la désactive (403 sur un serveur public) |
| POST | `/api/second-factor/later` | Ne la propose plus à la connexion |
| POST | `/api/reset-request` | `{email}` envoie un lien de récupération (1 h) ; à un compte non confirmé, le lien pour le créer |
| POST | `/api/reset-confirm` | `{token, new}` termine la récupération |
| POST | `/api/demo` | Crée ta propre démo temporaire (`user.demo: true`) et ouvre une session, sans inscription ; elle est effacée au bout de 4 h. `503` s’il y en a trop en même temps. `{lang}`, facultatif (2.18.0), est la langue de ses données |
| DELETE | `/api/account` | `{current, code}` : supprime l’utilisateur et toutes ses données (sans trace non plus dans le journal interne d’événements). `409` s’il est le seul administrateur et qu’il y a d’autres comptes (2.22.0) |
| GET | `/api/me` | Utilisateur courant + `last_export` (dernière sauvegarde manuelle). `user.remember` (2.17.0) vaut `false` si la connexion s’est faite sans « Se souvenir de moi ». `user.tour` (2.21.0) est l’étape de la visite « Premiers pas » : `0` pas commencée, `-1` terminée ou quittée. `user.admin` (2.22.0) vaut `true` si le compte est administrateur ; sinon, il est absent |
| PUT | `/api/me` | `{name}` change le nom du compte (de 1 à 40 caractères) ; `{lang}` (2.15.0), la langue de l’interface et des e-mails : `es`, `gl`, `en`, `pt`, `de`, `fr`, `it`, `ja`, `zh` ou `ru` (400 avec une autre) ; `{tour}` (2.21.0), l’étape de la visite, un entier de -1 à 99 |

`code` n’est nécessaire que si le compte utilise la vérification en deux étapes (2.20.0) : c’est un code de l’application ou un code de récupération, et il ne sert qu’une fois. S’il manque ou s’il est faux, la réponse est `403` avec `code: "second_factor"` (`429` après trop d’échecs) ; si c’est le mot de passe qui est faux, `403` sans `code`. Sur un serveur public, tant qu’elle n’est pas activée, presque tout répond `403` avec `code: "second_factor_required"`.

## Sessions {#sesiones}

| Méthode | Route | Description |
|---|---|---|
| GET | `/api/sessions` | Tes sessions. `device` (2.18.0) est leur navigateur et leur système, comme `Firefox · Windows`, ou `""` s’ils sont inconnus |
| POST | `/api/sessions/rotate` | Ferme les autres sessions |

## Administration {#administracion}

Depuis la 2.22.0 et seulement pour les comptes administrateurs : les autres reçoivent `403` avec `code: "admin"`. `current` et `code` sont ceux de la personne qui administre.

| Méthode | Route | Description |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | Comptes de l’installation, du plus ancien au plus récent et par 20 → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`. `next` est le `after` de la page suivante, ou `null` ; `book_max`, le quota (`0` = sans quota). Les démos et les inscriptions non confirmées n’y figurent pas. `suspended` (2.23.0) indique depuis quand il est suspendu (`0` = il ne l’est pas) |
| POST | `/api/admin/accounts` | `{q, after}` (2.23.0) : la même chose, seulement ceux qui ont `q` dans le nom ou l’e-mail |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` donne (`true`) ou retire (`false`) le rôle. `409` si c’est le premier compte ou le seul administrateur |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` crée un lien à usage unique pour choisir un mot de passe → `200 {sent: true}` s’il a été envoyé par e-mail (`502` en cas d’échec) ou `200 {link, expires_at}` si le serveur n’a pas d’e-mail |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` désactive la vérification en deux étapes de ce compte (`409` s’il ne l’utilise pas) |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}` (2.23.0) suspend le compte (`true`) ou le réactive (`false`). `409` s’il est administrateur |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}` (2.23.0) supprime le compte et toutes ses données. `409` s’il est administrateur |

## Comptabilité {#contabilidad}

| Méthode | Route | Description |
|---|---|---|
| GET | `/api/data` | La comptabilité de l’utilisateur, avec montants décimaux et `ETag`. Si les données enregistrées sont endommagées, `500` avec `code: "data_unreadable"`. Depuis la 2.17.0, répond `{data, etag}`, compressé si tu l’acceptes, et `304` avec `If-None-Match`. Utilise l’`etag` du corps : un proxy qui compresse modifie l’en-tête |
| PUT | `/api/data` | Enregistre `{accounts, entries, seq, currency, budgets, recurring}` en entier ou rien (400 si quelque chose n’est pas valide). Avec `If-Match`, 409 si un autre appareil a enregistré avant ou, depuis la 2.16.1, effacé les données. `413` avec `code: "quota"` s’il dépasse `NEVERRED_USER_MAX_BYTES` et fait grossir le livre |
| DELETE | `/api/data` | `{current, code}` : avec ton mot de passe, efface tes données comptables et ton historique ; il reste une version « Avant de tout effacer » que tu peux restaurer (403 si le mot de passe est faux) |
| GET | `/api/data/snapshots` | Historique des versions : date, motif et taille |
| POST | `/api/data/snapshots` | `{reason: "import"}` enregistre une copie avant d’importer ; depuis la 2.16.1, `{reason: "conflict"}`, avant de résoudre un conflit. Avec `data` (2.17.0), enregistre ces données au lieu de celles du serveur. Si le corps est illisible ou dépasse 10 Mo, `400` (2.23.0) |
| POST | `/api/data/snapshots/<id>/restore` | `{code}` : restaure cette version ; exige `If-Match` et enregistre d’abord l’actuelle |
| GET | `/api/data/snapshots/<id>/download` | Télécharge cette version en JSON |
| GET | `/api/diagnose` | Diagnostic de tes données, en lecture seule |
| POST | `/api/export-log` | Note un export manuel (pour le rappel de sauvegarde) |

Les montants s’écrivent en chiffres avec un point décimal, avec au plus deux décimales et jusqu’à `9999999999999.99`. Les exposants (`1e3`), les séparateurs de milliers et les montants plus grands reçoivent un 400.

Depuis la 2.23.0, si le serveur est occupé par d’autres gros livres, il répond `503` avec `Retry-After` : répète la requête après ce nombre de secondes.

## Marché {#mercado}

| Méthode | Route | Description |
|---|---|---|
| GET | `/api/market/status` | Y a-t-il une clé personnelle ? + nombre de tickers + quota quotidien restant |
| POST | `/api/market/key` | `{key}` enregistre ta clé personnelle Alpha Vantage (elle ne vit que sur le serveur) |
| DELETE | `/api/market/key` | Oublie ta clé Alpha Vantage |
| GET | `/api/market/tickers` | Tes tickers avec dernière clôture et tendance (depuis le cache, sans consommer de quota) |
| POST | `/api/market/tickers` | `{symbol}` ajoute un ticker (le valide et télécharge sa série ; si Alpha Vantage ne répond pas, 429 « ne répond pas », sans consommer de quota) |
| PUT | `/api/market/order` | `{order}` enregistre ton ordre personnalisé des tickers (liste de tes symboles) |
| DELETE | `/api/market/tickers?symbol=X` | Retire un ticker |
| GET | `/api/market/history?symbol=X` | Série quotidienne de clôture (~100 séances ; non ajustée, l’ajustée est premium) + min/max/variation + dividendes/divisions (`&refresh=1` force le téléchargement) |

## Système et télémétrie {#sistema}

| Méthode | Route | Description |
|---|---|---|
| POST | `/api/ping` | `{tab}` signal d’onglet pour l’arrêt automatique (sans authentification). Depuis la 2.16.1, aussi `hidden` et `closing` (facultatifs) : `true` si l’onglet est masqué ou en cours de fermeture. Répond `quit_when_idle` (2.17.0) : avec `false`, les signaux ne sont plus nécessaires |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`. `disk` vaut `"low"` avec moins de 500 Mo libres ; le service public répond alors `503` avec `ok: false`. Avec `NEVERRED_BACKUP_DIR`, `backup` (2.17.0) dit comment s’est passée la dernière copie : `ok`, `failed` ou `pending`. Depuis la 2.18.0, `mail` dit s’il peut envoyer des e-mails et, dans l’app de bureau, `updates` si elle cherche les mises à jour à l’ouverture. Depuis la 2.23.0, l’app de bureau indique aussi `backup`, avec `off` si les sauvegardes automatiques sont désactivées, et `copies: true` si elles sont configurables |
| POST | `/api/telemetry` | Enregistre l’usage des fonctions (403 sans consentement ; 400 avec un événement hors catalogue ou réservé au serveur, comme `modo_*`, `so_*`, `libro_*` ou `cuenta_activa_dia` ; 429 au-delà de 2000 événements par compte et par jour, depuis la 2.17.0) |
| GET | `/api/telemetry-consent` | État de l’option de télémétrie |
| PUT | `/api/telemetry-consent` | `{enabled}` l’active ou la désactive. La désactiver efface ce qui est enregistré sur ton serveur, pas ce qui a déjà été envoyé |
| GET | `/api/telemetry-summary` | Tes événements des 30 derniers jours enregistrés sur ce serveur → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | État des envois au récepteur : s’il y a une destination, le dernier réussi, les échecs et la prochaine tentative |
| POST | `/api/telemetry-forward` | Envoie maintenant ce qui est en attente → `200 {configured, pending, sent}` (403 dans la démo ; 429 si un envoi date de moins d’une minute) |
| PUT | `/api/updates` | `{enabled}` (2.18.0) : si l’app de bureau cherche les mises à jour à l’ouverture. Vaut pour toute l’installation. `404` hors de l’app de bureau. Depuis la 2.23.0, réservé aux administrateurs (`403` avec `code: "admin"`) |
| GET | `/api/backups` | Sauvegardes automatiques de l’app de bureau (2.23.0), réservé aux administrateurs → `200 {enabled, folder, path, last, problem}` : le dossier choisi (`""` = celui de tes données), où elles sont enregistrées, la date de la dernière (`0` = aucune) et ce qui ne va pas (`""`, `missing` si le dossier est introuvable ou `failed`). `404` hors de l’app de bureau ou avec `NEVERRED_BACKUP_DIR` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` enregistre le réglage et répond la même chose. Il fait d’abord la sauvegarde due : s’il ne peut pas, `400` avec `code: "folder"` et rien ne change |
