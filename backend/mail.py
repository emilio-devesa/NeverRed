"""Correo de recuperación de contraseña (smtplib de la biblioteca estándar)."""
import os
import ssl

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


def _send_reset_email(to, link):
    """Envía el correo de recuperación (stdlib). Sin SMTP, lo muestra por consola (desarrollo)."""
    host = os.environ.get("NEVERRED_SMTP_HOST")
    if not host:
        # Sin SMTP no se envía nada: el token NUNCA se imprime (acabaría en el
        # log en claro). Solo en modo depuración explícito se muestra.
        if os.environ.get("NEVERRED_DEBUG") == "1":
            print("[neverred] (debug) Enlace de recuperación para %s: %s" % (to, link))
        else:
            # Sin la dirección: el registro no guarda datos personales (S-42).
            print("[neverred] SMTP sin configurar: no se pudo enviar un correo de "
                  "recuperación (define NEVERRED_SMTP_*; en desarrollo usa NEVERRED_DEBUG=1).")
        return
    import smtplib
    from email.message import EmailMessage
    msg = EmailMessage()
    msg["Subject"] = "NeverRed: recupera tu contraseña"
    msg["From"] = os.environ.get("NEVERRED_SMTP_FROM", "neverred@localhost")
    msg["To"] = to
    msg.set_content(
        "Hola,\n\nPide cambiar tu contraseña en NeverRed (caduca en %s):\n%s\n\n"
        "Si no fuiste tú, ignora este correo.\n" % (ttl_text(RESET_TTL), link))
    port = int(os.environ.get("NEVERRED_SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=15) as s:
        # Sin contexto, smtplib acepta cualquier certificado y entregaría las
        # credenciales y el enlace a quien se interponga (S-25).
        s.starttls(context=ssl.create_default_context(
            cafile=os.environ.get("NEVERRED_SMTP_CA") or None))
        if os.environ.get("NEVERRED_SMTP_USER"):
            s.login(os.environ["NEVERRED_SMTP_USER"], os.environ.get("NEVERRED_SMTP_PASS", ""))
        s.send_message(msg)


def _deliver_reset_email(to, link):
    try:
        _send_reset_email(to, link)
    except Exception as e:
        print("[neverred] No se pudo enviar el correo: %s" % e)
