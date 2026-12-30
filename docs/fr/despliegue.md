---
layout: page
title: Déploiement
lang: fr
ref: /despliegue/
permalink: /fr/despliegue/
eyebrow: Documentation
description: Docker, VPS avec Python, variables d’environnement et sauvegardes.
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">Copier</button>
    </header>
    <p>L’image est publiée sur GHCR à chaque release. La base de données persiste dans le volume <code>neverred-data</code>.</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Ton propre serveur</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Copier</button>
    </header>
    <p>Lance le serveur avec Python et publie-le uniquement en HTTPS, derrière Caddy ou avec TLS direct.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

L’image est construite et publiée par le workflow de Release à chaque tag (`ghcr.io/emilio-devesa/neverred:2.23.0`). `:2.23` et `:latest` désignent cette image dès que la Release est publiée. Tu peux aussi utiliser le `compose.yaml` fourni : `docker compose up -d --build`. La base de données persiste dans le volume.

Depuis la 2.19.0, l’image fonctionne aussi sur `arm64` (Raspberry Pi et serveurs ARM, avec un système 64 bits). De plus, avec `compose.yaml`, le conteneur ne peut écrire que dans `/data` et `/tmp` et occupe au plus 512 Mo de mémoire (`mem_limit`) : si tu gardes les copies ou la clé dans un autre dossier, monte-le comme volume. Sur un service public, où beaucoup de gros livres peuvent être enregistrés en même temps, porte cette limite à 1 Go.

L’exemple n’écoute que sur ton ordinateur. Pour y accéder depuis un autre, place devant un proxy avec TLS : n’expose pas le port en clair. Laisse le port sur `127.0.0.1` même derrière Caddy : publié sur tout le réseau, on pourrait entrer sans chiffrement et sans passer par lui (ni par `ufw`).

## VPS classique {#vps}

Sers toujours en **HTTPS** : derrière Caddy avec TLS automatique (exemple dans `Caddyfile`) ou avec TLS direct via `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## Le premier compte {#primera-cuenta}

Depuis la 2.22.0, le premier compte créé est l’administrateur et ce rôle ne peut pas lui être retiré : crée-le toi-même avant de donner l’adresse à qui que ce soit. Si, sur un serveur que tu avais déjà, le plus ancien n’est pas le tien, démarre-le une fois avec `NEVERRED_ADMIN` et l’e-mail de ton compte ; le premier le restera aussi. [Ce qu’il peut faire]({{ '/fr/guia/' | relative_url }}#administrar-cuentas).

## Variables d’environnement {#variables}

| Variable | Défaut | À quoi elle sert |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Écoute |
| `NEVERRED_DB` | `backend/neverred.db` | Chemin de la base (`/data/neverred.db` dans Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | HTTPS direct |
| `NEVERRED_SESSION_DAYS` | `30` | Expiration des sessions |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Expiration par inactivité |
| `NEVERRED_TRUST_PROXY` | — | `1` seulement si ton proxy (Caddy, nginx) est de confiance et que personne ne peut atteindre le serveur sans passer par lui : la limitation se fait alors sur l’IP réelle, la dernière valeur de `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = métriques de latence par requête (JSON sur la console) ; `NEVERRED_LOG_FILE` les écrit dans un fichier. Sans corps et sans `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Clé du serveur pour Outils → Marché (chaque utilisateur peut aussi enregistrer la sienne) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = arrête le serveur à la fermeture du dernier onglet (mode `.app` macOS) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Secondes entre la fermeture du dernier onglet et l’arrêt du serveur |
| `NEVERRED_NO_UPDATE` | — | `1` = l’app de bureau ne cherche pas les mises à jour et masque ce réglage |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Protection contre la force brute, par IP et par action (entrer, s’inscrire, récupérer le mot de passe…). Un réseau IPv6 /64 compte comme un seul client |
| `NEVERRED_BACKUP_DIR` | — | Dossier où le serveur fait une copie quotidienne de la base (en garde 14). De préférence hors du volume ou du disque de la base. Depuis la 2.17.0, il vérifie chaque copie avant de la valider. Dans l’app de bureau, elle prime sur le réglage **Sauvegardes automatiques** (2.23.0) |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | E-mails du compte : récupération, confirmation et, depuis la 2.23.0, avis de sécurité. Sans SMTP, aucun n’est envoyé. Port 587 (STARTTLS) ou, depuis la 2.23.0, 465 (chiffré dès le départ) |
| `NEVERRED_DEBUG` | — | `1` = sans SMTP, affiche le lien de récupération sur la console. Usage local uniquement |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Liens des e-mails |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = service public : confirmer l’e-mail avant de créer le compte, accepter les conditions, vérification en deux étapes obligatoire (2.20.0) et quota par livre. Exige SMTP et `NEVERRED_APP_URL` pour démarrer |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | Depuis la 2.23.0, les données du prestataire du service pour la politique de confidentialité et les conditions : nom, numéro fiscal, adresse, contact, fournisseur et pays de l’hébergement et de l’envoi des e-mails, et nombre de jours de conservation du journal des visites et des sauvegardes. Avec `NEVERRED_VERIFY_EMAIL=1`, le démarrage signale celles qui manquent |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | Nouveaux comptes par IP et par jour avec `NEVERRED_VERIFY_EMAIL=1` (`0` = sans limite). Augmente-le si beaucoup d’utilisateurs partagent la même IP |
| `NEVERRED_USER_MAX_BYTES` | `0` (5 Mo avec `NEVERRED_VERIFY_EMAIL=1`) | Taille maximale du livre de chaque utilisateur. Un enregistrement qui la dépasse n’est refusé que s’il fait grossir le livre |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | Depuis la 2.17.0, Mo que peut occuper l’historique des versions de tout le serveur (`0` = sans limite). Au-delà, les versions les plus anciennes de qui en occupe le plus sont supprimées, jamais la dernière de quelqu’un |
| `NEVERRED_INACTIVE_DAYS` | `0` (jamais) | Jours sans connexion après lesquels un e-mail d’avertissement est envoyé ; le compte est supprimé 30 jours plus tard si personne ne se connecte. Ne s’applique pas aux administrateurs (2.22.0) ni aux comptes suspendus (2.23.0) |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | `secret.key` à côté de la base | Clé qui chiffre dans la base les clés Alpha Vantage et, depuis la 2.20.0, celles de la vérification en deux étapes. Garde-la hors du volume des sauvegardes et fais-en une copie à part : sans elle, on ne se connecte qu’avec un code de récupération |
| `NEVERRED_2FA_OFF` | — | Depuis la 2.20.0, e-mail du compte dont la vérification en deux étapes est désactivée au démarrage. Retire la variable ensuite. [Quand l’utiliser]({{ '/fr/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | Depuis la 2.22.0, e-mail du compte qui devient administrateur au démarrage, si le premier n’est pas le tien. Retire la variable ensuite. [Le premier compte](#primera-cuenta) |
| `NEVERRED_VERSION` | (de `backend/config.py`) | Remplace la version qu’annonce `/api/health` ; mieux vaut ne pas y toucher |

Depuis la 2.15.0, les e-mails du compte partent dans la langue de chaque utilisateur (en espagnol s’il n’en a choisi aucune).

## Télémétrie {#telemetria}

Un serveur lancé depuis le code ou avec Docker n’a pas de récepteur de télémétrie : il n’envoie rien. Les paquets de bureau officiels en ont un, mais ne le contactent pas tant que quelqu’un de l’installation ne l’accepte pas. Plus de détails dans le [guide d’utilisation]({{ '/fr/guia/' | relative_url }}#telemetria).

## Sauvegardes {#copias}

```bash
python3 backend/backup.py   # backend/backups/, garde les 14 dernières
```

Automatise-la par cron chaque nuit (voir l’en-tête du script) ou laisse le serveur s’en charger avec `NEVERRED_BACKUP_DIR`. Dans Docker, fais pointer ce dossier vers un second volume ou un dossier de l’hôte : dans le volume de la base, il serait perdu avec elle. L’app exporte aussi du JSON à la main.

L’historique des versions de l’app ne remplace pas ces sauvegardes : il vit dans la même base de données.

Jusqu’à la 2.22.0, ce qui était supprimé pouvait rester dans la base de données et dans les sauvegardes faites ensuite (pas avec Docker). Depuis la 2.23.0, c’est écrasé, et le premier démarrage nettoie ce qui restait : il lui faut sur le disque un espace libre égal au double de la base de données. Les anciennes sauvegardes ne changent pas : supprime celles dont tu n’as plus besoin.
