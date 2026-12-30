# Arnés e2e de desarrollo (`AD-21`)

Recorrido de extremo a extremo por la app, con su servidor de verdad y un navegador
Chromium. **No forma parte de la aplicación**: no se sirve desde el servidor, no entra
en la imagen Docker ni en los empaquetados y no lo usa el service worker. El CI lo
ejecuta con cada cambio (trabajo `e2e` de `.github/workflows/ci.yml`); la suite de
`node --test` no lo incluye, porque necesita un navegador.

## Qué comprueba

Con una base de datos temporal y un servidor real:

1. El acceso bloquea el fondo (`inert`) y el foco entra en el diálogo.
2. Registro por la interfaz (formulario real, sin atajos de API).
3. Las siete vistas (`inicio`, `diario`, `mayor`, `cuentas`, `informes`,
   `presupuestos`, `herramientas`) se activan al pulsar su pestaña; cuatro de ellas,
   dentro de Contabilidad.
4. Los modales de cuenta, sesiones, telemetría, contraseña, CSV y asiento
   abren, enfocan su primer campo, se cierran y el foco vuelve al disparador
   cuando corresponde (incluido `Escape`).
5. Un asiento cuadrado creado por la UI aparece en el diario y queda en el
   servidor (el estado ya no es global: `app.js` se carga como módulo). Un importe
   con más de dos decimales o con el punto de los miles se rechaza con su motivo,
   también en los simuladores (`U-92`).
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
    condiciones, y sin aceptarlas no se crea la cuenta. Cambiar de idioma a medias no
    pierde el enlace. Las páginas legales llevan los datos de quien presta el servicio
    (`W-21`). Después, la verificación en dos pasos (`N-10`): sin activarla no se
    entra, se vuelve a entrar con un código y se borra el libro con otro.
17. Accesibilidad y móvil: ningún control sin nombre (`U-13`), Escape y subpestañas
    con el teclado (`U-12`, `U-14`), el foco no se pierde al borrar o reordenar, y
    ninguna vista se sale de la pantalla en un móvil (`U-11`).
18. Sin servidor (`U-39`, `D-131`, `D-132`): la app se abre con la copia de este
    navegador y al volver sube lo hecho, dos cuentas en el mismo navegador no se
    mezclan y salir sin conexión cierra también la sesión del servidor.
19. Service worker: la carcasa queda en la caché y ninguna respuesta de la API.
20. Cuentas (`N-21`, `N-22`, `N-12`): la primera administra las demás con el teclado
    (rol, enlace, buscar, suspender, reactivar y eliminar) y cambia su propio correo.
21. App de escritorio (`N-23`), con su propio servidor: hace una copia al abrirse,
    se elige otra carpeta y el menú de la cuenta cabe entero en un portátil.
22. Lo cambiado en otro dispositivo se ve al volver (`N-24`), y el atajo del icono abre
    un asiento nuevo con la app cerrada y abierta (`N-17`).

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
- No cubre la PWA instalada, la actualización firmada ni los instaladores (estos
  dos, `packaging/e2e_update.py`, solo en el CI).
- Si el navegador o Node no están disponibles, el recorrido manual por vista y
  modal sigue siendo obligatorio antes de tocar `app.js`.

## Medición de capacidad (`carga.py`, `D-95`)

```bash
python3 e2e/carga.py [--segundos 10] [--usuarios 20] [--rafaga 64] [--solo-grandes]
```

Arranca su propio servidor con una BD temporal, usuarios y libros sintéticos
(1000 asientos) y PBKDF2 real, y mide inicios de sesión y guardados por
segundo, con su latencia, también durante una ráfaga de inicios de sesión. Al
final guarda libros de 9 MB desde doce equipos a la vez y dice cuánta memoria ha
ocupado el servidor (`S-70`); con `--solo-grandes` hace solo eso, y falla si el
servidor no aguanta. El CI lo ejecuta así en un contenedor de 512 MB.
`--registro FICHERO` guarda la salida del servidor. Lo borra todo al terminar
y no contacta con nada externo. Las cifras y cómo repetirlas en el servidor
de destino están en `docs/ops/produccion.md`.
