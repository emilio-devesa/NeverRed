---
layout: page
title: Guide d’utilisation
lang: fr
ref: /guia/
permalink: /fr/guia/
eyebrow: Documentation
description: Installation sur macOS, Windows et Linux, premiers pas et tour des écrans de NeverRed.
---

<div class="doc-grid">
  <a class="doc-card" href="#instalar-en-macos-primera-vez">
    <h3>macOS</h3>
    <p>Première ouverture, Gatekeeper et raccourci par le Terminal.</p>
    <span aria-hidden="true">Aller à la section →</span>
  </a>
  <a class="doc-card" href="#instalar-en-windows-primera-vez">
    <h3>Windows</h3>
    <p>Installeur sans droits d’administrateur, SmartScreen et ZIP portable.</p>
    <span aria-hidden="true">Aller à la section →</span>
  </a>
  <a class="doc-card" href="#entrar">
    <h3>Premiers pas</h3>
    <p>Se connecter, s’inscrire, essayer la démo et comprendre la partie double.</p>
    <span aria-hidden="true">Aller à la section →</span>
  </a>
  <a class="doc-card" href="#diario">
    <h3>Journal et grand livre</h3>
    <p>Écritures, filtres, récurrentes, import CSV et soldes par compte.</p>
    <span aria-hidden="true">Aller à la section →</span>
  </a>
  <a class="doc-card" href="#informes">
    <h3>Rapports et outils</h3>
    <p>Bilan, compte de résultat, budgets, marché et simulateurs.</p>
    <span aria-hidden="true">Aller à la section →</span>
  </a>
  <a class="doc-card" href="#sincronizacion-entre-dispositivos">
    <h3>Synchronisation</h3>
    <p>État entre appareils, conflits et travail hors ligne.</p>
    <span aria-hidden="true">Aller à la section →</span>
  </a>
  <a class="doc-card" href="#telemetria">
    <h3>Télémétrie</h3>
    <p>Ce qui est envoyé si tu l’acceptes, à qui et comment la désactiver.</p>
    <span aria-hidden="true">Aller à la section →</span>
  </a>
</div>

## Installer sur macOS (première fois) {#instalar-en-macos-primera-vez}

1. Télécharge le `.dmg` depuis les [Releases](https://github.com/emilio-devesa/NeverRed/releases) (il fonctionne sur Intel et Apple Silicon), ouvre-le et glisse **NeverRed** dans **Applications**.
2. Double-clique sur NeverRed. Comme l’app n’a pas encore de signature payante d’Apple, macOS la bloque avec le message **« NeverRed.app » n’a pas été ouvert**. Ce n’est pas un virus : clique sur **Terminé**.

   ![Alerte de Gatekeeper]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Alerta.png' | relative_url }})
3. Ouvre **Réglages → Confidentialité et sécurité**, descends jusqu’à la section sécurité et tu verras l’avis de blocage avec le bouton **Ouvrir quand même**. Clique dessus et confirme encore une fois.

   ![Ouvrir quand même dans Confidentialité et sécurité]({{ '/assets/screenshots/NeverRed-MacOS-Ajustes-Privacidad-y-seguridad.png' | relative_url }})

   ![Confirmation]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Confirmación.png' | relative_url }})
4. L’app démarre son serveur et s’ouvre dans ton navigateur. Cela n’arrive que la première fois.

Il faut **Python 3**. Si l’app ne s’ouvre pas, installe-le depuis [python.org](https://www.python.org/downloads/) ou tape `xcode-select --install` dans le Terminal, puis rouvre-la.

Ensuite, l’app s’ouvre normalement. Les mises à jour suivantes arrivent toutes seules depuis l’app et ne demandent pas de refaire cette étape.

> **Raccourci par le Terminal** : si tu préfères sauter les étapes 2 et 3, exécute une seule fois `xattr -cr /Applications/NeverRed.app` avant le premier double-clic (cela retire la marque de téléchargement depuis Internet).

## Installer sur Windows (première fois) {#instalar-en-windows-primera-vez}

1. Télécharge `NeverRed-setup-*.exe` depuis les [Releases](https://github.com/emilio-devesa/NeverRed/releases) et double-clique dessus. L’assistant s’affiche dans la langue de ton Windows (ou te la demande, s’il ne l’a pas) et **installe sans droits d’administrateur** (pour ton utilisateur), avec des raccourcis dans le menu Démarrer et, si tu les coches, sur le bureau.
2. Ouvre NeverRed depuis le menu Démarrer : il démarre son serveur et s’ouvre dans ton navigateur. Pas besoin d’installer Python ni rien d’autre.
3. Le premier lancement peut afficher l’avertissement SmartScreen (**« Windows a protégé votre ordinateur »**). Ce n’est pas un virus : clique sur **Informations complémentaires → Exécuter quand même**. Cela n’arrive que la première fois. Le programme n’a volontairement pas de certificat Authenticode, de même que nous ne signons pas avec un certificat Apple ; l’intégrité est garantie par la signature Ed25519 qui accompagne chaque release.

Tes données sont enregistrées dans `%APPDATA%\NeverRed` et **sont conservées** si un jour tu désinstalles (Applications et fonctionnalités → NeverRed retire le programme, pas les données). Les mises à jour arrivent toutes seules depuis l’app.

Il existe aussi un **ZIP portable** (`NeverRed-windows-*-portable.zip`) pour l’emporter dans un dossier sans rien installer ; il demande Python 3.12 sur l’ordinateur (démarrage avec `NeverRed.bat`, arrêt avec `NeverRed-stop.bat`).

## Se connecter {#entrar}

On commence par la connexion, avec la case **Se souvenir de moi la prochaine fois**.
Au-dessus, tu vois qui a utilisé l’app dans ce navigateur, avec avatar, nom et
adresse masquée (`dem***@...`) : un clic et elle ne demande plus que le mot de passe.
Nouveau ? Onglet **S’inscrire**. Curieux ? **Essayer la démo**, toujours la
dernière de la liste : on entre directement avec 6 mois de données d’exemple,
sans mot de passe. Chaque visiteur a sa propre démo, qui est effacée au bout de quelques heures.

Sur un ordinateur partagé, décoche **Se souvenir de moi la prochaine fois**.
Depuis la 2.17.0, le navigateur ne garde alors ni ton nom, ni ton adresse, ni
une copie de ton livre (seulement les modifications pas encore envoyées), et la
session se termine quand tu le fermes.

Si le serveur ne répond pas, **Travailler hors ligne** ouvre la copie de ton
livre sans demander le mot de passe. Depuis la 2.18.0, cela fonctionne si **Se
souvenir de moi la prochaine fois** était coché à la connexion dans ce
navigateur, si la session est restée ouverte et si elle a servi en ligne au
cours des 30 derniers jours. Tes modifications sont envoyées au retour de la
connexion.

Le bouton soleil ou lune, sur l’écran de connexion et dans l’en-tête, passe du
thème clair au thème sombre. Par défaut, c’est celui du système ; si tu choisis
l’autre, ce navigateur s’en souvient.

Depuis la 2.15.0, l’app existe en dix langues : espagnol, galicien, anglais,
portugais, allemand, français, italien, japonais, chinois et russe. Par défaut,
elle utilise celle de ton navigateur ; tu la changes sur l’écran de connexion ou
dans le menu de ton compte → **Langue**, et ton compte la retient sur tous tes
appareils et pour les e-mails. Les nombres, les dates et les mois suivent la
langue choisie. Tes comptes et tes écritures ne sont pas traduits : ce sont tes données.

## Premiers pas {#primeros-pasos}

Depuis la 2.21.0, la première fois que tu te connectes avec un nouveau compte, une visite en neuf étapes t’apprend à utiliser NeverRed avec ton propre livre. Une fiche dit quoi faire, montre où et assombrit le reste :

1. Tes comptes et leurs soldes initiaux.
2. Tes catégories de dépense.
3. Une écriture entre deux comptes ou plus.
4. Le journal.
5. Le grand livre.
6. Les rapports.
7. Les budgets.
8. Le marché et les simulateurs.
9. Les autres options, dans le menu de ton compte.

Ce que tu ajoutes est enregistré dans ton livre, puis la visite passe à l’étape suivante. Tu peux **Passer l’étape** ou **Quitter la visite**, aussi avec Échap. Si elle est interrompue, elle reprend la fois suivante là où elle en était, même sur un autre appareil ; si tu la quittes, elle ne s’ouvre plus toute seule. Pour la refaire, ou si tu utilisais déjà NeverRed, choisis **Premiers pas** dans le [menu de ton compte](#tu-cuenta).

## L’idée en 30 secondes {#la-idea-en-30-segundos}

Chaque mouvement est enregistré **deux fois** pour le même montant : un **débit** et un **crédit**. Exemple : tu touches 1 500 € → `Débit : Banque 1 500` / `Crédit : Salaires 1 500`. Si quelque chose ne s’équilibre pas, NeverRed ne te laisse pas enregistrer. Chaque montant accepte deux décimales et au maximum 9 999 999 999 999,99. Saisis-le sans séparer les milliers, par exemple 1234,56.

## Onglets {#pestanas}

En haut, il y a quatre onglets : **Accueil**, **Comptabilité**, **Budgets** et **Outils**. Comptabilité regroupe Journal, Grand livre, Comptes et Rapports et, quand tu y reviens, ouvre le dernier utilisé. Les flèches du clavier passent d’un onglet à l’autre. À droite, les pastilles de synchronisation et d’équilibre, le bouton de thème et le menu à ton nom (voir [Ton compte](#tu-cuenta)).

## Accueil {#inicio}

Vue d’ensemble : raccourcis (nouvelle écriture, salaire, dépense, virement) et, en dessous, les rappels de sauvegarde et de budget. Ensuite, les indicateurs (patrimoine net, actif, passif et résultat du mois) avec leur variation par rapport au mois précédent ; le résultat est comparé au mois précédent jusqu’au même jour. En dessous, le graphique revenus vs dépenses (6 mois) avec le taux d’épargne du mois, **Où part l’argent ?** (la dépense du mois par catégorie, avec un trait à la moyenne des trois mois précédents jusqu’au même jour), et, tout en bas, les dernières écritures, chacune avec son débit et son crédit et un bouton **Modifier**, à côté de l’équation comptable en direct avec l’explication de la partie double. Si tu n’as pas exporté de sauvegarde depuis plus de 30 jours, tu verras un rappel avec un bouton direct (exporter compte comme fait). Depuis la 2.22.0, les raccourcis proposent les comptes au plus petit numéro (570 et 700, 600 et 570…) et retiennent dans ce navigateur ceux que tu utilises en enregistrant (sans **Se souvenir de moi la prochaine fois**, jusqu’à ce que tu fermes la page).

## Journal {#diario}

Le livre de toutes tes écritures : créer (avec N lignes), modifier, **dupliquer**, marquer comme **↻ Mensuel**, supprimer et chercher. Elles s’affichent mois par mois avec **‹ Mois précédent / Mois suivant ›** au-dessus de la liste (50 à la fois, avec un bouton **Afficher plus** s’il y en a davantage). Si tu choisis une plage de **dates Du/Au** (même sur plusieurs mois), la navigation par mois disparaît et le titre affiche la plage ; **Revenir au mois en cours** désactive le filtre. Le bouton **Importer un CSV** sert à importer les mouvements de la banque (`date;description;montant`) : l’app reconnaît le séparateur, l’encodage, les dates et les colonnes et, avant d’enregistrer, affiche les totaux, les lignes qu’elle ne comprend pas et les doublons possibles.

En dessous se trouvent les **Écritures récurrentes** : des modèles mensuels (salaire, loyer) et le bouton **Générer les écritures en attente**, qui crée ce qui manque sans doublons.

Si tu as installé NeverRed depuis le navigateur, appuie longuement sur son icône (sur un ordinateur, clic droit) et choisis **Nouvelle écriture** (depuis la 2.23.0 ; l’iPhone et l’iPad ne le permettent pas).

## Grand livre {#mayor}

Mouvements et solde cumulé de chaque compte, avec sa nature (**débitrice** : Actif/Charge ; **créditrice** : Passif/Capitaux propres/Produit) et un filtre de texte. En entrant, le compte qui a le plus de mouvements s’ouvre. Pour l’actif et le passif, un graphique montre l’évolution du solde ; touche-le ou pointe-le pour voir le solde de chaque jour. Le lien **Vue mensuelle** affiche un mois avec sa navigation (‹ Mois précédent / Mois suivant ›) et une ligne de **solde initial** ; **Vue globale** revient à la liste complète.

## Comptes {#cuentas}

Ton plan de comptes en 5 familles. Crée, modifie ou archive des comptes : archiver masque le compte des listes déroulantes, mais son solde compte toujours dans tous les rapports. Si tu modifies ou dupliques une écriture qui utilise un compte archivé, elle le conserve et il apparaît marqué « archivé ». Depuis la 2.21.0, en créant un compte d’actif ou de passif, tu peux indiquer son **solde initial** : combien il y a ou combien tu dois aujourd’hui. Il est enregistré comme une écriture à la date du jour en contrepartie de « Capital initial ». Si le compte n’a pas encore de mouvements, tu peux aussi l’indiquer en le modifiant.

## Rapports {#informes}

Le bilan et le compte de résultat côte à côte en haut. En dessous, **Du revenu à l’épargne** (chaque dépense du mois soustraite des revenus jusqu’à ce qui reste, avec son propre sélecteur de mois), le **taux d’épargne** des 12 derniers mois et la **dépense par jour** des 26 dernières semaines (touche un jour pour voir son montant ; aussi en tableau, par jours et par semaines). Ensuite, **Évolution des actifs** et **Évolution des passifs** (solde quotidien sur ~180 jours plus leur total, avec la valeur sous le pointeur et un tableau de fins de mois) et la **Balance de vérification** (téléchargeable en CSV) : les trois cartes se replient pour une page plus compacte. Le lien **Vue mensuelle** du résultat affiche un mois avec sa navigation (‹ Mois précédent / Mois suivant ›) ; **Revenir à la vue cumulée** rétablit le total.

## Budgets {#presupuestos}

Un onglet à part avec les **budgets du mois** : fixe une limite à chaque compte de charge et tu es averti à 80 % et quand tu la dépasses. Un trait sur chaque barre marque la part du mois déjà écoulée : si la barre le dépasse, tu vas plus vite que le rythme, en supposant une dépense répartie également (un loyer en début de mois la fait avancer). Les alertes apparaissent aussi dans Accueil, avec les mots « Proche de la limite » ou « Dépassé » ; la barre d’un budget dépassé est hachurée.

## Outils {#herramientas}

Trois utilitaires qui ne touchent pas à ta comptabilité.

**Marché** : ajoute des tickers de valeurs cotées (AAPL, GOOG, AIR.MC…) et vois leur graphique des derniers mois en vert (à la hausse), rouge (à la baisse) ou blanc (stable), avec plus hauts, plus bas et variation sur la période ; le nom de chaque ticker renvoie à sa fiche Yahoo Finance. Il faut ta **clé gratuite Alpha Vantage** (25 requêtes/jour) : tu la demandes en une minute sur [alphavantage.co/support](https://www.alphavantage.co/support/) et tu la colles en bas de l’onglet. Chaque utilisateur garde la sienne ; l’app te montre combien de quota quotidien il te reste et met chaque série en cache 24 h pour ne pas le gaspiller. Les tickers se réordonnent en les faisant glisser (ou avec ↑/↓) et l’ordre est conservé. Si quelque chose échoue, le message t’indique si c’est la connexion, le rythme des requêtes ou le quota quotidien.

**Simulateur de prêt** : montant, taux nominal annuel, années, capitalisation (quotidienne, mensuelle, trimestrielle, semestrielle ou annuelle) et périodicité des échéances → mensualité constante, total, intérêts et TAEG, avec un graphique annuel empilé (capital/intérêts) et un tableau année par année. Dans **Différé, frais et remboursements anticipés** : mois de différé, frais de dossier et de remboursement anticipé, remboursements partiels (en réduisant l’échéance ou la durée) et remboursement total à un mois donné.

**Simulateur de placement** : capital initial, versement (avec sa fréquence et son moment), rendement annuel, capitalisation et années → versé, valeur finale et gain à intérêts composés, avec un graphique annuel empilé et un tableau année par année. Dans **Hausse des versements, retraits, frais, impôts et inflation** : hausse annuelle, retraits, frais de gestion, impôt sur le gain et inflation.

Les deux se recalculent seuls dès que tu modifies une donnée (aussi avec Entrée ou le bouton **Calculer**). Ce sont des estimations.

Tout est calculé dans ton navigateur : rien n’est enregistré ni envoyé.

## Ton compte {#tu-cuenta}

Le bouton à ton nom, en haut à droite, ouvre le menu de ton compte. Tout en haut, **Premiers pas** relance la [visite](#primeros-pasos). Dans **Compte** : changer ton nom, ton e-mail ou ton mot de passe, la [vérification en deux étapes](#dos-pasos), la langue, voir les sessions actives, avec le navigateur et le système de chacune (et fermer les autres), la télémétrie et, dans l’app de bureau, **Chercher les mises à jour à l’ouverture**. Si ton compte est administrateur, aussi [**Gérer les comptes utilisateur**](#administrar-cuentas). Dans **Données** : exporter, importer, l’historique, les [sauvegardes automatiques](#copias-automaticas) de l’app de bureau et la devise. À part et en rouge, les **Actions qui effacent des données** : tout effacer ou supprimer ton compte avec toutes ses données. **Quitter** ferme la session. Le menu se ferme avec Échap ou en touchant à côté. Mot de passe oublié ? Le lien de récupération de l’écran de connexion arrive par e-mail, et seulement si le serveur a un SMTP configuré (`NEVERRED_SMTP_*`, voir [Déploiement]({{ '/fr/despliegue/' | relative_url }}#variables)). L’app de bureau ne peut pas l’envoyer : suis les étapes de la [section suivante](#recuperar-sin-correo).

Depuis la 2.23.0, pour **Changer l’e-mail**, tu saisis le nouveau et ton mot de passe (et ton code, si tu utilises la vérification). Si le serveur envoie des e-mails, un code arrive à la nouvelle adresse et rien ne change tant que tu ne l’as pas saisi ; l’ancienne adresse est prévenue.

Depuis la 2.23.0 aussi, si le serveur envoie des e-mails, tu en reçois un quand ton mot de passe, ton e-mail, ta vérification en deux étapes ou tes codes de récupération changent, quand ton compte est supprimé et quand on s’y connecte depuis un nouveau navigateur. Si ce n’était pas toi, change ton mot de passe : les autres sessions se ferment.

Un mot de passe compte au moins 8 caractères. Depuis la 2.23.0, tu ne peux pas en choisir un de ceux qu’on essaie en premier : les plus courants, une rangée du clavier, quelque chose de répété, ou ton nom ou ton e-mail. Trois ou quatre mots à la suite en font un bon.

## Récupérer le mot de passe sans e-mail {#recuperar-sin-correo}

Si un autre compte de cette installation est administrateur, il peut te créer le lien dans [Gérer les comptes utilisateur](#administrar-cuentas) (depuis la 2.22.0). Sinon, suis ces étapes.

L’app de bureau ne peut pas envoyer d’e-mails, mais depuis la 2.18.0 elle peut écrire le lien dans un fichier de ton ordinateur :

1. Quitte NeverRed, attends une demi-minute, le temps qu’elle s’arrête, et ouvre-la avec `NEVERRED_DEBUG=1` :
   - macOS, dans le Terminal : `NEVERRED_DEBUG=1 /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux : `NEVERRED_DEBUG=1 ./NeverRed-X.Y.Z.AppImage`
   - Windows, dans l’**Invite de commandes** : d’abord `set NEVERRED_DEBUG=1`, puis `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Sur l’écran de connexion, choisis **Mot de passe oublié ?**, saisis l’adresse de ton compte et appuie sur **Envoyer le lien**.
3. Ouvre `server.log` et copie dans le navigateur le lien qui contient `#reset=`. Il est valable une heure et une seule fois. Le fichier se trouve dans `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) ou `%APPDATA%\NeverRed` (Windows).
4. Saisis le nouveau mot de passe, quitte NeverRed et ouvre-la comme d’habitude.

## Vérification en deux étapes {#dos-pasos}

Depuis la 2.20.0, tu peux exiger, en plus du mot de passe, un code à 6 chiffres qui s’affiche sur ton téléphone et change toutes les 30 secondes : ainsi, personne n’entre avec ton seul mot de passe. Elle est proposée à la création du compte et, si tu en avais déjà un, à ta prochaine connexion. **Pas maintenant** la remet à plus tard ; tu l’actives quand tu veux dans le menu de ton compte → **Vérification en deux étapes**. Sur un serveur public, elle est obligatoire.

1. Installe sur le téléphone une application d’authentification : Google Authenticator, Microsoft Authenticator, Aegis…
2. Scanne le code QR avec elle. Si NeverRed est ouverte sur ce même téléphone, utilise **Tu ne peux pas le scanner ?**.
3. Saisis les 6 chiffres et appuie sur **Activer**. Les autres sessions sont fermées.
4. Garde les dix **codes de récupération** ailleurs que sur le téléphone. Chacun permet de se connecter une fois sans l’application, et ils ne seront plus affichés.

Un code est aussi demandé pour tout effacer, supprimer le compte, changer le mot de passe ou restaurer une version. Chaque code ne sert qu’une fois : pour deux actions de suite, attends le suivant. Si un code correct est refusé, vérifie que le téléphone et l’ordinateur sont à l’heure.

Au même endroit, tu peux **Changer de téléphone**, créer de **Nouveaux codes de récupération** ou **Désactiver la vérification**.

## Se connecter sans le téléphone ni les codes {#sin-movil}

Sans le téléphone, connecte-toi avec un code de récupération : quand le code t’est demandé, appuie sur **Utiliser un code de récupération**. Si tu ne les as pas non plus et que NeverRed est sur ton ordinateur :

1. Quitte NeverRed, attends une demi-minute, le temps qu’elle s’arrête, et ouvre-la avec `NEVERRED_2FA_OFF` et l’e-mail de ton compte :
   - macOS, dans le Terminal : `NEVERRED_2FA_OFF=toi@exemple.fr /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux : `NEVERRED_2FA_OFF=toi@exemple.fr ./NeverRed-X.Y.Z.AppImage`
   - Windows, dans l’**Invite de commandes** : d’abord `set NEVERRED_2FA_OFF=toi@exemple.fr`, puis `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Connecte-toi avec ton mot de passe, qui ne change pas.
3. Quitte NeverRed et ouvre-la comme d’habitude. Tu peux la réactiver dans le menu de ton compte.

Si NeverRed est sur un serveur, demande à la personne qui l’administre : depuis la 2.22.0, elle peut la désactiver dans [Gérer les comptes utilisateur](#administrar-cuentas). **Mot de passe oublié ?** ne la désactive pas.

## Gérer les comptes utilisateur {#administrar-cuentas}

Depuis la 2.22.0, le premier compte de chaque installation est **administrateur** (s’il y en avait déjà plusieurs, le plus ancien). Le menu de son compte contient **Gérer les comptes utilisateur** : la liste de tous, avec leur nom, leur e-mail, l’espace qu’ils occupent et s’ils utilisent la vérification en deux étapes. Depuis la 2.23.0, on peut chercher par nom ou par e-mail. De la comptabilité des autres, il ne voit rien de plus. Pour chaque compte, il peut :

- **Rendre administrateur** ou **Rendre standard**. Le rôle ne peut pas être retiré au premier compte.
- **Réinitialiser le mot de passe** : crée un lien pour en choisir un autre, valable une heure et une seule fois. Si le serveur envoie des e-mails, cette personne le reçoit ; sinon, comme dans l’app de bureau, il s’affiche pour que tu le lui donnes.
- **Désactiver la vérification** en deux étapes pour qui n’a plus ni son téléphone ni ses codes.
- **Suspendre** (depuis la 2.23.0) : ferme ses sessions et empêche de s’y connecter. Ses données ne sont pas touchées, et **Réactiver** l’annule.
- **Supprimer** (depuis la 2.23.0) : efface le compte et toute sa comptabilité, par exemple si une personne qui ne peut plus se connecter le demande. C’est irréversible.

Chaque changement demande le mot de passe de la personne qui le fait, et son code si elle utilise la vérification. Si l’e-mail est configuré, l’autre personne est prévenue. Le seul compte administrateur ne peut pas être supprimé tant qu’il y en a d’autres. Les administrateurs ne peuvent être ni suspendus ni supprimés : il faut d’abord les rendre standard.

Si tu as un serveur, regarde dans Déploiement [que faire du premier compte]({{ '/fr/despliegue/' | relative_url }}#primera-cuenta).

## Synchronisation entre appareils {#sincronizacion-entre-dispositivos}

La pastille de synchronisation, dans l’en-tête, indique l’état : ✓ synchronisé, ● envoi en cours, ⚠ à vérifier. Si tu modifies à deux endroits en même temps, l’app t’avertit et tu choisis : recharger ces données ou garder les tiennes. L’avis indique combien d’écritures changent dans chaque copie, et celle que tu écartes passe d’abord dans l’[historique](#historial). Et si tout a été effacé depuis un autre appareil, l’app te demande avant de renvoyer ta copie. Depuis la 2.23.0, en revenant dans l’app, tu vois ce que tu as changé sur un autre appareil.

Si le serveur ne répond pas à la connexion, l’écran de connexion propose **Réessayer la connexion** et **Travailler hors ligne** ([quand c’est possible](#entrar)). Si la connexion tombe pendant que tu travailles, un avis l’indique, tes modifications restent dans ce navigateur et l’app, qui cherche le serveur toutes les 20 secondes, les envoie à son retour. Si le livre a aussi changé ailleurs, elle te demande d’abord : tes données ne sont jamais remplacées toutes seules. Si tu te déconnectes avec des modifications non synchronisées, elle te prévient.

## Historique et sauvegardes {#historial}

Le groupe **Données** du menu de ton compte réunit Exporter, Importer et **Historique**, qui montre les versions enregistrées sur le serveur : au plus une automatique par heure, une autre à l’import, une autre de la copie que tu écartes dans un conflit et une autre avant de restaurer. Tu peux les télécharger ou les restaurer. Les 20 dernières sont conservées (5 Mo par utilisateur), ou moins si le serveur manque de place pour l’historique. **Tout effacer** demande ton mot de passe et les supprime toutes sauf une copie de ce que tu effaces, au cas où tu changerais d’avis. Elles ne remplacent pas pour autant une sauvegarde : exporte ton JSON de temps en temps.

Si tes données enregistrées sont endommagées, l’app l’explique et te propose de restaurer la dernière version valide. Si tu importes un fichier non valide, tes données ne changent pas. S’il contient des numéros d’écriture en double, l’app les renumérote et le résumé dit combien.

## Sauvegardes automatiques (app de bureau) {#copias-automaticas}

Depuis la 2.23.0, chaque jour où elle est utilisée, l’app de bureau enregistre une sauvegarde de tous les comptes dans le dossier `backups` de tes données et garde les 14 dernières. Dans le menu de ton compte → **Sauvegardes automatiques**, un compte administrateur peut choisir un autre dossier, de préférence sur un autre disque ou dans celui de ton cloud, ou les désactiver. Chaque ordinateur y a le sien. Si le dossier est introuvable, l’app le signale dans Accueil. Elles ne sont pas chiffrées : toute personne qui peut ouvrir le dossier peut les lire.

## Récupérer une sauvegarde automatique {#recuperar-copia}

La sauvegarde contient tous les comptes tels qu’ils étaient ce jour-là ; ce qui a été saisi après n’y est pas. Si tu veux seulement annuler quelque chose à toi, regarde d’abord l’**Historique**.

1. Ferme NeverRed et attends une demi-minute qu’il s’arrête.
2. Dans le dossier de tes données, renomme `neverred.db` en `neverred-avant.db`, et fais de même avec `neverred.db-wal` et `neverred.db-shm` s’ils existent. C’est `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) ou `%APPDATA%\NeverRed` (Windows).
3. Copies-y celle que tu veux, par exemple `backups/neverred-20261230-101500.db` (année, mois, jour et heure), et nomme-la `neverred.db`.
4. Ouvre NeverRed et connecte-toi avec l’e-mail et le mot de passe que tu avais ce jour-là. Si l’app annonce deux versions, choisis **Recharger ces données**.

Sur un autre ordinateur, la vérification en deux étapes demande un code de récupération et il faut saisir de nouveau la clé Alpha Vantage.

## Télémétrie (facultative) {#telemetria}

Elle est **désactivée** tant que tu ne l’acceptes pas. Si tu l’acceptes, sont enregistrés le nombre de fois où tu utilises chaque fonction et à quelle heure, la version de l’app, le système d’exploitation et le nombre d’envois. Depuis la 2.13.0, sont aussi comptés les enregistrements et imports échoués (seulement le type d’erreur), les temps de chargement et d’enregistrement par tranches, tes premiers pas (bienvenue, premier compte, première écriture, première sauvegarde), les écritures de la démo à part, le mode d’installation (bureau, Docker ou serveur), la version principale du système, les comptes actifs par jour et la taille du livre par tranches. Depuis la 2.15.0, également la langue de l’interface et le pays approximatif, que le récepteur déduit de l’adresse IP de chaque envoi sans conserver l’adresse. Jamais de montants, textes, noms, e-mails ni messages d’erreur.

Dans les paquets officiels, ces données sont envoyées à la personne qui maintient NeverRed avec un identifiant aléatoire et fixe de ton installation : elles sont pseudonymes, pas anonymes. Elles sont conservées sans limite de durée, pour comparer l’utilisation de NeverRed d’une année à l’autre. Depuis le code ou avec Docker, il n’y a pas de récepteur et rien ne sort de ton serveur.

Tu peux la modifier dans le menu de ton compte → **Télémétrie**. La désactiver efface ce qui est enregistré sur ton ordinateur, mais ce qui a déjà été envoyé reste chez le récepteur. Depuis la 2.9.2, la question est reposée à ceux qui l’avaient acceptée, car ce qui est envoyé est mieux expliqué, puis à nouveau dans la 2.13.0 et la 2.15.0, car davantage de données sont envoyées. Tant que tu ne réponds pas, rien n’est enregistré.

## Fermer l’app (macOS et Windows) {#cerrar-la-app}

Sur macOS, NeverRed vit dans le Dock tant qu’elle est ouverte. Quand tu la quittes (cmd+Q ou clic droit → Quitter), le serveur s’arrête sans laisser d’activité en arrière-plan. Sur Windows, ferme la fenêtre du navigateur : rien d’autre ne reste actif dans ton compte utilisateur. Sur les deux systèmes, si tu fermes le **dernier onglet** de NeverRed dans le navigateur, tout s’éteint seul en une vingtaine de secondes. Tes autres onglets ne sont pas touchés.

## Si le port 8000 est occupé {#puerto}

Depuis la 2.18.0, si un autre programme utilise le port 8000, l’app de bureau s’ouvre sur le premier libre jusqu’au 8009. Le navigateur garde séparément ce qui concerne chaque port (le thème choisi et la copie pour travailler hors ligne) ; tes données sont toujours les mêmes.

## Mises à jour (toutes plateformes) {#actualizaciones}

À l’ouverture, l’app vérifie s’il y a une nouvelle version : tu verras la boîte de dialogue du système avec les changements et trois options : **Installer** (télécharge, remplace et rouvre toute seule), **Ignorer cette version** ou **Plus tard**.

Pour le savoir, l’app interroge GitHub, qui voit ton adresse IP mais aucune de tes données ; avec une connexion lente, elle attend 6 secondes au maximum. Depuis la 2.18.0, tu peux le désactiver dans le menu de ton compte → **Chercher les mises à jour à l’ouverture** : cela vaut pour toutes les personnes qui utilisent cette installation et, depuis la 2.23.0, seul un compte administrateur peut le changer.
