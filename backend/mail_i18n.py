"""Textos de los correos de la cuenta en cada idioma de la interfaz (2.15.0).

El idioma es el de la cuenta (`users.lang`); sin él, o con uno desconocido, el
correo sale en español como hasta ahora. Los marcadores son los de
`str.format`: {ttl} (plazo del enlace), {link} y {date}.
"""
import time

LANGS = ("es", "gl", "en", "pt", "de", "fr", "it", "ja", "zh", "ru")
DEFAULT = "es"

# Unidades del plazo: (singular, plural) o, en ruso, (1, 2-4, 5+).
UNITS = {
    "es": {"day": ("día", "días"), "hour": ("hora", "horas"), "minute": ("minuto", "minutos")},
    "gl": {"day": ("día", "días"), "hour": ("hora", "horas"), "minute": ("minuto", "minutos")},
    "en": {"day": ("day", "days"), "hour": ("hour", "hours"), "minute": ("minute", "minutes")},
    "pt": {"day": ("dia", "dias"), "hour": ("hora", "horas"), "minute": ("minuto", "minutos")},
    "de": {"day": ("Tag", "Tagen"), "hour": ("Stunde", "Stunden"), "minute": ("Minute", "Minuten")},
    "fr": {"day": ("jour", "jours"), "hour": ("heure", "heures"), "minute": ("minute", "minutes")},
    "it": {"day": ("giorno", "giorni"), "hour": ("ora", "ore"), "minute": ("minuto", "minuti")},
    "ja": {"day": ("日", "日"), "hour": ("時間", "時間"), "minute": ("分", "分")},
    "zh": {"day": ("天", "天"), "hour": ("小时", "小时"), "minute": ("分钟", "分钟")},
    "ru": {"day": ("день", "дня", "дней"), "hour": ("час", "часа", "часов"),
           "minute": ("минуту", "минуты", "минут")},
}

DATE_FORMAT = {"de": "%d.%m.%Y", "ru": "%d.%m.%Y", "ja": "%Y/%m/%d", "zh": "%Y/%m/%d"}

T = {
    "es": {
        "reset": ("NeverRed: recupera tu contraseña",
                  "Hola,\n\nPide cambiar tu contraseña en NeverRed (caduca en {ttl}):\n{link}\n\n"
                  "Si no fuiste tú, ignora este correo.\n"),
        "verify": ("NeverRed: confirma tu correo",
                   "Hola,\n\nConfirma tu correo para empezar a usar NeverRed (caduca en {ttl}):\n{link}\n\n"
                   "Si no te has registrado, ignora este correo: la cuenta se borrará sola.\n"),
        "existing": ("NeverRed: ya tienes una cuenta",
                     "Hola,\n\nAlguien ha intentado crear una cuenta de NeverRed con este correo, "
                     "pero ya tienes una. Entra en:\n{link}\n\nSi no recuerdas la contraseña, "
                     "usa «¿Olvidaste tu contraseña?». Si no fuiste tú, ignora este correo.\n"),
        "inactive": ("NeverRed: tu cuenta se borrará por inactividad",
                     "Hola,\n\nHace tiempo que no entras en NeverRed. Si no entras antes del {date}, "
                     "tu cuenta y toda tu contabilidad se borrarán de este servidor.\n\n"
                     "Para conservarla, solo tienes que entrar:\n{link}\n\n"
                     "Si prefieres irte, puedes exportar una copia de tus datos antes.\n"),
        "admin_reset": ("NeverRed: elige una contraseña nueva",
                        "Hola,\n\nQuien administra tu servidor de NeverRed te envía este enlace para que elijas "
                        "una contraseña nueva (caduca en {ttl}):\n{link}\n\nHasta que lo hagas, vale la de "
                        "ahora. Si no lo has pedido, pregúntale antes de abrirlo.\n"),
        "admin_on": ("NeverRed: tu cuenta es administradora",
                     "Hola,\n\nTu cuenta de NeverRed ahora es administradora. En su menú tienes «Administrar "
                     "cuentas», para ayudar a quien no pueda entrar en la suya:\n{link}\n\n"
                     "Si no lo esperabas, habla con quien administra el servidor.\n"),
        "admin_off": ("NeverRed: tu cuenta ya no es administradora",
                      "Hola,\n\nTu cuenta de NeverRed ya no es administradora. Tu contabilidad no cambia:\n{link}\n\n"
                      "Si no lo esperabas, habla con quien administra el servidor.\n"),
        "second_factor_off": ("NeverRed: verificación en dos pasos quitada",
                              "Hola,\n\nQuien administra tu servidor de NeverRed ha quitado la verificación en "
                              "dos pasos de tu cuenta. Puedes activarla otra vez cuando entres:\n{link}\n\n"
                              "Si no lo has pedido, cambia tu contraseña y habla con quien administra el servidor.\n"),
    },
    "gl": {
        "reset": ("NeverRed: recupera o teu contrasinal",
                  "Ola,\n\nPediches cambiar o teu contrasinal en NeverRed (caduca en {ttl}):\n{link}\n\n"
                  "Se non fuches ti, ignora este correo.\n"),
        "verify": ("NeverRed: confirma o teu correo",
                   "Ola,\n\nConfirma o teu correo para comezar a usar NeverRed (caduca en {ttl}):\n{link}\n\n"
                   "Se non te rexistraches, ignora este correo: a conta borrarase soa.\n"),
        "existing": ("NeverRed: xa tes unha conta",
                     "Ola,\n\nAlguén intentou crear unha conta de NeverRed con este correo, "
                     "pero xa tes unha. Entra en:\n{link}\n\nSe non lembras o contrasinal, "
                     "usa «Esqueciches o contrasinal?». Se non fuches ti, ignora este correo.\n"),
        "inactive": ("NeverRed: a túa conta borrarase por inactividade",
                     "Ola,\n\nHai tempo que non entras en NeverRed. Se non entras antes do {date}, "
                     "a túa conta e toda a túa contabilidade borraranse deste servidor.\n\n"
                     "Para conservala, só tes que entrar:\n{link}\n\n"
                     "Se prefires marchar, podes exportar unha copia dos teus datos antes.\n"),
        "admin_reset": ("NeverRed: escolle un contrasinal novo",
                        "Ola,\n\nQuen administra o teu servidor de NeverRed envíache esta ligazón para que escollas "
                        "un contrasinal novo (caduca en {ttl}):\n{link}\n\nAta que o fagas, vale o de "
                        "agora. Se non o pediches, pregúntalle antes de abrila.\n"),
        "admin_on": ("NeverRed: a túa conta é administradora",
                     "Ola,\n\nA túa conta de NeverRed agora é administradora. No seu menú tes «Administrar "
                     "contas», para axudar a quen non poida entrar na súa:\n{link}\n\n"
                     "Se non o esperabas, fala con quen administra o servidor.\n"),
        "admin_off": ("NeverRed: a túa conta xa non é administradora",
                      "Ola,\n\nA túa conta de NeverRed xa non é administradora. A túa contabilidade non cambia:\n{link}\n\n"
                      "Se non o esperabas, fala con quen administra o servidor.\n"),
        "second_factor_off": ("NeverRed: verificación en dous pasos quitada",
                              "Ola,\n\nQuen administra o teu servidor de NeverRed quitou a verificación en "
                              "dous pasos da túa conta. Podes activala outra vez cando entres:\n{link}\n\n"
                              "Se non o pediches, cambia o teu contrasinal e fala con quen administra o servidor.\n"),
    },
    "en": {
        "reset": ("NeverRed: reset your password",
                  "Hello,\n\nYou asked to change your NeverRed password (the link expires in {ttl}):\n{link}\n\n"
                  "If it wasn't you, ignore this email.\n"),
        "verify": ("NeverRed: confirm your email",
                   "Hello,\n\nConfirm your email to start using NeverRed (the link expires in {ttl}):\n{link}\n\n"
                   "If you didn't sign up, ignore this email: the account will be deleted on its own.\n"),
        "existing": ("NeverRed: you already have an account",
                     "Hello,\n\nSomeone tried to create a NeverRed account with this email, "
                     "but you already have one. Sign in at:\n{link}\n\nIf you don't remember the password, "
                     "use \"Forgot your password?\". If it wasn't you, ignore this email.\n"),
        "inactive": ("NeverRed: your account will be deleted for inactivity",
                     "Hello,\n\nYou haven't signed in to NeverRed for a while. If you don't sign in before {date}, "
                     "your account and all your bookkeeping will be deleted from this server.\n\n"
                     "To keep it, just sign in:\n{link}\n\n"
                     "If you'd rather leave, you can export a copy of your data first.\n"),
        "admin_reset": ("NeverRed: choose a new password",
                        "Hello,\n\nThe person who manages your NeverRed server has sent you this link so you can "
                        "choose a new password (it expires in {ttl}):\n{link}\n\nUntil you do, your current one "
                        "still works. If you didn't ask for this, check with them before opening it.\n"),
        "admin_on": ("NeverRed: your account is now an administrator",
                     "Hello,\n\nYour NeverRed account is now an administrator. Its menu has \"Manage user accounts\", "
                     "to help people who can't sign in to theirs:\n{link}\n\n"
                     "If you weren't expecting this, talk to the person who manages the server.\n"),
        "admin_off": ("NeverRed: your account is no longer an administrator",
                      "Hello,\n\nYour NeverRed account is no longer an administrator. Your bookkeeping doesn't change:\n{link}\n\n"
                      "If you weren't expecting this, talk to the person who manages the server.\n"),
        "second_factor_off": ("NeverRed: two-step verification turned off",
                              "Hello,\n\nThe person who manages your NeverRed server has turned off two-step "
                              "verification on your account. You can turn it on again when you sign in:\n{link}\n\n"
                              "If you didn't ask for this, change your password and talk to the person who manages the server.\n"),
    },
    "pt": {
        "reset": ("NeverRed: recupere a sua palavra-passe",
                  "Olá,\n\nPediu para alterar a sua palavra-passe no NeverRed (expira em {ttl}):\n{link}\n\n"
                  "Se não foi você, ignore este email.\n"),
        "verify": ("NeverRed: confirme o seu email",
                   "Olá,\n\nConfirme o seu email para começar a usar o NeverRed (expira em {ttl}):\n{link}\n\n"
                   "Se não se registou, ignore este email: a conta será apagada automaticamente.\n"),
        "existing": ("NeverRed: já tem uma conta",
                     "Olá,\n\nAlguém tentou criar uma conta do NeverRed com este email, "
                     "mas já tem uma. Entre em:\n{link}\n\nSe não se lembra da palavra-passe, "
                     "use «Esqueceu-se da palavra-passe?». Se não foi você, ignore este email.\n"),
        "inactive": ("NeverRed: a sua conta será apagada por inatividade",
                     "Olá,\n\nHá algum tempo que não entra no NeverRed. Se não entrar antes de {date}, "
                     "a sua conta e toda a sua contabilidade serão apagadas deste servidor.\n\n"
                     "Para a manter, basta entrar:\n{link}\n\n"
                     "Se preferir sair, pode exportar antes uma cópia dos seus dados.\n"),
        "admin_reset": ("NeverRed: escolha uma nova palavra-passe",
                        "Olá,\n\nQuem administra o seu servidor do NeverRed enviou-lhe esta ligação para escolher "
                        "uma nova palavra-passe (expira em {ttl}):\n{link}\n\nAté lá, continua a valer a "
                        "atual. Se não a pediu, pergunte-lhe antes de a abrir.\n"),
        "admin_on": ("NeverRed: a sua conta é administradora",
                     "Olá,\n\nA sua conta do NeverRed é agora administradora. No menu da conta tem «Gerir "
                     "contas de utilizador», para ajudar quem não consiga entrar na sua:\n{link}\n\n"
                     "Se não o esperava, fale com quem administra o servidor.\n"),
        "admin_off": ("NeverRed: a sua conta já não é administradora",
                      "Olá,\n\nA sua conta do NeverRed já não é administradora. A sua contabilidade não muda:\n{link}\n\n"
                      "Se não o esperava, fale com quem administra o servidor.\n"),
        "second_factor_off": ("NeverRed: verificação em dois passos desativada",
                              "Olá,\n\nQuem administra o seu servidor do NeverRed desativou a verificação em "
                              "dois passos da sua conta. Pode ativá-la outra vez quando entrar:\n{link}\n\n"
                              "Se não o pediu, altere a sua palavra-passe e fale com quem administra o servidor.\n"),
    },
    "de": {
        "reset": ("NeverRed: Passwort zurücksetzen",
                  "Hallo,\n\nDu hast angefordert, dein NeverRed-Passwort zu ändern (der Link läuft in {ttl} ab):\n{link}\n\n"
                  "Wenn du das nicht warst, ignoriere diese E-Mail.\n"),
        "verify": ("NeverRed: bestätige deine E-Mail-Adresse",
                   "Hallo,\n\nBestätige deine E-Mail-Adresse, um NeverRed zu nutzen (der Link läuft in {ttl} ab):\n{link}\n\n"
                   "Wenn du dich nicht registriert hast, ignoriere diese E-Mail: Das Konto wird von selbst gelöscht.\n"),
        "existing": ("NeverRed: Du hast bereits ein Konto",
                     "Hallo,\n\nJemand hat versucht, mit dieser E-Mail-Adresse ein NeverRed-Konto zu erstellen, "
                     "aber du hast bereits eines. Melde dich hier an:\n{link}\n\nWenn du dein Passwort vergessen hast, "
                     "nutze „Passwort vergessen?“. Wenn du das nicht warst, ignoriere diese E-Mail.\n"),
        "inactive": ("NeverRed: Dein Konto wird wegen Inaktivität gelöscht",
                     "Hallo,\n\nDu hast dich seit Längerem nicht bei NeverRed angemeldet. Wenn du dich nicht vor dem {date} anmeldest, "
                     "werden dein Konto und deine gesamte Buchhaltung von diesem Server gelöscht.\n\n"
                     "Um es zu behalten, melde dich einfach an:\n{link}\n\n"
                     "Wenn du lieber gehen möchtest, kannst du vorher eine Kopie deiner Daten exportieren.\n"),
        "admin_reset": ("NeverRed: Wähle ein neues Passwort",
                        "Hallo,\n\nDie Person, die deinen NeverRed-Server verwaltet, hat dir diesen Link geschickt, damit du ein neues "
                        "Passwort wählst (er läuft in {ttl} ab):\n{link}\n\nBis dahin gilt dein jetziges "
                        "weiter. Wenn du das nicht angefordert hast, frag dort nach, bevor du ihn öffnest.\n"),
        "admin_on": ("NeverRed: Dein Konto hat jetzt Administratorrechte",
                     "Hallo,\n\nDein NeverRed-Konto hat jetzt Administratorrechte. In seinem Menü findest du „Benutzerkonten "
                     "verwalten“, um allen zu helfen, die sich nicht anmelden können:\n{link}\n\n"
                     "Wenn du das nicht erwartet hast, sprich mit der Person, die den Server verwaltet.\n"),
        "admin_off": ("NeverRed: Dein Konto hat keine Administratorrechte mehr",
                      "Hallo,\n\nDein NeverRed-Konto hat keine Administratorrechte mehr. Deine Buchhaltung ändert sich nicht:\n{link}\n\n"
                      "Wenn du das nicht erwartet hast, sprich mit der Person, die den Server verwaltet.\n"),
        "second_factor_off": ("NeverRed: Bestätigung in zwei Schritten ausgeschaltet",
                              "Hallo,\n\nDie Person, die deinen NeverRed-Server verwaltet, hat die Bestätigung in "
                              "zwei Schritten für dein Konto ausgeschaltet. Du kannst sie beim Anmelden wieder aktivieren:\n{link}\n\n"
                              "Wenn du das nicht angefordert hast, ändere dein Passwort und sprich mit der Person, die den Server verwaltet.\n"),
    },
    "fr": {
        "reset": ("NeverRed : réinitialisez votre mot de passe",
                  "Bonjour,\n\nVous avez demandé à changer votre mot de passe NeverRed (le lien expire dans {ttl}) :\n{link}\n\n"
                  "Si ce n'était pas vous, ignorez cet e-mail.\n"),
        "verify": ("NeverRed : confirmez votre adresse e-mail",
                   "Bonjour,\n\nConfirmez votre adresse e-mail pour commencer à utiliser NeverRed (le lien expire dans {ttl}) :\n{link}\n\n"
                   "Si vous ne vous êtes pas inscrit, ignorez cet e-mail : le compte sera supprimé automatiquement.\n"),
        "existing": ("NeverRed : vous avez déjà un compte",
                     "Bonjour,\n\nQuelqu'un a essayé de créer un compte NeverRed avec cette adresse, "
                     "mais vous en avez déjà un. Connectez-vous ici :\n{link}\n\nSi vous avez oublié le mot de passe, "
                     "utilisez « Mot de passe oublié ? ». Si ce n'était pas vous, ignorez cet e-mail.\n"),
        "inactive": ("NeverRed : votre compte sera supprimé pour inactivité",
                     "Bonjour,\n\nVous ne vous êtes pas connecté à NeverRed depuis longtemps. Si vous ne vous connectez pas avant le {date}, "
                     "votre compte et toute votre comptabilité seront supprimés de ce serveur.\n\n"
                     "Pour le conserver, il suffit de vous connecter :\n{link}\n\n"
                     "Si vous préférez partir, vous pouvez d'abord exporter une copie de vos données.\n"),
        "admin_reset": ("NeverRed : choisissez un nouveau mot de passe",
                        "Bonjour,\n\nLa personne qui administre votre serveur NeverRed vous envoie ce lien pour choisir "
                        "un nouveau mot de passe (il expire dans {ttl}) :\n{link}\n\nD'ici là, l'actuel reste "
                        "valable. Si vous ne l'avez pas demandé, renseignez-vous auprès d'elle avant de l'ouvrir.\n"),
        "admin_on": ("NeverRed : votre compte est administrateur",
                     "Bonjour,\n\nVotre compte NeverRed est désormais administrateur. Son menu contient « Gérer les "
                     "comptes utilisateur », pour aider ceux qui n'arrivent pas à se connecter :\n{link}\n\n"
                     "Si vous ne vous y attendiez pas, parlez-en à la personne qui administre le serveur.\n"),
        "admin_off": ("NeverRed : votre compte n'est plus administrateur",
                      "Bonjour,\n\nVotre compte NeverRed n'est plus administrateur. Votre comptabilité ne change pas :\n{link}\n\n"
                      "Si vous ne vous y attendiez pas, parlez-en à la personne qui administre le serveur.\n"),
        "second_factor_off": ("NeverRed : vérification en deux étapes désactivée",
                              "Bonjour,\n\nLa personne qui administre votre serveur NeverRed a désactivé la vérification en "
                              "deux étapes de votre compte. Vous pourrez la réactiver en vous connectant :\n{link}\n\n"
                              "Si vous ne l'avez pas demandé, changez votre mot de passe et parlez-en à la personne qui administre le serveur.\n"),
    },
    "it": {
        "reset": ("NeverRed: reimposta la tua password",
                  "Ciao,\n\nHai chiesto di cambiare la tua password di NeverRed (il link scade tra {ttl}):\n{link}\n\n"
                  "Se non sei stato tu, ignora questa email.\n"),
        "verify": ("NeverRed: conferma la tua email",
                   "Ciao,\n\nConferma la tua email per iniziare a usare NeverRed (il link scade tra {ttl}):\n{link}\n\n"
                   "Se non ti sei registrato, ignora questa email: l'account verrà eliminato da solo.\n"),
        "existing": ("NeverRed: hai già un account",
                     "Ciao,\n\nQualcuno ha provato a creare un account NeverRed con questa email, "
                     "ma ne hai già uno. Accedi qui:\n{link}\n\nSe non ricordi la password, "
                     "usa «Password dimenticata?». Se non sei stato tu, ignora questa email.\n"),
        "inactive": ("NeverRed: il tuo account verrà eliminato per inattività",
                     "Ciao,\n\nÈ da tempo che non accedi a NeverRed. Se non accedi entro il {date}, "
                     "il tuo account e tutta la tua contabilità verranno eliminati da questo server.\n\n"
                     "Per conservarlo, basta accedere:\n{link}\n\n"
                     "Se preferisci andartene, puoi prima esportare una copia dei tuoi dati.\n"),
        "admin_reset": ("NeverRed: scegli una nuova password",
                        "Ciao,\n\nChi amministra il tuo server NeverRed ti ha inviato questo link per scegliere "
                        "una nuova password (scade tra {ttl}):\n{link}\n\nFino ad allora vale quella "
                        "attuale. Se non l'hai chiesto, verifica prima di aprirlo.\n"),
        "admin_on": ("NeverRed: il tuo account è amministratore",
                     "Ciao,\n\nIl tuo account NeverRed ora è amministratore. Nel suo menu trovi «Gestisci gli "
                     "account», per aiutare chi non riesce ad accedere al proprio:\n{link}\n\n"
                     "Se non te lo aspettavi, parla con chi amministra il server.\n"),
        "admin_off": ("NeverRed: il tuo account non è più amministratore",
                      "Ciao,\n\nIl tuo account NeverRed non è più amministratore. La tua contabilità non cambia:\n{link}\n\n"
                      "Se non te lo aspettavi, parla con chi amministra il server.\n"),
        "second_factor_off": ("NeverRed: verifica in due passaggi disattivata",
                              "Ciao,\n\nChi amministra il tuo server NeverRed ha disattivato la verifica in "
                              "due passaggi del tuo account. Puoi riattivarla quando accedi:\n{link}\n\n"
                              "Se non l'hai chiesto, cambia la password e parla con chi amministra il server.\n"),
    },
    "ja": {
        "reset": ("NeverRed：パスワードの再設定",
                  "こんにちは。\n\nNeverRed のパスワード変更がリクエストされました（リンクの有効期限：{ttl}）：\n{link}\n\n"
                  "心当たりがない場合は、このメールを無視してください。\n"),
        "verify": ("NeverRed：メールアドレスの確認",
                   "こんにちは。\n\nNeverRed を使い始めるには、メールアドレスを確認してください（リンクの有効期限：{ttl}）：\n{link}\n\n"
                   "登録した覚えがない場合は、このメールを無視してください。アカウントは自動的に削除されます。\n"),
        "existing": ("NeverRed：すでにアカウントがあります",
                     "こんにちは。\n\nこのメールアドレスで NeverRed のアカウントを作成しようとした人がいますが、"
                     "すでにアカウントをお持ちです。こちらからログインしてください：\n{link}\n\nパスワードを忘れた場合は、"
                     "「パスワードをお忘れですか？」を使ってください。心当たりがない場合は、このメールを無視してください。\n"),
        "inactive": ("NeverRed：非アクティブのためアカウントが削除されます",
                     "こんにちは。\n\nしばらく NeverRed にログインしていません。{date} までにログインしないと、"
                     "アカウントとすべての帳簿がこのサーバーから削除されます。\n\n"
                     "残すには、ログインするだけです：\n{link}\n\n"
                     "退会する場合は、その前にデータのコピーをエクスポートできます。\n"),
        "admin_reset": ("NeverRed：新しいパスワードを設定してください",
                        "こんにちは。\n\nお使いの NeverRed サーバーの管理者から、新しいパスワードを設定するためのリンクが"
                        "送られました（リンクの有効期限：{ttl}）：\n{link}\n\n設定するまでは、現在のパスワードを"
                        "そのまま使えます。心当たりがない場合は、開く前に管理者に確認してください。\n"),
        "admin_on": ("NeverRed：アカウントが管理者になりました",
                     "こんにちは。\n\nあなたの NeverRed アカウントは管理者になりました。アカウントメニューの「アカウントの管理」で、"
                     "ログインできない人を手助けできます：\n{link}\n\n"
                     "心当たりがない場合は、サーバーの管理者に連絡してください。\n"),
        "admin_off": ("NeverRed：アカウントは管理者ではなくなりました",
                      "こんにちは。\n\nあなたの NeverRed アカウントは管理者ではなくなりました。帳簿に変更はありません：\n{link}\n\n"
                      "心当たりがない場合は、サーバーの管理者に連絡してください。\n"),
        "second_factor_off": ("NeverRed：2段階認証が解除されました",
                              "こんにちは。\n\nお使いの NeverRed サーバーの管理者が、あなたのアカウントの2段階認証を解除しました。"
                              "ログインすると、もう一度有効にできます：\n{link}\n\n"
                              "依頼した覚えがない場合は、パスワードを変更し、サーバーの管理者に連絡してください。\n"),
    },
    "zh": {
        "reset": ("NeverRed：重置密码",
                  "你好，\n\n你申请修改 NeverRed 密码（链接 {ttl} 后失效）：\n{link}\n\n"
                  "如果不是你本人操作，请忽略此邮件。\n"),
        "verify": ("NeverRed：确认你的邮箱",
                   "你好，\n\n请确认你的邮箱以开始使用 NeverRed（链接 {ttl} 后失效）：\n{link}\n\n"
                   "如果你没有注册，请忽略此邮件：该账户会自动删除。\n"),
        "existing": ("NeverRed：你已经有账户了",
                     "你好，\n\n有人尝试用此邮箱创建 NeverRed 账户，但你已经有一个账户。请在此登录：\n{link}\n\n"
                     "如果忘记了密码，请使用“忘记密码？”。如果不是你本人操作，请忽略此邮件。\n"),
        "inactive": ("NeverRed：你的账户将因长期未使用而被删除",
                     "你好，\n\n你已经很久没有登录 NeverRed。如果在 {date} 之前不登录，"
                     "你的账户和全部账目将从此服务器删除。\n\n"
                     "如需保留，只需登录：\n{link}\n\n"
                     "如果你想离开，可以先导出一份数据副本。\n"),
        "admin_reset": ("NeverRed：请设置新密码",
                        "你好，\n\n你的 NeverRed 服务器管理员给你发送了这个链接，用于设置新密码（链接 {ttl} 后失效）：\n{link}\n\n"
                        "在此之前，当前密码仍然有效。如果你没有提出过请求，请先向管理员确认再打开。\n"),
        "admin_on": ("NeverRed：你的账户已成为管理员",
                     "你好，\n\n你的 NeverRed 账户现在是管理员。账户菜单中有“管理用户账户”，可以帮助无法登录的人：\n{link}\n\n"
                     "如果这出乎你的意料，请联系服务器管理员。\n"),
        "admin_off": ("NeverRed：你的账户不再是管理员",
                      "你好，\n\n你的 NeverRed 账户不再是管理员。你的账目没有变化：\n{link}\n\n"
                      "如果这出乎你的意料，请联系服务器管理员。\n"),
        "second_factor_off": ("NeverRed：两步验证已关闭",
                              "你好，\n\n你的 NeverRed 服务器管理员关闭了你账户的两步验证。登录后可以重新开启：\n{link}\n\n"
                              "如果你没有提出过请求，请修改密码并联系服务器管理员。\n"),
    },
    "ru": {
        "reset": ("NeverRed: восстановление пароля",
                  "Здравствуйте!\n\nВы запросили смену пароля NeverRed (ссылка действует {ttl}):\n{link}\n\n"
                  "Если это были не вы, просто проигнорируйте это письмо.\n"),
        "verify": ("NeverRed: подтвердите адрес почты",
                   "Здравствуйте!\n\nПодтвердите адрес почты, чтобы начать пользоваться NeverRed (ссылка действует {ttl}):\n{link}\n\n"
                   "Если вы не регистрировались, проигнорируйте это письмо: учётная запись удалится сама.\n"),
        "existing": ("NeverRed: у вас уже есть учётная запись",
                     "Здравствуйте!\n\nКто-то пытался создать учётную запись NeverRed с этим адресом, "
                     "но она у вас уже есть. Войдите здесь:\n{link}\n\nЕсли вы не помните пароль, "
                     "воспользуйтесь «Забыли пароль?». Если это были не вы, проигнорируйте это письмо.\n"),
        "inactive": ("NeverRed: ваша учётная запись будет удалена из-за неактивности",
                     "Здравствуйте!\n\nВы давно не входили в NeverRed. Если вы не войдёте до {date}, "
                     "ваша учётная запись и весь учёт будут удалены с этого сервера.\n\n"
                     "Чтобы сохранить её, просто войдите:\n{link}\n\n"
                     "Если хотите уйти, сначала можете экспортировать копию своих данных.\n"),
        "admin_reset": ("NeverRed: выберите новый пароль",
                        "Здравствуйте!\n\nАдминистратор вашего сервера NeverRed отправил вам эту ссылку, чтобы вы выбрали "
                        "новый пароль (ссылка действует {ttl}):\n{link}\n\nДо этого действует нынешний "
                        "пароль. Если вы об этом не просили, сначала уточните у администратора.\n"),
        "admin_on": ("NeverRed: ваша учётная запись стала администратором",
                     "Здравствуйте!\n\nВаша учётная запись NeverRed теперь администратор. В её меню есть «Управление "
                     "аккаунтами», чтобы помогать тем, кто не может войти:\n{link}\n\n"
                     "Если вы этого не ожидали, свяжитесь с администратором сервера.\n"),
        "admin_off": ("NeverRed: ваша учётная запись больше не администратор",
                      "Здравствуйте!\n\nВаша учётная запись NeverRed больше не администратор. Ваш учёт не меняется:\n{link}\n\n"
                      "Если вы этого не ожидали, свяжитесь с администратором сервера.\n"),
        "second_factor_off": ("NeverRed: двухэтапная проверка отключена",
                              "Здравствуйте!\n\nАдминистратор вашего сервера NeverRed отключил двухэтапную проверку "
                              "в вашей учётной записи. Её можно снова включить при входе:\n{link}\n\n"
                              "Если вы об этом не просили, смените пароль и свяжитесь с администратором сервера.\n"),
    },
}


def lang_of(code):
    return code if code in LANGS else DEFAULT


def _plural(lang, n, forms):
    if lang == "ru" and len(forms) == 3:
        if n % 10 == 1 and n % 100 != 11:
            return forms[0]
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return forms[1]
        return forms[2]
    return forms[0] if n == 1 else forms[-1]


def ttl_text(seconds, lang=DEFAULT):
    """Plazo legible del enlace (D-86), en el idioma del correo."""
    lang = lang_of(lang)
    units = UNITS[lang]
    joiner = "" if lang in ("ja", "zh") else " "
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size and seconds % size == 0:
            n = seconds // size
            return "%d%s%s" % (n, joiner, _plural(lang, n, units[unit]))
    minutes = max(1, round(seconds / 60))
    return "%d%s%s" % (minutes, joiner, _plural(lang, minutes, units["minute"]))


def date_text(ts, lang=DEFAULT):
    return time.strftime(DATE_FORMAT.get(lang_of(lang), "%d/%m/%Y"), time.gmtime(ts))


def message(kind, lang=DEFAULT, **values):
    """(asunto, cuerpo) del correo `kind` en `lang`."""
    subject, body = T[lang_of(lang)][kind]
    return subject, body.format(**values)
