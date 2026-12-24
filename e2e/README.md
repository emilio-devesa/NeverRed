# Arnés e2e de desarrollo (`AD-21`)

Recorrido de extremo a extremo para proteger el frontal antes de modularizar
`app.js` (fases 2, 4 y 6 del ciclo 2.9.0). **No forma parte de la aplicación**:
no se sirve desde el servidor, no entra en la imagen Docker ni en los
empaquetados, no lo usa el service worker y no se ejecuta en CI ni en la
suite por defecto.

## Qué comprueba

Con una base de datos temporal y un servidor real:

1. El acceso bloquea el fondo (`inert`) y el foco entra en el diálogo.
2. Registro por la interfaz (formulario real, sin atajos de API).
3. Las seis vistas (`inicio`, `diario`, `mayor`, `cuentas`, `informes`,
   `herramientas`) se activan al pulsar su pestaña.
4. Los modales de cuenta, sesiones, telemetría, contraseña, CSV y asiento
   abren, enfocan su primer campo, se cierran y el foco vuelve al disparador
   cuando corresponde (incluido `Escape`).
5. Un asiento cuadrado creado por la UI aparece en el diario y queda en el
   servidor (el estado ya no es global: `app.js` se carga como módulo).
6. La carcasa ESM se carga: `/js/main.mjs` responde como JavaScript y el aviso
   de `file://` queda oculto al servir por HTTP.
7. Al salir, vuelve el acceso, el fondo queda inerte y el foco entra dentro.
8. No hay errores de consola (se ignora el `401` esperado del sondeo inicial).
9. Guardado y pérdida de datos (2.9.2, fase 1): recarga a los 150 ms, corte de
   3 s, respuesta de 2 s, conflicto real, salida con cambios sin subir,
   archivos inválidos, sesión caducada al importar, plantillas mensuales,
   apertura con más deudas que dinero y fila de datos dañada. Los fallos se
   provocan en la página y en la base de datos temporal.
10. Telemetría e importes (2.9.2, fase 2): el interruptor no cambia si el
    servidor falla y un importe guardado por encima del máximo se señala al
    entrar.
11. Cuentas archivadas (`D-39`): editar o duplicar un asiento conserva sus
    cuentas y un asiento nuevo no las ofrece.
12. Extracto del banco (2.10.0): un CSV en Windows-1252 se resume antes de
    importarlo, crea una copia previa y reimportarlo no añade nada.
13. Cuentas e informes (2.10.0): una cuenta archivada se restaura y el balance
    del mes en curso coincide con el acumulado.
14. Datos antiguos (2.10.0): lo que hoy se rechaza se corrige al entrar, con
    aviso, y se guarda en el servidor.
15. Bienvenida (`U-08`): tras saltarla no reaparece, aunque no haya asientos.
16. Registro del servicio público (`S-51`), con su propio servidor: el primer
    paso solo pide el correo; el enlace pide el nombre, la contraseña y las
    condiciones, y sin aceptarlas no se crea la cuenta.

## Requisitos

- Python 3 (`python3 backend/server.py`).
- Node.js 22 o superior (usa `WebSocket` global).
- Chrome, Chromium o la shell headless de Playwright. Si no está en una ruta
  habitual, define `NEVERRED_CHROME=/ruta/al/binario`.

## Uso

```bash
node e2e/e2e.mjs
```

El script crea un directorio temporal, arranca el servidor en un puerto libre,
abre el navegador headless por CDP, ejecuta el recorrido y limpia procesos y
datos al terminar. Sale con código distinto de cero y muestra el log del
servidor y los errores del navegador si algo falla.

El servidor de prueba usa `NEVERRED_FAST_HASH=1` y `NEVERRED_RATE_MAX=1000`
solo en ese proceso, con una BD desechable. Nunca toca la base de datos real.

## Límites

- No sustituye la validación manual con VoiceOver/NVDA, Safari, WebView ni la
  app empaquetada.
- No cubre la PWA/offline, la actualización firmada ni los instaladores.
- No se ejecuta en CI: requiere un navegador y no debe alargar la matriz.
- Si el navegador o Node no están disponibles, el recorrido manual por vista y
  modal sigue siendo obligatorio antes de tocar `app.js`.

## Medición de capacidad (`carga.py`, `D-95`)

```bash
python3 e2e/carga.py [--segundos 10] [--usuarios 20] [--rafaga 64]
```

Arranca su propio servidor con una BD temporal, usuarios y libros sintéticos
(1000 asientos) y PBKDF2 real, y mide inicios de sesión y guardados por
segundo, con su latencia, también durante una ráfaga de inicios de sesión.
`--registro FICHERO` guarda la salida del servidor. Lo borra todo al terminar
y no contacta con nada externo. Las cifras y cómo repetirlas en el servidor
de destino están en `docs/ops/produccion.md`.
