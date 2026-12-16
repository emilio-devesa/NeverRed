"""Contrato de telemetría de la 2.9.1 (backend/telemetry_common.py).

Uso interno de scripts/generate-fixtures.sh. Los identificadores son inventados.
"""
import json
import sys

sys.path.insert(0, sys.argv[1])
import telemetry_common as common  # noqa: E402

INSTALL = "0123456789abcdef0123456789abcdef"


def envelope(version, platform, sends, fails, rows):
    aggregates = [{"event": e, "date": d, "hour": h, "count": c} for e, d, h, c in rows]
    stats = {"total_sends": sends, "total_fails": fails}
    body = {"install_id": INSTALL, "version": version, "platform": platform,
            "client_stats": stats, "aggregates": aggregates}
    error = common.validate_payload(json.loads(json.dumps(body)))
    if error:
        raise SystemExit(error)
    return {"version": version, "platform": platform, "sends": sends, "fails": fails,
            "rows": rows,
            "canonical": common.canonical_envelope(
                INSTALL, version, platform, stats, aggregates).decode()}


json.dump({
    "events": sorted(common.TELEMETRY_EVENTS),
    "namespace": common.SIGN_NAMESPACE,
    "days": common.TELEMETRY_DAYS,
    "maximumAggregates": common.AGGREGATE_MAX_BATCH,
    "maximumCount": common.COUNT_MAX,
    "installID": INSTALL,
    "envelopes": [
        envelope("3.0.0", "iOS", 1, 0, [["app_opened", "2026-12-15", "09", 2]]),
        envelope("3.0.0", "macOS", 12, 3, [
            ["asiento_creado", "2026-12-31", "23", 1_000_000],
            ["vista_inicio", "2026-12-31", "23", 1],
            ["app_opened", "2027-01-01", "00", 1]]),
        envelope("3.10.12-development.4", "iOS", 2, 0, [["export_json", "2028-02-29", "00", 1]]),
    ],
}, sys.stdout, indent=1, sort_keys=True)
