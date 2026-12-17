# NeverRed — monitor de telemetría

Esta rama contiene solo el monitor de telemetría de NeverRed, separado de la
aplicación. Su historial procede de `main`, filtrado para conservar únicamente
estos ficheros, con los autores, fechas y mensajes originales.

- `backend/telemetry_sink.py`: monitor (receptor, almacén y panel local).
- `backend/telemetry_relay.py`: relay independiente para el funnel público.
- `backend/telemetry_common.py` y `backend/telemetry_forward.py`: contrato
  compartido con la app. Cualquier cambio debe aplicarse igual en `main`.
- `docs/ops/telemetry.md`: procedimiento, en su copia pública sin datos reales.

Solo usa la biblioteca estándar de Python; el emparejamiento necesita
`ssh-keygen`.

## Tests

Desde la raíz de la rama:

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done
```

Arrancan el monitor y el relay en `127.0.0.1` con una base de datos temporal;
nada sale del equipo. Las pruebas que necesitan la app (envío desde la app,
relay integrado en `server.py`) siguen en `main`.
