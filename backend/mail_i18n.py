"""Textos de los correos de la cuenta en cada idioma de la interfaz (2.15.0).

El idioma es el de la cuenta (`users.lang`); sin él, o con uno desconocido, el
correo sale en español como hasta ahora. Los marcadores son los de
`str.format`: {ttl} (plazo del enlace o del código), {link}, {date}, {code} y {access}.
Los botones que citan se llaman como en js/i18n/ (lo comprueba test_accounts).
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
        "password": ("NeverRed: contraseña cambiada",
                     "Se ha cambiado la contraseña de tu cuenta de NeverRed y se han cerrado sus demás sesiones."),
        "device": ("NeverRed: acceso desde un navegador nuevo",
                   "Se ha entrado en tu cuenta de NeverRed desde un navegador que no se había usado antes con "
                   "ella:\n{access}\n\nPuede ser el tuyo, si has borrado sus datos o usas una ventana privada."),
        "second_factor_on": ("NeverRed: verificación en dos pasos activada",
                             "Se ha activado la verificación en dos pasos de tu cuenta de NeverRed con una "
                             "aplicación de códigos nueva."),
        "second_factor_removed": ("NeverRed: verificación en dos pasos desactivada",
                                  "Se ha desactivado la verificación en dos pasos de tu cuenta de NeverRed: "
                                  "ahora basta con la contraseña para entrar."),
        "recovery_codes": ("NeverRed: códigos de recuperación nuevos",
                           "Se han creado códigos de recuperación nuevos para tu cuenta de NeverRed. Los "
                           "anteriores ya no valen."),
        "email_code": ("NeverRed: confirma tu correo nuevo",
                       "Hola,\n\nPara usar esta dirección en tu cuenta de NeverRed, escribe este código en la "
                       "aplicación (caduca en {ttl}):\n\n{code}\n\nSi no lo has pedido, ignora este correo.\n"),
        "email_changed": ("NeverRed: tu cuenta usa otro correo",
                          "Hola,\n\nSe ha cambiado el correo de tu cuenta de NeverRed: ahora se entra con otra "
                          "dirección y los avisos llegarán a ella.\n\nSi no lo has pedido, habla cuanto antes con "
                          "quien administra el servidor:\n{link}\n"),
        "suspended": ("NeverRed: tu cuenta está suspendida",
                      "Hola,\n\nQuien administra tu servidor de NeverRed ha suspendido tu cuenta: no se puede "
                      "entrar en ella y se han cerrado sus sesiones. Tu contabilidad sigue guardada.\n\nSi no "
                      "sabes por qué, o quieres una copia de tus datos, habla con quien administra el servidor.\n"),
        "resumed": ("NeverRed: ya puedes entrar en tu cuenta",
                    "Hola,\n\nTu cuenta de NeverRed ya no está suspendida y tu contabilidad está como la dejaste:\n"
                    "{link}\n"),
        "deleted": ("NeverRed: tu cuenta se ha eliminado",
                    "Hola,\n\nTu cuenta de NeverRed se ha eliminado con toda su contabilidad.\n\nSi no lo has "
                    "pedido, habla con quien administra el servidor.\n"),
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
        "password": ("NeverRed: contrasinal cambiado",
                     "Cambiouse o contrasinal da túa conta de NeverRed e pecháronse as súas demais sesións."),
        "device": ("NeverRed: acceso desde un navegador novo",
                   "Entrouse na túa conta de NeverRed desde un navegador que non se usara antes con ela:\n"
                   "{access}\n\nPode ser o teu, se borraches os seus datos ou usas unha xanela privada."),
        "second_factor_on": ("NeverRed: verificación en dous pasos activada",
                             "Activouse a verificación en dous pasos da túa conta de NeverRed cunha aplicación "
                             "de códigos nova."),
        "second_factor_removed": ("NeverRed: verificación en dous pasos desactivada",
                                  "Desactivouse a verificación en dous pasos da túa conta de NeverRed: agora "
                                  "abonda co contrasinal para entrar."),
        "recovery_codes": ("NeverRed: códigos de recuperación novos",
                           "Creáronse códigos de recuperación novos para a túa conta de NeverRed. Os anteriores "
                           "xa non valen."),
        "email_code": ("NeverRed: confirma o teu correo novo",
                       "Ola,\n\nPara usar este enderezo na túa conta de NeverRed, escribe este código na "
                       "aplicación (caduca en {ttl}):\n\n{code}\n\nSe non o pediches, ignora este correo.\n"),
        "email_changed": ("NeverRed: a túa conta usa outro correo",
                          "Ola,\n\nCambiouse o correo da túa conta de NeverRed: agora éntrase con outro enderezo e "
                          "os avisos chegarán a el.\n\nSe non o pediches, fala canto antes con quen administra o "
                          "servidor:\n{link}\n"),
        "suspended": ("NeverRed: a túa conta está suspendida",
                      "Ola,\n\nQuen administra o teu servidor de NeverRed suspendeu a túa conta: non se pode "
                      "entrar nela e pecháronse as súas sesións. A túa contabilidade segue gardada.\n\nSe non "
                      "sabes por que, ou queres unha copia dos teus datos, fala con quen administra o servidor.\n"),
        "resumed": ("NeverRed: xa podes entrar na túa conta",
                    "Ola,\n\nA túa conta de NeverRed xa non está suspendida e a túa contabilidade está como a "
                    "deixaches:\n{link}\n"),
        "deleted": ("NeverRed: a túa conta eliminouse",
                    "Ola,\n\nA túa conta de NeverRed eliminouse con toda a súa contabilidade.\n\nSe non o pediches, "
                    "fala con quen administra o servidor.\n"),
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
        "password": ("NeverRed: password changed",
                     "The password of your NeverRed account has been changed and its other sessions have been "
                     "closed."),
        "device": ("NeverRed: sign-in from a new browser",
                   "Your NeverRed account was signed in to from a browser that hadn't been used with it before:\n"
                   "{access}\n\nIt may be yours, if you cleared its data or use a private window."),
        "second_factor_on": ("NeverRed: two-step verification turned on",
                             "Two-step verification has been turned on for your NeverRed account with a new "
                             "authenticator app."),
        "second_factor_removed": ("NeverRed: two-step verification turned off",
                                  "Two-step verification has been turned off for your NeverRed account: the "
                                  "password is now enough to sign in."),
        "recovery_codes": ("NeverRed: new recovery codes",
                           "New recovery codes have been created for your NeverRed account. The previous ones no "
                           "longer work."),
        "email_code": ("NeverRed: confirm your new email",
                       "Hello,\n\nTo use this address for your NeverRed account, enter this code in the app (it "
                       "expires in {ttl}):\n\n{code}\n\nIf you didn't ask for this, ignore this email.\n"),
        "email_changed": ("NeverRed: your account uses another email",
                          "Hello,\n\nThe email of your NeverRed account has been changed: you now sign in with "
                          "another address, and notices will go there.\n\nIf you didn't ask for this, talk to the "
                          "person who manages the server as soon as possible:\n{link}\n"),
        "suspended": ("NeverRed: your account is suspended",
                      "Hello,\n\nThe person who manages your NeverRed server has suspended your account: it can't "
                      "be signed in to, and its sessions have been closed. Your bookkeeping is still stored.\n\nIf "
                      "you don't know why, or you want a copy of your data, talk to the person who manages the "
                      "server.\n"),
        "resumed": ("NeverRed: you can sign in to your account again",
                    "Hello,\n\nYour NeverRed account is no longer suspended, and your bookkeeping is as you left "
                    "it:\n{link}\n"),
        "deleted": ("NeverRed: your account has been deleted",
                    "Hello,\n\nYour NeverRed account has been deleted with all its bookkeeping.\n\nIf you didn't ask "
                    "for this, talk to the person who manages the server.\n"),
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
                     "use «Esqueceste-te da palavra-passe?». Se não foi você, ignore este email.\n"),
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
        "password": ("NeverRed: palavra-passe alterada",
                     "A palavra-passe da sua conta do NeverRed foi alterada e as outras sessões foram terminadas."),
        "device": ("NeverRed: acesso a partir de um navegador novo",
                   "Alguém entrou na sua conta do NeverRed a partir de um navegador que ainda não tinha sido "
                   "usado com ela:\n{access}\n\nPode ser o seu, se apagou os dados dele ou usa uma janela privada."),
        "second_factor_on": ("NeverRed: verificação em dois passos ativada",
                             "A verificação em dois passos da sua conta do NeverRed foi ativada com uma nova "
                             "aplicação de autenticação."),
        "second_factor_removed": ("NeverRed: verificação em dois passos desativada",
                                  "A verificação em dois passos da sua conta do NeverRed foi desativada: agora "
                                  "basta a palavra-passe para entrar."),
        "recovery_codes": ("NeverRed: novos códigos de recuperação",
                           "Foram criados novos códigos de recuperação para a sua conta do NeverRed. Os "
                           "anteriores já não valem."),
        "email_code": ("NeverRed: confirme o seu novo email",
                       "Olá,\n\nPara usar este endereço na sua conta do NeverRed, escreva este código na aplicação "
                       "(expira em {ttl}):\n\n{code}\n\nSe não o pediu, ignore este email.\n"),
        "email_changed": ("NeverRed: a sua conta usa outro email",
                          "Olá,\n\nO email da sua conta do NeverRed foi alterado: agora entra-se com outro "
                          "endereço e os avisos chegarão a ele.\n\nSe não o pediu, fale quanto antes com quem "
                          "administra o servidor:\n{link}\n"),
        "suspended": ("NeverRed: a sua conta está suspensa",
                      "Olá,\n\nQuem administra o seu servidor do NeverRed suspendeu a sua conta: não é possível "
                      "entrar nela e as suas sessões foram terminadas. A sua contabilidade continua guardada.\n\n"
                      "Se não sabe porquê, ou quer uma cópia dos seus dados, fale com quem administra o "
                      "servidor.\n"),
        "resumed": ("NeverRed: já pode entrar na sua conta",
                    "Olá,\n\nA sua conta do NeverRed já não está suspensa e a sua contabilidade está como a "
                    "deixou:\n{link}\n"),
        "deleted": ("NeverRed: a sua conta foi apagada",
                    "Olá,\n\nA sua conta do NeverRed foi apagada com toda a sua contabilidade.\n\nSe não o pediu, "
                    "fale com quem administra o servidor.\n"),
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
        "password": ("NeverRed: Passwort geändert",
                     "Das Passwort deines NeverRed-Kontos wurde geändert, und seine anderen Sitzungen wurden "
                     "beendet."),
        "device": ("NeverRed: Anmeldung in einem neuen Browser",
                   "Bei deinem NeverRed-Konto hat sich jemand in einem Browser angemeldet, der damit noch nicht "
                   "verwendet wurde:\n{access}\n\nEs kann deiner sein, wenn du seine Daten gelöscht hast oder ein "
                   "privates Fenster nutzt."),
        "second_factor_on": ("NeverRed: Bestätigung in zwei Schritten eingeschaltet",
                             "Die Bestätigung in zwei Schritten wurde für dein NeverRed-Konto mit einer neuen "
                             "Authenticator-App eingeschaltet."),
        "second_factor_removed": ("NeverRed: Bestätigung in zwei Schritten ausgeschaltet",
                                  "Die Bestätigung in zwei Schritten wurde für dein NeverRed-Konto "
                                  "ausgeschaltet: Zum Anmelden genügt jetzt das Passwort."),
        "recovery_codes": ("NeverRed: neue Wiederherstellungscodes",
                           "Für dein NeverRed-Konto wurden neue Wiederherstellungscodes erstellt. Die bisherigen "
                           "gelten nicht mehr."),
        "email_code": ("NeverRed: bestätige deine neue E-Mail-Adresse",
                       "Hallo,\n\nUm diese Adresse für dein NeverRed-Konto zu verwenden, gib diesen Code in der "
                       "App ein (er läuft in {ttl} ab):\n\n{code}\n\nWenn du das nicht angefordert hast, ignoriere "
                       "diese E-Mail.\n"),
        "email_changed": ("NeverRed: Dein Konto verwendet eine andere E-Mail-Adresse",
                          "Hallo,\n\nDie E-Mail-Adresse deines NeverRed-Kontos wurde geändert: Du meldest dich "
                          "jetzt mit einer anderen Adresse an, und die Hinweise gehen dorthin.\n\nWenn du das "
                          "nicht angefordert hast, sprich so bald wie möglich mit der Person, die den Server "
                          "verwaltet:\n{link}\n"),
        "suspended": ("NeverRed: Dein Konto ist gesperrt",
                      "Hallo,\n\nDie Person, die deinen NeverRed-Server verwaltet, hat dein Konto gesperrt: Du "
                      "kannst dich nicht anmelden, und seine Sitzungen wurden beendet. Deine Buchhaltung bleibt "
                      "gespeichert.\n\nWenn du nicht weißt, warum, oder eine Kopie deiner Daten möchtest, sprich "
                      "mit der Person, die den Server verwaltet.\n"),
        "resumed": ("NeverRed: Du kannst dich wieder anmelden",
                    "Hallo,\n\nDein NeverRed-Konto ist nicht mehr gesperrt, und deine Buchhaltung ist so, wie du "
                    "sie verlassen hast:\n{link}\n"),
        "deleted": ("NeverRed: Dein Konto wurde gelöscht",
                    "Hallo,\n\nDein NeverRed-Konto wurde mit seiner gesamten Buchhaltung gelöscht.\n\nWenn du das "
                    "nicht angefordert hast, sprich mit der Person, die den Server verwaltet.\n"),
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
        "password": ("NeverRed : mot de passe changé",
                     "Le mot de passe de votre compte NeverRed a été changé et ses autres sessions ont été "
                     "fermées."),
        "device": ("NeverRed : connexion depuis un nouveau navigateur",
                   "Une connexion à votre compte NeverRed a eu lieu depuis un navigateur qui n'avait pas encore "
                   "été utilisé avec lui :\n{access}\n\nC'est peut-être le vôtre, si vous avez effacé ses données "
                   "ou utilisez une fenêtre privée."),
        "second_factor_on": ("NeverRed : vérification en deux étapes activée",
                             "La vérification en deux étapes de votre compte NeverRed a été activée avec une "
                             "nouvelle application d'authentification."),
        "second_factor_removed": ("NeverRed : vérification en deux étapes désactivée",
                                  "La vérification en deux étapes de votre compte NeverRed a été désactivée : le "
                                  "mot de passe suffit désormais pour se connecter."),
        "recovery_codes": ("NeverRed : nouveaux codes de récupération",
                           "De nouveaux codes de récupération ont été créés pour votre compte NeverRed. Les "
                           "précédents ne sont plus valables."),
        "email_code": ("NeverRed : confirmez votre nouvelle adresse e-mail",
                       "Bonjour,\n\nPour utiliser cette adresse avec votre compte NeverRed, saisissez ce code dans "
                       "l'application (il expire dans {ttl}) :\n\n{code}\n\nSi vous ne l'avez pas demandé, ignorez "
                       "cet e-mail.\n"),
        "email_changed": ("NeverRed : votre compte utilise une autre adresse e-mail",
                          "Bonjour,\n\nL'adresse e-mail de votre compte NeverRed a été changée : on s'y connecte "
                          "désormais avec une autre adresse, et les avis y seront envoyés.\n\nSi vous ne l'avez "
                          "pas demandé, parlez-en au plus vite à la personne qui administre le serveur :\n{link}\n"),
        "suspended": ("NeverRed : votre compte est suspendu",
                      "Bonjour,\n\nLa personne qui administre votre serveur NeverRed a suspendu votre compte : on "
                      "ne peut plus s'y connecter et ses sessions ont été fermées. Votre comptabilité reste "
                      "enregistrée.\n\nSi vous ne savez pas pourquoi, ou si vous voulez une copie de vos données, "
                      "parlez-en à la personne qui administre le serveur.\n"),
        "resumed": ("NeverRed : vous pouvez de nouveau vous connecter",
                    "Bonjour,\n\nVotre compte NeverRed n'est plus suspendu et votre comptabilité est telle que "
                    "vous l'avez laissée :\n{link}\n"),
        "deleted": ("NeverRed : votre compte a été supprimé",
                    "Bonjour,\n\nVotre compte NeverRed a été supprimé avec toute sa comptabilité.\n\nSi vous ne "
                    "l'avez pas demandé, parlez-en à la personne qui administre le serveur.\n"),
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
                     "usa «Hai dimenticato la password?». Se non sei stato tu, ignora questa email.\n"),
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
        "password": ("NeverRed: password cambiata",
                     "La password del tuo account NeverRed è stata cambiata e le sue altre sessioni sono state "
                     "chiuse."),
        "device": ("NeverRed: accesso da un nuovo browser",
                   "C'è stato un accesso al tuo account NeverRed da un browser che non era ancora stato usato "
                   "con esso:\n{access}\n\nPuò essere il tuo, se ne hai cancellato i dati o usi una finestra "
                   "privata."),
        "second_factor_on": ("NeverRed: verifica in due passaggi attivata",
                             "La verifica in due passaggi del tuo account NeverRed è stata attivata con una "
                             "nuova app di autenticazione."),
        "second_factor_removed": ("NeverRed: verifica in due passaggi disattivata",
                                  "La verifica in due passaggi del tuo account NeverRed è stata disattivata: ora "
                                  "per accedere basta la password."),
        "recovery_codes": ("NeverRed: nuovi codici di recupero",
                           "Sono stati creati nuovi codici di recupero per il tuo account NeverRed. I precedenti "
                           "non valgono più."),
        "email_code": ("NeverRed: conferma la tua nuova email",
                       "Ciao,\n\nPer usare questo indirizzo con il tuo account NeverRed, scrivi questo codice "
                       "nell'app (scade tra {ttl}):\n\n{code}\n\nSe non l'hai chiesto, ignora questa email.\n"),
        "email_changed": ("NeverRed: il tuo account usa un'altra email",
                          "Ciao,\n\nL'email del tuo account NeverRed è stata cambiata: ora si accede con un altro "
                          "indirizzo e gli avvisi arriveranno lì.\n\nSe non l'hai chiesto, parla al più presto con "
                          "chi amministra il server:\n{link}\n"),
        "suspended": ("NeverRed: il tuo account è sospeso",
                      "Ciao,\n\nChi amministra il tuo server NeverRed ha sospeso il tuo account: non è possibile "
                      "accedere e le sue sessioni sono state chiuse. La tua contabilità resta salvata.\n\nSe non "
                      "sai perché, o vuoi una copia dei tuoi dati, parla con chi amministra il server.\n"),
        "resumed": ("NeverRed: puoi di nuovo accedere al tuo account",
                    "Ciao,\n\nIl tuo account NeverRed non è più sospeso e la tua contabilità è come l'hai "
                    "lasciata:\n{link}\n"),
        "deleted": ("NeverRed: il tuo account è stato eliminato",
                    "Ciao,\n\nIl tuo account NeverRed è stato eliminato con tutta la sua contabilità.\n\nSe non "
                    "l'hai chiesto, parla con chi amministra il server.\n"),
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
        "password": ("NeverRed：パスワードが変更されました",
                     "NeverRed アカウントのパスワードが変更され、ほかのセッションは終了しました。"),
        "device": ("NeverRed：新しいブラウザーからのログイン",
                   "これまで使われていなかったブラウザーから、NeverRed アカウントへのログインがありました：\n{access}\n\nブラウザーのデータを削除した場合や、"
                   "プライベートウィンドウを使った場合は、ご自身のログインかもしれません。"),
        "second_factor_on": ("NeverRed：2段階認証が有効になりました",
                             "NeverRed アカウントの2段階認証が、新しい認証アプリで有効になりました。"),
        "second_factor_removed": ("NeverRed：2段階認証が無効になりました",
                                  "NeverRed アカウントの2段階認証が無効になりました。今後はパスワードだけでログインできます。"),
        "recovery_codes": ("NeverRed：新しいリカバリーコード",
                           "NeverRed アカウントの新しいリカバリーコードが作成されました。以前のコードは使えません。"),
        "email_code": ("NeverRed：新しいメールアドレスの確認",
                       "こんにちは。\n\nこのアドレスを NeverRed アカウントで使うには、アプリに次のコードを入力してください（有効期限：{ttl}）：\n\n{code}\n\n心当たりがない場合は、"
                       "このメールを無視してください。\n"),
        "email_changed": ("NeverRed：アカウントのメールアドレスが変わりました",
                          "こんにちは。\n\nNeverRed アカウントのメールアドレスが変更されました。今後は別のアドレスでログインし、お知らせもそちらに届きます。\n\n心当たりがない場合は、"
                          "できるだけ早くサーバーの管理者に連絡してください：\n{link}\n"),
        "suspended": ("NeverRed：アカウントが停止されました",
                      "こんにちは。\n\nお使いの NeverRed サーバーの管理者が、あなたのアカウントを停止しました。ログインはできず、セッションは終了しています。帳簿は保存されたままです。\n\n"
                      "理由がわからない場合や、データのコピーが必要な場合は、サーバーの管理者に連絡してください。\n"),
        "resumed": ("NeverRed：アカウントに再びログインできます",
                    "こんにちは。\n\nNeverRed アカウントの停止が解除されました。帳簿は以前のままです：\n{link}\n"),
        "deleted": ("NeverRed：アカウントが削除されました",
                    "こんにちは。\n\nNeverRed アカウントとそのすべての帳簿が削除されました。\n\n心当たりがない場合は、サーバーの管理者に連絡してください。\n"),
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
        "password": ("NeverRed：密码已修改",
                     "你的 NeverRed 账户密码已修改，其他会话已关闭。"),
        "device": ("NeverRed：来自新浏览器的登录",
                   "有人从一个此前未用过的浏览器登录了你的 NeverRed 账户：\n{access}\n\n如果你清除过浏览器数据或使用了隐私窗口，这可能就是你本人。"),
        "second_factor_on": ("NeverRed：两步验证已开启",
                             "你的 NeverRed 账户已用新的身份验证器应用开启两步验证。"),
        "second_factor_removed": ("NeverRed：两步验证已关闭",
                                  "你的 NeverRed 账户已关闭两步验证：现在只需密码即可登录。"),
        "recovery_codes": ("NeverRed：新的恢复码",
                           "已为你的 NeverRed 账户生成新的恢复码，之前的恢复码不再有效。"),
        "email_code": ("NeverRed：确认你的新邮箱",
                       "你好，\n\n要在你的 NeverRed 账户中使用此邮箱，请在应用中输入以下验证码（{ttl} 后失效）：\n\n{code}\n\n如果你没有提出过请求，请忽略此邮件。\n"),
        "email_changed": ("NeverRed：你的账户已改用其他邮箱",
                          "你好，\n\n你的 NeverRed 账户邮箱已更改：现在使用另一个邮箱登录，通知也会发送到那里。\n\n如果你没有提出过请求，请尽快联系服务器管理员：\n{link}\n"),
        "suspended": ("NeverRed：你的账户已被停用",
                      "你好，\n\n你的 NeverRed 服务器管理员停用了你的账户：目前无法登录，其会话已关闭。你的账目仍然保留。\n\n如果你不清楚原因，或需要一份数据副本，请联系服务器管理员。\n"),
        "resumed": ("NeverRed：你可以重新登录账户了",
                    "你好，\n\n你的 NeverRed 账户已恢复使用，账目与之前一样：\n{link}\n"),
        "deleted": ("NeverRed：你的账户已删除",
                    "你好，\n\n你的 NeverRed 账户及其全部账目已删除。\n\n如果你没有提出过请求，请联系服务器管理员。\n"),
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
        "password": ("NeverRed: пароль изменён",
                     "Пароль вашей учётной записи NeverRed изменён, а остальные её сеансы завершены."),
        "device": ("NeverRed: вход из нового браузера",
                   "В вашу учётную запись NeverRed вошли из браузера, который раньше с ней не использовался:\n"
                   "{access}\n\nЭто может быть ваш браузер, если вы удалили его данные или используете приватное "
                   "окно."),
        "second_factor_on": ("NeverRed: двухэтапная проверка включена",
                             "Для вашей учётной записи NeverRed включена двухэтапная проверка с новым "
                             "приложением-аутентификатором."),
        "second_factor_removed": ("NeverRed: двухэтапная проверка отключена",
                                  "Двухэтапная проверка вашей учётной записи NeverRed отключена: теперь для "
                                  "входа достаточно пароля."),
        "recovery_codes": ("NeverRed: новые коды восстановления",
                           "Для вашей учётной записи NeverRed созданы новые коды восстановления. Прежние больше "
                           "не действуют."),
        "email_code": ("NeverRed: подтвердите новый адрес почты",
                       "Здравствуйте!\n\nЧтобы использовать этот адрес в вашей учётной записи NeverRed, введите "
                       "этот код в приложении (действует {ttl}):\n\n{code}\n\nЕсли вы об этом не просили, "
                       "проигнорируйте это письмо.\n"),
        "email_changed": ("NeverRed: у вашей учётной записи другой адрес почты",
                          "Здравствуйте!\n\nАдрес почты вашей учётной записи NeverRed изменён: теперь для входа "
                          "используется другой адрес, и уведомления будут приходить туда.\n\nЕсли вы об этом не "
                          "просили, как можно скорее свяжитесь с администратором сервера:\n{link}\n"),
        "suspended": ("NeverRed: ваша учётная запись заблокирована",
                      "Здравствуйте!\n\nАдминистратор вашего сервера NeverRed заблокировал вашу учётную запись: "
                      "войти в неё нельзя, а её сеансы завершены. Ваш учёт сохранён.\n\nЕсли вы не знаете причины "
                      "или хотите получить копию своих данных, свяжитесь с администратором сервера.\n"),
        "resumed": ("NeverRed: вы снова можете войти в учётную запись",
                    "Здравствуйте!\n\nВаша учётная запись NeverRed больше не заблокирована, а ваш учёт остался "
                    "таким, каким вы его оставили:\n{link}\n"),
        "deleted": ("NeverRed: ваша учётная запись удалена",
                    "Здравствуйте!\n\nВаша учётная запись NeverRed удалена вместе со всем учётом.\n\nЕсли вы об этом "
                    "не просили, свяжитесь с администратором сервера.\n"),
    },
}

# Lo que hace el propio titular (N-11): el cuerpo de estos avisos es solo qué ha pasado, y va
# dentro de un texto común.
OWN_KINDS = ("password", "device", "second_factor_on", "second_factor_removed", "recovery_codes")
OWN = {
    "es": "Hola,\n\n{what}\n\nSi has sido tú, no tienes que hacer nada. Si no, cambia tu contraseña cuanto antes, "
          "que también cierra las demás sesiones:\n{link}\n\nSi ya no puedes entrar, usa «¿Olvidaste tu "
          "contraseña?» o habla con quien administra el servidor.\n",
    "gl": "Ola,\n\n{what}\n\nSe fuches ti, non tes que facer nada. Se non, cambia o teu contrasinal canto antes, que "
          "tamén pecha as demais sesións:\n{link}\n\nSe xa non podes entrar, usa «Esqueciches o contrasinal?» ou "
          "fala con quen administra o servidor.\n",
    "en": "Hello,\n\n{what}\n\nIf it was you, there's nothing to do. If it wasn't, change your password as soon as "
          "possible, which also closes your other sessions:\n{link}\n\nIf you can no longer sign in, use \"Forgot "
          "your password?\" or talk to the person who manages the server.\n",
    "pt": "Olá,\n\n{what}\n\nSe foi você, não precisa de fazer nada. Se não foi, altere a sua palavra-passe quanto "
          "antes, o que também termina as outras sessões:\n{link}\n\nSe já não consegue entrar, use «Esqueceste-te "
          "da palavra-passe?» ou fale com quem administra o servidor.\n",
    "de": "Hallo,\n\n{what}\n\nWenn du das warst, musst du nichts tun. Wenn nicht, ändere so bald wie möglich dein "
          "Passwort; das beendet auch die anderen Sitzungen:\n{link}\n\nWenn du dich nicht mehr anmelden kannst, "
          "nutze „Passwort vergessen?“ oder sprich mit der Person, die den Server verwaltet.\n",
    "fr": "Bonjour,\n\n{what}\n\nSi c'était vous, vous n'avez rien à faire. Sinon, changez votre mot de passe au "
          "plus vite, ce qui ferme aussi les autres sessions :\n{link}\n\nSi vous ne pouvez plus vous connecter, "
          "utilisez « Mot de passe oublié ? » ou parlez-en à la personne qui administre le serveur.\n",
    "it": "Ciao,\n\n{what}\n\nSe sei stato tu, non devi fare nulla. Altrimenti, cambia la password al più presto, il "
          "che chiude anche le altre sessioni:\n{link}\n\nSe non riesci più ad accedere, usa «Hai dimenticato la "
          "password?» o parla con chi amministra il server.\n",
    "ja": "こんにちは。\n\n{what}\n\nご自身の操作であれば、何もする必要はありません。心当たりがない場合は、できるだけ早くパスワードを変更してください。ほかのセッションも終了します：\n{link}\n\n"
          "ログインできなくなった場合は、「パスワードをお忘れですか？」を使うか、サーバーの管理者に連絡してください。\n",
    "zh": "你好，\n\n{what}\n\n如果是你本人操作，无需任何处理。如果不是，请尽快修改密码，这也会关闭其他会话：\n{link}\n\n如果你已无法登录，请使用“忘记密码？”，或联系服务器管理员。\n",
    "ru": "Здравствуйте!\n\n{what}\n\nЕсли это были вы, ничего делать не нужно. Если нет, как можно скорее смените "
          "пароль — остальные сеансы при этом тоже завершатся:\n{link}\n\nЕсли войти уже не удаётся, воспользуйтесь "
          "«Забыли пароль?» или свяжитесь с администратором сервера.\n",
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


def date_text(ts, lang=DEFAULT, time_format=""):
    return time.strftime(DATE_FORMAT.get(lang_of(lang), "%d/%m/%Y") + time_format, time.gmtime(ts))


def access_text(device, ts, lang=DEFAULT):
    """«Firefox · Windows, 30/12/2026 10:32 UTC»; si no se reconoce el navegador, solo cuándo."""
    return ", ".join(filter(None, (device, date_text(ts, lang, " %H:%M UTC"))))


def message(kind, lang=DEFAULT, **values):
    """(asunto, cuerpo) del correo `kind` en `lang`."""
    lang = lang_of(lang)
    subject, body = T[lang][kind]
    if kind in OWN_KINDS:
        body = OWN[lang].replace("{what}", body)
    return subject, body.format(**values)
