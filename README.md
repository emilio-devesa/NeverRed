# NeverRed — monitor de telemetría

Esta rama contiene solo el monitor de telemetría de NeverRed, separado de la
aplicación. Su historial procede de `main`, filtrado para conservar únicamente
estos ficheros, con los autores, fechas y mensajes originales.

- `backend/telemetry_sink.py`: monitor (receptor, almacén y panel local).
- `backend/telemetry_relay.py`: relay independiente para el funnel público.
- `backend/telemetry_common.py` y `backend/telemetry_forward.py`: contrato
  compartido con la app. Cualquier cambio debe aplicarse igual en `main`.
- `backend/monitor_update.py`: actualizador automático del monitor en macOS.
  Instala cada etiqueta `monitor-vX.Y.Z` firmada con la clave de release (ver
  «Actualización automática» en `docs/ops/telemetry.md`) y baja cada mes la
  tabla de países del relay.
- `backend/make_map.py`: genera el mapa del mundo del panel. Solo hace falta
  para cambiarlo, y no se instala.
- `docs/ops/telemetry.md`: procedimiento, en su copia pública sin datos reales.

Solo usa la biblioteca estándar de Python; el emparejamiento y la firma de
las actualizaciones necesitan `ssh-keygen`, y el actualizador, `git`.

## Tests

Desde la raíz de la rama:

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done
```

Arrancan el monitor y el relay en `127.0.0.1`, en puertos libres y con una base
de datos temporal que borran al acabar; nada sale del equipo. Las pruebas que
necesitan la app (envío desde la app, relay integrado en `server.py`) siguen en
`main`.

## Licencia

Como el resto de NeverRed, es software libre con la [GPL 3.0 o posterior](LICENSE), sin
garantía. En [`AVISOS.md`](AVISOS.md) están el aviso completo y las licencias de los iconos
que son de otros.
