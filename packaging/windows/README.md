# NeverRed para Windows

Dos paquetes con el mismo código:

- **Instalador** (`NeverRed-setup-<v>.exe`): lleva todo lo suyo, también Python.
- **ZIP portable** (`NeverRed-windows-<v>-portable.zip`): sin instalar nada, con el
  Python 3.12 o posterior del equipo.

El tercer paquete de cada release, `NeverRed-windows-<v>.zip`, es el que descarga
el actualizador de la versión instalada.

## Estructura

```
packaging/windows/
├─ launcher.py         lanzador (equivale al Launcher.sh de macOS)
├─ update_run.py       actualizador (equivale a check-update.sh + update-common.sh)
├─ NeverRed.bat        arranque del portable (doble clic)
├─ NeverRed-stop.bat   detiene el servidor del portable por PID
├─ build.ps1           construye los .exe (PyInstaller), los ZIP y el instalador
├─ requirements.txt    PyInstaller y lo que instala, con versión y hash
├─ installer.iss       instalador (Inno Setup 6)
├─ innosetup.ps1       instala en el CI la versión fijada de Inno Setup
├─ make_icon.py        regenera assets/icon.ico a partir de icon.svg (en un Mac)
├─ cacert.pem          certificados raíz (curl.se) para un Windows que no los tenga
└─ selftest.py         pruebas de la lógica (corren en cualquier sistema)
packaging/i18n/        textos de las ventanas, un fichero por idioma (los tres sistemas)
.github/workflows/packaging-windows.yml   lo llama release.yml en los tags v*
```

## Cómo corre la app en Windows

- **Datos:** `%APPDATA%\NeverRed`. El lanzador pasa `NEVERRED_DB` y
  `NEVERRED_DESKTOP_DIR`; `backend/config.py` no sabe nada de Windows.
- **Servidor:** es un proceso hijo del lanzador (`NeverRed.exe --serve`) que solo
  escucha en `127.0.0.1`, así que el cortafuegos no pregunta. Usa el puerto 8000 y,
  si está ocupado, el primero libre hasta el 8009; con `PORT`, solo ese. Escribe el
  que le ha tocado en `server.port` y su salida en `server.log`, en la carpeta de
  datos.
- **Segunda apertura:** si el servidor de esa carpeta de datos sigue en marcha
  (`server.pid`), solo se abre el navegador. No se mira el puerto 8000 sin más,
  porque puede ser el NeverRed de otra persona del mismo equipo.
- **Autoapagado:** como en macOS, unos 20 s después de cerrar la última pestaña
  (`NEVERRED_QUIT_WHEN_IDLE=1` y los latidos de `/api/ping`). Una pestaña oculta
  sigue contando como abierta.
- **Vigía padre-hijo:** en Windows no hay `trap` de señales. El hijo `--serve` vigila
  al lanzador y muere con él.
- **Idioma:** las ventanas del lanzador y del actualizador salen en el de Windows, y
  en español si no es ninguno de los diez de la app.

## Actualizaciones (mismo criterio Ed25519 que macOS y Linux)

1. Al abrir, el lanzador ejecuta `NeverRed-Update.exe --check` (en el portable,
   `update_run.py --check`), salvo con `NEVERRED_NO_UPDATE=1` o si el ajuste **Buscar
   actualizaciones al abrir** está desmarcado (fichero `no_updates` en la carpeta de
   datos).
2. Consulta la última release de GitHub. La app no se abre hasta que esto acaba, así
   que el plazo es de 6 s. Busca el paquete de su clase (`NeverRed-windows-<v>.zip` o
   `…-portable.zip`) y su `.sig`.
3. Pregunta con una ventana propia (tkinter): **Instalar**, **Omitir versión** (se
   recuerda) o **Más tarde**. Si no se puede abrir, usa el cuadro de mensajes de
   Windows: Sí instala y No lo deja para más tarde.
4. Descarga (200 MB y 10 minutos como máximo) y verifica con `ssh-keygen -Y verify`
   (clave pública embebida, identidad `neverred-release`, espacio `neverred-update`).
   Sin OpenSSH 8.9 o posterior no se instala nada y queda anotado en `update.log`. Los
   certificados TLS son los del sistema; si no los tiene, los de `cacert.pem` (o los de
   `NEVERRED_CA`). Sin ellos, tampoco se instala.
5. Intercambio con vuelta atrás: extrae el ZIP a una carpeta hermana
   (`.NeverRed.update-new`), comprueba su versión y su estructura, escribe
   `update.cmd` en la carpeta de datos y el lanzador sale con el código 42. El `.cmd`
   detiene el servidor por PID, aparta la instalación anterior, mueve la nueva,
   comprueba `.update_version`, la abre y se borra.
6. Si el intercambio se queda a medias (`.update_pending`), se reabre la versión
   anterior, que lo explica, y la nueva se vuelve a ofrecer en la siguiente apertura.

## Construir

```powershell
winget install --id JRSoftware.InnoSetup -e --source winget
python -m pip install --require-hashes --only-binary :all: `
  -r packaging\windows\requirements.txt
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 `
  [-Version X.Y.Z] [-SkipExe]
```

- Deja en `dist\windows\` los dos ZIP y, si encuentra Inno Setup 6, el instalador. Con
  `-SkipExe`, solo el portable.
- La versión de PyInstaller de las releases es la de `requirements.txt`; la de Inno
  Setup, la de `innosetup.ps1`.
- Icono: `assets/icon.ico` es el mismo dibujo que el de macOS y va en el repositorio.
  Si cambia `icon.svg`, se regenera en un Mac con
  `python3 packaging/windows/make_icon.py`.
- Telemetría: `-SinkUrl` y `-SinkToken`, o `NEVERRED_BUILD_SINK` y
  `NEVERRED_BUILD_TOKEN`, como en macOS y Linux. Sin ellos, el paquete queda **sin
  destino** y nada sale del equipo.
- La firma Ed25519 de cada paquete es un paso manual posterior
  ([`docs/ops/releases.md`](../../docs/ops/releases.md)). Los `.exe` van sin
  Authenticode a propósito, por eso sale el aviso de SmartScreen.

## Instalador (`installer.iss`)

- **Por usuario y sin UAC** (`PrivilegesRequired=lowest`), en `%LOCALAPPDATA%\NeverRed`:
  el actualizador renombra su propia carpeta y en `Program Files` necesitaría permisos
  de administrador cada vez. Los datos, en `%APPDATA%\NeverRed`, sobreviven a la
  desinstalación.
- **Idioma:** el de Windows. Inno Setup no trae traducción oficial al gallego ni al
  chino: en esos dos casos el asistente sale en español y en inglés. La app sí sale en
  el suyo.
- **Desinstalar:** desde «Apps y características». `[UninstallRun]` cierra NeverRed
  antes de borrar los ficheros.
- `AppMutex=NeverRedAppMutex`: el lanzador lo mantiene mientras corre
  (`hold_app_mutex()`), para que el instalador detecte la app abierta al instalar
  encima.
- Modo silencioso: `NeverRed-setup-<v>.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`.
  El **desinstalador** silencioso falla (código 1, sin tocar nada) si la app sigue
  abierta: no aplica `AppMutex` ni `CloseApplications`, que son solo del instalador.

## Pruebas

- `python3 packaging/windows/selftest.py`: la lógica del lanzador, del actualizador, de
  los textos y del instalador, en cualquier sistema. En un Windows sin OpenSSH se salta
  la de la firma.
- `packaging/e2e_update.py windows`, en el trabajo `update-windows` de la CI, en un
  Windows real y con la carpeta de instalación con espacios y tildes. Para el instalador
  y para el portable: instala, guarda un asiento, actualiza y comprueba que sigue ahí;
  rechaza una firma ajena; vuelve a la versión anterior si la carpeta está en uso, y
  avisa si el puerto pedido está ocupado. También abre la ventana de actualización,
  cierra el portable con `NeverRed-stop.bat`, desinstala conservando los datos y mira que
  el lanzador empaquetado sea el del código. **No la ejecutes en tu equipo**: instala y
  desinstala NeverRed.

Variables para probar:

- `NEVERRED_APPDATA_DATA`: otra carpeta de datos.
- `NEVERRED_NO_UPDATE=1`: no busca actualizaciones.
- `NEVERRED_BROWSER=none`: no abre el navegador.
- `NEVERRED_UPDATE_CHOICE=install|skip|later`: respuesta fija, sin ventana.
- `NEVERRED_CA`: otro fichero de certificados para el actualizador.

Mirado con fotos en el Windows de la CI (30-12-2026): el asistente del instalador en
japonés, ruso, alemán, gallego (sale en español) y chino (en inglés), y la ventana de
actualización, las dos cosas con la pantalla al 100 % y al 150 %. Tras cambiar un texto o
esas ventanas, míralas otra vez: las pruebas no ven si algo sale borroso o cortado.

## Lecciones de Windows real

Fallos encontrados en máquinas de verdad que el código evita a propósito:

- Un `.exe` de PyInstaller solo lleva los módulos que importa su fichero de entrada. El
  hijo `--serve` carga `server.py` desde el disco, así que `launcher.py` importa todos
  los de la biblioteca estándar que usa `backend/`. `selftest.py` falla si falta uno.
- `Copy-Item` a una carpeta que no existe crea un **fichero** con ese nombre: hay que
  crear antes la carpeta.
- PowerShell no espera a un `.exe` sin consola: `Start-Process -Wait` y la salida a un
  fichero.
- `time.strftime("%F")` falla en Windows.
- Un fichero abierto por el propio proceso no se puede borrar: leer, cerrar y borrar.
- `ren` solo acepta un nombre, no una ruta: por eso `update.cmd` lo recibe aparte.
