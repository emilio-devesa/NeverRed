"""Correos de la cuenta: recuperación, confirmación y avisos (smtplib, stdlib)."""
import os
import ssl
import time

APP_URL = os.environ.get("NEVERRED_APP_URL", "http://127.0.0.1:8000").rstrip("/")
RESET_TTL = int(os.environ.get("NEVERRED_RESET_TTL", "3600"))


def ttl_text(seconds):
    """Plazo legible del enlace de recuperación (D-86: decía siempre «1 hora»)."""
    for unit, one, many in ((86400, "día", "días"), (3600, "hora", "horas"),
                            (60, "minuto", "minutos")):
        if seconds >= unit and seconds % unit == 0:
            n = seconds // unit
            return "%d %s" % (n, one if n == 1 else many)
    minutes = max(1, round(seconds / 60))
    return "%d %s" % (minutes, "minuto" if minutes == 1 else "minutos")


def _send(to, subject, text, what):
    """Envía un correo (stdlib). Sin SMTP no envía nada y no escribe el enlace:
    acabaría en el registro en claro. Solo NEVERRED_DEBUG=1 lo muestra."""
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
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.environ.get("NEVERRED_SMTP_FROM", "neverred@localhost")
    msg["To"] = to
    msg.set_content(text)
    port = int(os.environ.get("NEVERRED_SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=15) as s:
        # Sin contexto, smtplib acepta cualquier certificado y entregaría las
        # credenciales y el enlace a quien se interponga (S-25).
        s.starttls(context=ssl.create_default_context(
            cafile=os.environ.get("NEVERRED_SMTP_CA") or None))
        if os.environ.get("NEVERRED_SMTP_USER"):
            s.login(os.environ["NEVERRED_SMTP_USER"], os.environ.get("NEVERRED_SMTP_PASS", ""))
        s.send_message(msg)


def _send_reset_email(to, link):
    """Envía el correo de recuperación de contraseña."""
    _send(to, "NeverRed: recupera tu contraseña",
          "Hola,\n\nPide cambiar tu contraseña en NeverRed (caduca en %s):\n%s\n\n"
          "Si no fuiste tú, ignora este correo.\n" % (ttl_text(RESET_TTL), link),
          "recuperación")


def _send_verify_email(to, link, ttl):
    """Enlace para confirmar el correo de una cuenta nueva (S-44)."""
    _send(to, "NeverRed: confirma tu correo",
          "Hola,\n\nConfirma tu correo para empezar a usar NeverRed (caduca en %s):\n%s\n\n"
          "Si no te has registrado, ignora este correo: la cuenta se borrará sola.\n"
          % (ttl_text(ttl), link), "confirmación")


def _send_existing_email(to, link):
    """Alguien intentó registrarse con un correo que ya tiene cuenta. La web
    responde lo mismo que a una cuenta nueva (S-45); el aviso va por correo."""
    _send(to, "NeverRed: ya tienes una cuenta",
          "Hola,\n\nAlguien ha intentado crear una cuenta de NeverRed con este correo, "
          "pero ya tienes una. Entra en:\n%s\n\nSi no recuerdas la contraseña, "
          "usa «¿Olvidaste tu contraseña?». Si no fuiste tú, ignora este correo.\n" % link,
          "aviso de cuenta existente")


def _send_inactive_email(to, link, delete_at):
    """Aviso previo al borrado de una cuenta inactiva (D-94). Si falla, la
    cuenta no se marca como avisada y no se borra."""
    _send(to, "NeverRed: tu cuenta se borrará por inactividad",
          "Hola,\n\nHace tiempo que no entras en NeverRed. Si no entras antes del %s, "
          "tu cuenta y toda tu contabilidad se borrarán de este servidor.\n\n"
          "Para conservarla, solo tienes que entrar:\n%s\n\n"
          "Si prefieres irte, puedes exportar una copia de tus datos antes.\n"
          % (time.strftime("%d/%m/%Y", time.gmtime(delete_at)), link),
          "aviso de inactividad")


def deliver(send, *args):
    """Envía en segundo plano sin propagar errores: esperar el envío delataría
    si la cuenta existe (S-32), y un fallo de SMTP no debe romper la petición."""
    try:
        send(*args)
    except Exception as e:
        print("[neverred] No se pudo enviar el correo: %s" % e)


def _deliver_reset_email(to, link):
    try:
        _send_reset_email(to, link)
    except Exception as e:
        print("[neverred] No se pudo enviar el correo: %s" % e)
