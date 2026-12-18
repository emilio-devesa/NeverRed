"""Rutas de telemetría: consentimiento, eventos, resumen y reenvío.

La clase se mezcla en el `Handler` de server.py, que aporta la sesión, la
respuesta JSON, la auditoría y los límites de intentos.
"""
import json
import os
import time

from money import parse_json
from schema import CONSENT_NOTICE, db
from telemetry import (
    SINK_LOCAL,
    TELEMETRY_DAYS,
    TELEMETRY_SINK,
    TELEMETRY_TOKEN,
    SERVER_EVENTS,
    _validate_telemetry,
    enrich_events,
    forward_once,
    forward_state,
    identity_status,
    relay_ingest,
)


class TelemetryRoutes:
    def _api_telemetry(self):
        # Guarda el lote si el usuario dio su consentimiento y todo él pasa el
        # catálogo. Si hay destino, `forward_loop` envía después solo el agregado.
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        row = con.execute("SELECT enabled FROM telemetry_consent WHERE user_id = ?",
                          (user["id"],)).fetchone()
        if not row or not row["enabled"]:
            con.close()
            return self._send_json(403, {"error": "Telemetría no activada."})
        body = self._read_json()
        events = body.get("events") if isinstance(body, dict) else None
        err = _validate_telemetry(events)
        if not err and any(e["event"] in SERVER_EVENTS for e in events):
            err = "Evento reservado al servidor."
        if err:
            con.close()
            return self._send_json(400, {"error": err})
        now = int(time.time())
        events = enrich_events(con, user, events, now)
        con.executemany(
            "INSERT INTO telemetry_events (ts, user_id, event, props) VALUES (?,?,?,?)",
            [(now, user["id"], e["event"], json.dumps(e["props"], sort_keys=True))
             for e in events])
        con.execute("DELETE FROM telemetry_events WHERE ts <= ?", (now - TELEMETRY_DAYS * 86400,))
        con.commit()
        con.close()
        self._send_json(200, {"ok": True, "received": len(events)})

    def _api_telemetry_consent(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        row = con.execute("SELECT enabled, asked FROM telemetry_consent WHERE user_id = ?",
                          (user["id"],)).fetchone()
        con.close()
        self._send_json(200, {"enabled": bool(row and row["enabled"]),
                              "asked": bool(row and row["asked"])})

    def _api_telemetry_consent_put(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json()
        if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        con = db()
        con.execute(
            "INSERT INTO telemetry_consent (user_id, enabled, asked, notice) VALUES (?,?,1,?) "
            "ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled,"
            " asked=1, notice=excluded.notice",
            (user["id"], 1 if body["enabled"] else 0, CONSENT_NOTICE))
        if not body["enabled"]:
            # Al revocar, se borra lo acumulado: sin consentimiento no hay datos.
            con.execute("DELETE FROM telemetry_events WHERE user_id = ?", (user["id"],))
            con.execute("DELETE FROM telemetry_milestones WHERE user_id = ?", (user["id"],))
        con.commit()
        con.close()
        self._audit("telemetry_consent", user["id"], "enabled=%s" % body["enabled"])
        self._send_json(200, {"ok": True, "enabled": body["enabled"]})

    def _api_telemetry_summary(self):
        # Agregado local de los últimos 30 días, para el panel del usuario.
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        rows = con.execute(
            "SELECT event, COUNT(*) FROM telemetry_events "
            "WHERE user_id = ? AND ts > ? GROUP BY event ORDER BY 2 DESC",
            (user["id"], int(time.time()) - 30 * 86400)).fetchall()
        con.close()
        self._send_json(200, {"summary": [{"event": e, "count": c} for e, c in rows]})

    def _api_forward_status(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        st = forward_state()
        now = int(time.time())
        sends, fails = st["total_sends"], st["total_fails"]
        ident = identity_status()
        self._send_json(200, {"configured": bool(TELEMETRY_SINK),
                              "last_ok": st["last_ok"], "fails": st["fails"],
                              "next_retry_in": max(0, st["next_retry"] - now),
                              "total_sends": sends, "total_fails": fails,
                              "mean_fails": round(fails / sends, 2) if sends else 0,
                              "enroll": ident if not TELEMETRY_TOKEN else "legacy",
                              "enrolled": ident == "approved" or bool(TELEMETRY_TOKEN)})

    def _api_ingest_relay(self, endpoint="ingest"):
        # Las betas sin tailnet envían aquí (URL pública); se reenvía tal cual
        # al sink local, que revalida bearer/firma + allowlist. Destino fijo a
        # localhost: sin SSRF posible. Con rate-limit anti-spam.
        if self._rate_limited(self.client_ip()):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 1_000_000:
            return self._send_json(400, {"error": "Cuerpo inválido."})
        try:
            raw = self.rfile.read(length)
            self._body_read = True
            parse_json(raw.decode("utf-8"))
        except Exception:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        code, resp = relay_ingest(
            raw, self.headers.get("Authorization") or "",
            os.environ.get("NEVERRED_SINK_LOCAL", "").rstrip("/") or SINK_LOCAL,
            endpoint)
        if code == 502:
            return self._send_json(502, {"error": "Receptor no disponible; se reintentará."})
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(resp)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self._cors_headers()
        self.end_headers()
        self.wfile.write(resp)

    def _api_enroll_relay(self):
        # Enrolamiento hacia el sink local (mismo canal que la ingesta).
        return self._api_ingest_relay("enroll")

    def _api_forward_now(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        try:
            status = forward_once(force=True)
        except Exception:
            status = {"configured": bool(TELEMETRY_SINK), "pending": -1, "sent": False}
        self._send_json(200, status)
