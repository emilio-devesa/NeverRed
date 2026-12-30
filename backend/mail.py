"""Correos de la cuenta: recuperación, confirmación y avisos (smtplib, stdlib)."""
import datetime
import os
import ssl

import mail_i18n
from auth import email_ok

APP_URL = os.environ.get("NEVERRED_APP_URL", "http://127.0.0.1:8000").rstrip("/")
TLS_PORT = 465  # va cifrado desde el principio; por los demás puertos se pide con STARTTLS
RESET_TTL = int(os.environ.get("NEVERRED_RESET_TTL", "3600"))


def ttl_text(seconds, lang="es"):
    """Plazo legible del enlace de recuperación (D-86: decía siempre «1 hora»)."""
    return mail_i18n.ttl_text(seconds, lang)


def configured():
    """¿Hay un servidor SMTP? La app lo dice al pedir una contraseña nueva (U-38)."""
    return bool(os.environ.get("NEVERRED_SMTP_HOST"))


def _send(to, subject, text, what):
    """Envía un correo (stdlib). Sin SMTP no envía nada y no escribe el enlace:
    acabaría en el registro en claro. Solo NEVERRED_DEBUG=1 lo muestra."""
    if not email_ok(to):  # una cuenta anterior a S-56: no se sabe a quién llegaría
        raise ValueError("la dirección de la cuenta no es válida")
    host = os.environ.get("NEVERRED_SMTP_HOST")
    if not host:
        if os.environ.get("NEVERRED_DEBUG") == "1":
            print("[neverred] (debug) Correo de %s para %s:\n%s" % (what, to, text))
        else:
            # Sin la dirección: el registro no guarda datos personales (S-42).
            print("[neverred] SMTP sin configurar: no se pudo enviar un correo de "
                  "%s (define NEVERRED_SMTP_*; en desarrollo usa NEVERRED_DEBUG=1)." % what)
        return
    import smtplib
    from email.message import EmailMessage
    from email.utils import make_msgid, parseaddr
    sender = os.environ.get("NEVERRED_SMTP_FROM", "neverred@localhost")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    # Sin fecha ni identificador, algunos filtros lo toman por correo basura (D-147). El
    # dominio es el de quien envía: por defecto pondría el nombre de este equipo.
    msg["Date"] = datetime.datetime.now(datetime.timezone.utc)
    msg["Message-ID"] = make_msgid(domain=parseaddr(sender)[1].rpartition("@")[2] or "localhost")
    msg["Auto-Submitted"] = "auto-generated"  # RFC 3834: que nadie responda «estoy de vacaciones»
    msg.set_content(text)
    port = int(os.environ.get("NEVERRED_SMTP_PORT", "587"))
    # Sin contexto, smtplib acepta cualquier certificado y entregaría las credenciales y el
    # enlace a quien se interponga (S-25).
    tls = ssl.create_default_context(cafile=os.environ.get("NEVERRED_SMTP_CA") or None)
    with smtplib.SMTP_SSL(host, port, timeout=15, context=tls) if port == TLS_PORT \
            else smtplib.SMTP(host, port, timeout=15) as s:
        if port != TLS_PORT:
            s.starttls(context=tls)
        if os.environ.get("NEVERRED_SMTP_USER"):
            s.login(os.environ["NEVERRED_SMTP_USER"], os.environ.get("NEVERRED_SMTP_PASS", ""))
        s.send_message(msg, to_addrs=[to])


def _send_reset_email(to, link, lang="es"):
    """Envía el correo de recuperación de contraseña, en el idioma de la cuenta."""
    subject, text = mail_i18n.message("reset", lang, ttl=ttl_text(RESET_TTL, lang), link=link)
    _send(to, subject, text, "recuperación")


def _send_admin_reset_email(to, link, lang="es"):
    """El mismo enlace, cuando lo ha pedido quien administra (N-21)."""
    subject, text = mail_i18n.message("admin_reset", lang, ttl=ttl_text(RESET_TTL, lang), link=link)
    _send(to, subject, text, "recuperación")


def _send_notice(to, kind, link, lang="es", **values):
    """Un cambio en la seguridad de la cuenta, hecho por su titular (N-11) o por quien
    administra (N-21). `kind` es su texto en mail_i18n."""
    subject, text = mail_i18n.message(kind, lang, link=link, **values)
    _send(to, subject, text, "aviso de la cuenta")


def _send_email_code(to, code, lang="es"):
    """El código para usar esta dirección en una cuenta que ya existe (N-12)."""
    subject, text = mail_i18n.message("email_code", lang, ttl=ttl_text(RESET_TTL, lang), code=code)
    _send(to, subject, text, "confirmación")


def _send_verify_email(to, link, ttl, lang="es"):
    """Enlace para confirmar el correo de una cuenta nueva (S-44)."""
    subject, text = mail_i18n.message("verify", lang, ttl=ttl_text(ttl, lang), link=link)
    _send(to, subject, text, "confirmación")


def _send_existing_email(to, link, lang="es"):
    """Alguien intentó registrarse con un correo que ya tiene cuenta. La web
    responde lo mismo que a una cuenta nueva (S-45); el aviso va por correo."""
    subject, text = mail_i18n.message("existing", lang, link=link)
    _send(to, subject, text, "aviso de cuenta existente")


def _send_inactive_email(to, link, delete_at, lang="es"):
    """Aviso previo al borrado de una cuenta inactiva (D-94). Si falla, la
    cuenta no se marca como avisada y no se borra."""
    subject, text = mail_i18n.message("inactive", lang, link=link,
                                      date=mail_i18n.date_text(delete_at, lang))
    _send(to, subject, text, "aviso de inactividad")


def lang_args(lang):
    """Argumento de idioma para los envíos: ninguno en español, para que la
    llamada en español sea exactamente la de antes de 2.15.0."""
    lang = mail_i18n.lang_of(lang)
    return () if lang == mail_i18n.DEFAULT else (lang,)


def deliver(send, *args, **values):
    """Envía en segundo plano sin propagar errores: esperar el envío delataría
    si la cuenta existe (S-32), y un fallo de SMTP no debe romper la petición."""
    try:
        send(*args, **values)
    except Exception as e:
        print("[neverred] No se pudo enviar el correo: %s" % e)


def _deliver_reset_email(to, link, lang="es"):
    try:
        _send_reset_email(to, link, *lang_args(lang))
    except Exception as e:
        print("[neverred] No se pudo enviar el correo: %s" % e)
