# NeverRed 🟢

Contabilidad personal con el sistema de **doble partida**. Simple para empezar, rigurosa para mantener.

> Cada euro tiene dos caras: de dónde viene y a dónde va. Si **debe = haber**, nunca estarás en rojo sin saberlo.

📖 **Documentación web**: [emilio-devesa.github.io/NeverRed](https://emilio-devesa.github.io/NeverRed/) (guía de uso, despliegue, API y desarrollo).

- [Descargar para macOS](#descargar-para-macos) · [Descargar para Linux](#descargar-para-linux) · [Descargar para Windows](#descargar-para-windows-sin-instalar-nada) · [Uso en el escritorio](#uso-en-el-escritorio) · [Puesta en marcha](#puesta-en-marcha-con-usuarios-y-base-de-datos) · [Qué incluye](#qué-incluye) · [Capturas](#capturas) · [Reglas contables](#reglas-contables-aplicadas) · [Estructura](#estructura) · [API](#api) · [Despliegue](#despliegue) · [Releases](#releases-automáticas-con-github-actions) · [Licencia](#licencia)

## Descargar para macOS

1. Descarga el `.dmg` desde **Releases** en GitHub (vale para Intel
   y Apple Silicon).
2. Ábrelo y arrastra **NeverRed** a **Aplicaciones**.
3. Haz doble clic en NeverRed. La app no lleva certificado de Apple, así que la
   primera vez macOS la bloquea («No se ha abierto NeverRed.app»): pulsa
   **Aceptar**, abre **Ajustes → Privacidad y seguridad**, baja hasta el aviso,
   pulsa **Abrir igualmente** y confirma una vez más
   ([paso a paso con capturas](https://emilio-devesa.github.io/NeverRed/guia#instalar-en-macos-primera-vez)).
4. Se abre en tu navegador. Listo.

> Si prefieres el **Terminal**, ejecuta `xattr -cr /Applications/NeverRed.app` antes
> del primer doble clic y macOS no la bloqueará: quita la marca de descarga de
> internet.

Necesita Python 3, que no siempre está en un Mac nuevo. Si falta, la app te lo
dice al abrirla: instálalo desde [python.org](https://www.python.org/downloads/)
o escribe `xcode-select --install` en el Terminal, y vuelve a abrirla. No hace
falta nada más. Tus datos quedan en tu Mac
(`~/Library/Application Support/NeverRed`).
Las siguientes actualizaciones llegan desde la propia app y macOS no vuelve a
bloquearla.

NeverRed vive en el Dock mientras está abierta: al salir de ella
(cmd+Q o clic derecho → Salir) se detiene el servidor y no queda
actividad en segundo plano.

## Descargar para Linux

1. Descarga el `.AppImage` desde **Releases** en GitHub.
2. Dale permiso de ejecución (clic derecho → Propiedades → Permisos, o
   `chmod +x NeverRed-*.AppImage`) y haz doble clic.

Necesita `python3`, que casi todas las distribuciones ya traen; si falta, la app
te avisa.

Tus datos quedan en `~/.local/share/NeverRed`. Para detenerlo del todo:
`./NeverRed-*.AppImage --stop`. La ventana de actualización es propia si el
sistema tiene `python3-tk`; si no, usa zenity o kdialog; sin ninguno, avisa por
consola y sigue.

## Descargar para Windows (sin instalar nada)

1. Descarga `NeverRed-setup-*.exe` desde **Releases** en GitHub.
2. Haz doble clic: el asistente sale en el idioma de Windows (en español si es
   gallego y en inglés si es chino) e instala **sin permisos de
   administrador** (para tu usuario, en
   `%LOCALAPPDATA%\NeverRed`), con accesos directos en el menú inicio y
   —si los marcas— en el escritorio.
3. Abre NeverRed desde el menú inicio: se abre en tu navegador. Listo.

No pide instalar Python ni nada más (el `exe` lleva todo lo suyo). Tus
datos quedan en tu equipo (`%APPDATA%\NeverRed`) y **se conservan** si
desinstalas (Apps y características → NeverRed: quita el programa, no
toca los datos).

> Windows puede mostrar el aviso de SmartScreen la primera vez
> («Windows protegió tu PC»): pulsa **Más información → Ejecutar de
> todas formas**. Solo pasa la primera vez; el binario va sin
> certificado Authenticode a propósito (igual que el DMG que no se
> firma con certificado Apple): la integridad la garantiza la firma
> Ed25519 que acompaña a cada release.

> **Si vienes de la 2.9.x en Windows**, instala esta versión a mano una sola vez,
> con el `NeverRed-setup-*.exe`: el actualizador de esas versiones no completa el
> cambio. Tus datos se conservan.

También hay un **ZIP portable** (`NeverRed-windows-*-portable.zip`) para
llevarla en una carpeta sin instalar nada. Requiere Python 3.12 en el
equipo; se arranca con `NeverRed.bat` y se detiene con
`NeverRed-stop.bat`.

## Uso en el escritorio

Igual en macOS, Linux y Windows:

- **Actualizaciones**: al abrirse, la app pregunta a GitHub (`api.github.com`) si
  hay una versión nueva. Si la hay, enseña los cambios y eliges **Instalar**
  (la descarga, comprueba su firma, la sustituye y se reabre sola), **Omitir
  versión** o **Más tarde**. GitHub ve tu dirección IP, pero ningún dato
  tuyo; con mala conexión, la espera es de 6 segundos como mucho. Para que no pregunte, desmarca
  **Buscar actualizaciones al abrir** en el menú de tu cuenta: vale para todos los
  que usan esa instalación, y por eso solo lo cambia una cuenta administradora. También
  sirve la variable `NEVERRED_NO_UPDATE=1`.
- **Copias automáticas** (2.23.0): cada día que se usa, la app guarda una copia de todas las
  cuentas en la carpeta `backups` de tus datos y conserva las 14 últimas. Cada una ocupa lo
  mismo que `neverred.db`. En el menú de tu cuenta → **Copias automáticas**, una cuenta
  administradora puede elegir otra carpeta, mejor en otro disco o en la de tu nube, o
  apagarlas. Allí se crea una carpeta para este equipo (`NeverRed-<equipo>-<código>`), así que
  varios equipos pueden usar la misma. Si macOS pregunta si NeverRed puede usar esa carpeta o
  ese disco, acéptalo: sin permiso no hay copia. Si la carpeta no aparece, por ejemplo porque
  el disco está desconectado, la app lo avisa en Inicio y no las guarda en otro sitio. **Van sin
  cifrar**: quien pueda abrir la carpeta puede leerlas
  ([cómo recuperar una](#recuperar-una-copia-automática)).
- **Puerto**: usa el 8000 y, si lo tiene otro programa, el primero libre hasta el
  8009. Con la variable `PORT` usa solo el que digas. El navegador guarda por
  separado lo de cada puerto (el tema elegido y la copia para trabajar sin
  conexión); tus datos son siempre los mismos.
- **Cerrar**: al cerrar su última pestaña en el navegador se apaga sola en unos
  20 segundos. Si la abres otra vez con el servidor en marcha, lo reutiliza.
- **Idioma**: las ventanas de la app (actualización y errores) salen en el del
  sistema, y en español si no es uno de los diez.

### Recuperar una copia automática

Cada copia lleva la contabilidad de todas las cuentas tal como estaba ese día. Lo que se haya
apuntado después no está en ella. Si solo quieres deshacer algo tuyo, mira antes el
**Historial** del menú de tu cuenta.

1. Cierra NeverRed y espera medio minuto a que se apague.
2. Abre la carpeta de tus datos (la indica el apartado de cada sistema) y cambia el nombre de
   `neverred.db` a `neverred-antes.db`, para poder volver atrás. Si hay un `neverred.db-wal` y
   un `neverred.db-shm`, cámbiales también el nombre: son parte de esa base de datos y
   estropearían la copia.
3. Copia ahí la que quieras recuperar, por ejemplo `backups/neverred-20261230-101500.db`
   (año, mes, día y hora), y llámala `neverred.db`. En un disco externo puede haber, junto a
   cada copia, otro archivo que empieza por `._`: es de macOS y no es una copia.
4. Abre NeverRed. Entra con el correo y la contraseña que tenías el día de la copia.

Tu navegador guarda además lo último que tuviste a la vista. Si avisa de que hay dos
versiones, elige **Recargar esos datos** para quedarte con la de la copia.

`secret.key` no va en las copias: es la clave que protege la verificación en dos pasos y la de
Alpha Vantage. Si recuperas la copia en otro equipo o la has perdido, entra con un código de
recuperación y vuelve a escribir la clave de Alpha Vantage. Para comprobar una copia sin
tocarla: `python3 backend/backup.py --verify <copia>.db`.

### Recuperar la contraseña sin correo

Si en esa instalación hay otra cuenta administradora, puede darte un enlace desde
**Administrar cuentas** ([qué es](#administrar-cuentas)). Si no, la app de escritorio no
puede enviar correos, pero puede escribir el enlace en un fichero de tu equipo:

1. Cierra NeverRed, espera medio minuto a que se apague y ábrela con
   `NEVERRED_DEBUG=1`:

   ```bash
   # macOS, en el Terminal
   NEVERRED_DEBUG=1 /Applications/NeverRed.app/Contents/MacOS/NeverRed
   # Linux
   NEVERRED_DEBUG=1 ./NeverRed-X.Y.Z.AppImage
   ```

   En Windows, en el **Símbolo del sistema**, son dos órdenes:

   ```bat
   set NEVERRED_DEBUG=1
   "%LOCALAPPDATA%\NeverRed\NeverRed.exe"
   ```
2. En la pantalla de acceso, pulsa **¿Olvidaste tu contraseña?**, escribe el correo
   de tu cuenta y pulsa **Enviar enlace**.
3. Abre `server.log`, en la carpeta de tus datos (la indica el apartado de cada
   sistema), y copia en el navegador el enlace que contiene `#reset=`. Vale una
   hora y una sola vez.
4. Escribe la contraseña nueva, cierra NeverRed y ábrela como siempre.

Con `python3 backend/server.py` es igual, pero el enlace sale en el terminal.

### Entrar sin el móvil ni los códigos

Si usas la verificación en dos pasos y no tienes a mano la aplicación de códigos, entra con
uno de tus **códigos de recuperación** (**Usar un código de recuperación**, debajo de
**Entrar**). Si tampoco los tienes, te la puede quitar otra cuenta administradora
([cómo](#administrar-cuentas)). Si no hay ninguna, se quita desde el equipo donde está
instalada NeverRed:

1. Cierra NeverRed, espera medio minuto a que se apague y ábrela con `NEVERRED_2FA_OFF` y
   el correo de tu cuenta:

   ```bash
   # macOS, en el Terminal
   NEVERRED_2FA_OFF=tu@correo.com /Applications/NeverRed.app/Contents/MacOS/NeverRed
   # Linux
   NEVERRED_2FA_OFF=tu@correo.com ./NeverRed-X.Y.Z.AppImage
   ```

   En Windows, en el **Símbolo del sistema**:

   ```bat
   set NEVERRED_2FA_OFF=tu@correo.com
   "%LOCALAPPDATA%\NeverRed\NeverRed.exe"
   ```
2. Entra con tu contraseña, que no cambia. `server.log`, en la carpeta de tus datos, dice
   si se ha quitado.
3. Cierra NeverRed y ábrela como siempre. Para volver a activarla: menú de tu cuenta →
   **Verificación en dos pasos**.

En un servidor o en Docker lo hace quien lo administra: arranca una vez con la variable,
mira el registro y la quita. **¿Olvidaste tu contraseña?** no sirve para esto: cambia la
contraseña, pero al entrar se sigue pidiendo el código.

### Administrar cuentas

La primera cuenta de cada instalación es **administradora** (2.22.0; si ya había varias, la
más antigua). En el menú de su cuenta tiene **Administrar cuentas**: la lista de todas, de
20 en 20, con su nombre, su correo, lo que ocupan su libro y su historial y si usan la
verificación en dos pasos. Se puede buscar por nombre o por correo (2.23.0). De la
contabilidad de los demás no puede ver nada más. En cada cuenta puede:

- **Hacer administradora** o **Hacer normal**. A la primera no se le puede quitar el rol.
- **Restablecer contraseña**: crea un enlace para elegir otra, que vale una hora y una sola
  vez; hasta que se use, sigue valiendo la de ahora. Si el servidor envía correos, le llega
  a esa persona. Si no, como en la app de escritorio, se enseña para que se lo des tú.
- **Quitar la verificación** en dos pasos a quien se ha quedado sin móvil y sin códigos. En
  un servidor público tendrá que activarla otra vez al entrar.
- **Suspender** (2.23.0): cierra sus sesiones y no la deja entrar. Sus datos no se tocan, y
  **Reactivar** lo deshace.
- **Eliminar** (2.23.0): borra la cuenta y toda su contabilidad, por ejemplo si lo pide
  alguien que ya no puede entrar. No se puede deshacer.

Cada cambio pide la contraseña de quien lo hace, y su código si usa la verificación. Se
apunta en el registro de actividad y, si hay correo, se avisa a la otra persona. A una cuenta
administradora no se la puede suspender ni eliminar: antes hay que hacerla normal. La única
cuenta administradora no puede eliminarse a sí misma mientras haya otras: antes tiene que dar
el rol a alguna.

En un servidor nuevo, **crea tú la primera cuenta** antes de dar la dirección a nadie. Si en
uno que ya tenías la más antigua no es la tuya, arráncalo una vez con
`NEVERRED_ADMIN=tu@correo.com` y quita después la variable: hace administradora también a tu
cuenta, pero la primera lo sigue siendo.

## Puesta en marcha (con usuarios y base de datos)

La app requiere registrarse con correo y contraseña antes de usarla. Los usuarios y sus datos contables se guardan en una base de datos SQLite a través del servidor incluido (solo biblioteca estándar de Python, sin dependencias):

```bash
python3 backend/server.py
```

Abre entonces **http://127.0.0.1:8000** y entra: lo primero es el inicio
de sesión (con casilla **Recuérdame** y lista de usuarios de ese
navegador: avatar, nombre y correo enmascarado; un clic y solo pide la
contraseña, al estilo macOS). En un equipo compartido, desmárcala: el navegador no
guarda tu nombre ni tu correo, ni las cuentas que usas en los accesos rápidos, y tampoco
una copia de tu libro salvo los cambios que aún no han llegado al servidor.
Si el servidor no responde, puedes trabajar con la copia de ese navegador sin escribir
la contraseña, siempre que entraras con **Recuérdame**, no hayas cerrado la sesión y la
hayas abierto con conexión en los últimos 30 días. Los cambios se suben al volver la
conexión.
Opciones del servidor: `python3 backend/server.py --port 8001 --host 127.0.0.1`.
El servidor escucha en localhost por defecto; para exponerlo en red, ponlo
detrás de Caddy/TLS (ver [Despliegue](#despliegue)) en lugar de abrirlo en claro.

Para verla con datos de ejemplo, entra como **Demo** (al final de la lista
de acceso) o crea un usuario de prueba desde el terminal:

```bash
python3 backend/seed_demo.py   # prueba@neverred.local / DemoNeverRed2026 (solo desarrollo)
```

> ⚠️ Abre siempre la app desde **http://127.0.0.1:8000**, no con doble clic en
> `index.html`. La carcasa usa **módulos ES** (`js/main.mjs`), que el navegador no
> carga con `file://`; abrir el archivo directamente ya no funciona y la página
> muestra un aviso con la dirección correcta. Sin HTTP tampoco hay sesión por
> cookie ni service worker.

- La BD se crea sola en `backend/neverred.db`. Las cuentas están en la tabla
  `users`, la contabilidad de cada una en `user_data` y sus versiones anteriores
  en `data_snapshots`; el esquema completo está en `backend/schema.py`.
- Las contraseñas **nunca** se guardan en texto plano: hash PBKDF2-HMAC-SHA256 con sal aleatoria.
  Llevan 8 caracteres o más, y desde la 2.23.0 no se puede elegir una de las que se prueban
  primero: las más comunes, una fila del teclado, algo repetido, o el nombre o el correo de la
  cuenta. Con una que ya se tuviera se sigue entrando.
- Las sesiones usan token aleatorio con caducidad de 30 días, servido en
  **cookie `HttpOnly` + `SameSite=Lax`** (con HTTPS, `Secure` y con el nombre
  `__Host-nr_session`, que ningún otro subdominio puede poner; sin él,
  `nr_session`). En la BD solo se
  guarda el **hash SHA-256** del token; el valor en claro vive en la cookie.
  El token nunca se expone al JavaScript del frontal.
- **Avisos por correo** (2.23.0): con SMTP, el dueño de una cuenta recibe un correo cuando se
  cambian su contraseña, su correo, su verificación en dos pasos o sus códigos de
  recuperación, cuando la cuenta se elimina, cuando quien administra cambia algo en ella y
  cuando se entra desde un navegador nuevo. El navegador se reconoce por otra cookie,
  `nr_device` (`HttpOnly` y `SameSite=Lax`; dura un año o, sin **Recuérdame**, hasta cerrarlo),
  de la que en la BD solo queda una huella distinta para cada cuenta. De cada clase salen
  como mucho 5 al día. Al actualizar, el primer acceso desde cada navegador también avisa.
- **Cambiar el correo** (2.23.0): en el menú de la cuenta. Pide la contraseña, y el código si
  se usa la verificación, y no cambia nada hasta escribir el que llega a la dirección nueva;
  a la anterior se le avisa. Se pueden pedir 5 códigos al día. Sin SMTP cambia en el momento.
- **Recuperar contraseña**: enlace de un solo uso (1 h) por correo con SMTP
  estándar (`NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM`, `NEVERRED_APP_URL`).
  Sin SMTP no se envía nada, la pantalla de acceso lo dice y el enlace **no**
  aparece en la consola. En un equipo propio puedes obtenerlo con
  `NEVERRED_DEBUG=1` ([cómo hacerlo](#recuperar-la-contraseña-sin-correo)). La app
  de escritorio no trae SMTP configurado.
  Por el puerto 465 la conexión va cifrada desde el principio y por los demás se cifra con
  STARTTLS; sin cifrar no se envía nada. El certificado del servidor de correo se comprueba
  siempre; si usa una autoridad propia, indícala con `NEVERRED_SMTP_CA` (fichero PEM).
- **Verificación en dos pasos** (2.20.0): además de la contraseña, un código de 6 cifras
  de una aplicación del móvil (Google Authenticator, Microsoft Authenticator, Aegis…; TOTP,
  RFC 6238). Se ofrece una vez al crear la cuenta y, a las que ya existían, la próxima vez
  que entren; se puede dejar para luego. Se activa escaneando un código QR, que se dibuja en
  el navegador sin pasar por ningún otro servicio, y da diez **códigos de recuperación** por
  si pierdes el móvil. El código se pide al entrar y para borrar los datos, eliminar la
  cuenta, cambiar la contraseña, restaurar una versión y cambiar o quitar la verificación.
  Cada uno vale una sola vez: para dos cosas seguidas hay que esperar al siguiente, como
  mucho 30 segundos. En un servidor público (`NEVERRED_VERIFY_EMAIL=1`) es
  **obligatoria**: nadie llega a su libro sin activarla. La demo no la usa. El servidor y el
  móvil tienen que estar en hora, con medio minuto de margen.
- **Administradores** (2.22.0): la primera cuenta que se crea puede ver las demás, elegir
  quién más administra, restablecer contraseñas, quitar la verificación en dos pasos y
  suspender o eliminar cuentas ([qué puede hacer](#administrar-cuentas)). El permiso se
  comprueba en cada petición.
- **Demo y registro**: abiertos por defecto. En un servidor expuesto puedes
  desactivar la demo con `NEVERRED_DEMO=0` y, cuando ya hayas creado las cuentas
  que necesitas, cerrar el registro con `NEVERRED_REGISTRATION=0`. Cada visitante
  de la demo tiene su propia cuenta temporal, sin contraseña, con datos de
  muestra; nadie más la ve y se borra a las 4 horas (como mucho 1000 a la vez).
  La demo compartida `demo@neverred.local` de versiones anteriores se borra al
  arrancar.
- **Confirmar el correo** (`NEVERRED_VERIFY_EMAIL=1`, desactivado por defecto):
  para un servidor público. Registrarse son dos pasos: primero solo se pide el
  correo, y la respuesta es siempre «te hemos enviado un correo», exista o no la
  cuenta; el enlace (48 h) abre el formulario con el nombre, la contraseña y las
  condiciones, y al enviarlo se crea la cuenta y se entra. Nadie puede dejar así
  una contraseña puesta en el correo de otra persona. Si el correo ya tenía
  cuenta, el mensaje lo avisa. Las cuentas sin confirmar se borran a las 48 h, y
  se admiten 5 cuentas nuevas por IP y día: súbelo con
  `NEVERRED_REGISTER_PER_IP_DAY` (`0` = sin tope) si muchos usuarios salen por
  la misma IP, como en una oficina o una red móvil. Detrás de Caddy hace falta
  `NEVERRED_TRUST_PROXY=1`, o el tope será para todos los visitantes juntos; el
  servidor lo avisa al arrancar. Exige SMTP y
  `NEVERRED_APP_URL`: sin ellos, el servidor no arranca. Las cuentas que ya
  existían quedan confirmadas.
- **Condiciones y privacidad** (con `NEVERRED_VERIFY_EMAIL=1`): `condiciones.html`
  y `privacidad.html` se enlazan desde el acceso y el pie, y registrarse exige
  aceptarlas. Se guardan la versión aceptada y la fecha; si sube
  `TERMS_VERSION` (`backend/config.py`), se piden de nuevo al entrar. Son un
  borrador: haz que los revise un profesional antes de abrir el servicio. Los datos
  de quien lo presta se ponen con `NEVERRED_LEGAL_*` (2.23.0; están entre las variables
  de [Despliegue](#despliegue)), y el servidor avisa al arrancar de los que falten.
  Quien no las acepta puede exportar sus datos y eliminar su cuenta desde esa misma
  pantalla.
- **Cuentas inactivas** (`NEVERRED_INACTIVE_DAYS`, `0` = nunca, por defecto):
  tras esos días sin entrar se avisa por correo y, si nadie entra en los 30
  días siguientes, la cuenta se borra. Sin aviso enviado no se borra nada. Para
  el servicio público se recomiendan 730 días (24 meses, como dice
  `privacidad.html`). Exige SMTP y `NEVERRED_APP_URL`. Las cuentas que ya
  existían cuentan desde que se actualiza el servidor. Las administradoras y las
  suspendidas no se borran nunca por esto.
- **Cuota por usuario** (`NEVERRED_USER_MAX_BYTES`, en bytes; `0` = sin
  cuota): por defecto, 5 MB (unos 22 000 asientos) en el servicio público
  (`NEVERRED_VERIFY_EMAIL=1`) y sin cuota en la app de escritorio y en los
  servidores propios. Un guardado que supera la cuota y hace crecer el libro
  se rechaza con `413` y lo no guardado sigue en el navegador; si no lo hace
  crecer, se acepta, para que quien ya la supera pueda seguir corrigiendo.
- **Sesiones**: listado propio, con el navegador y el sistema de cada una
  («Firefox · Windows»: no se guarda nada más del `User-Agent`), y rotación
  (`GET /api/sessions`, `POST /api/sessions/rotate`). Caducan a los `NEVERRED_SESSION_DAYS` días
  (30 por defecto) o, antes, tras `NEVERRED_SESSION_IDLE_DAYS` días sin uso
  (7 por defecto). Sin **Recuérdame** duran como mucho un día y se cierran con
  el navegador.
- **Autoapagado** (modo `.app`): `NEVERRED_QUIT_WHEN_IDLE=1` apaga el
  servidor `NEVERRED_IDLE_TIMEOUT` segundos (20) después de cerrar la última
  pestaña. Una pestaña oculta sigue contando como abierta, aunque el navegador
  frene sus latidos. Si una página deja de dar señales sin despedirse (el
  navegador ha fallado o la ha congelado), el servidor se apaga a los 2 minutos,
  o a la hora si estaba oculta.
- **Auditoría**: `audit_log` registra accesos, cambios de clave, de correo y de la verificación
  en dos pasos, resets, borrados y lo que hace cada administrador en las demás cuentas. Todo
  se borra a los 90 días. Los accesos y lo demás que se repite mucho tienen además un tope de
  filas (`NEVERRED_AUDIT_MAX`), que no afecta a los cambios de seguridad (2.23.0).
- **Rate-limit**: máx. 10 intentos por IP cada 10 min (`NEVERRED_RATE_MAX/WINDOW`)
  y 50 por cuenta, vengan de donde vengan. Entrar, escribir el código, registrarse,
  confirmar el correo, recuperar la contraseña y abrir la demo llevan cada uno su
  cuenta: agotar una no bloquea las demás. Acertar no borra los fallos anteriores.
  Cambiar la contraseña y eliminar la cuenta admiten 10 fallos por usuario, y la clave de
  Alpha Vantage se puede cambiar 10 veces cada 10 min. Los códigos
  de la verificación en dos pasos, 5 fallos por cuenta cada 10 min y 20 al día; los de
  recuperación no tienen tope, porque no se pueden adivinar: así, quien pruebe códigos no
  deja fuera al titular.
  Tras un proxy (Caddy, Docker) todos los clientes se ven como una sola IP:
  activa `NEVERRED_TRUST_PROXY=1` **solo** si el proxy es de tu confianza
  (Caddy ya envía `X-Forwarded-For`) y no se puede llegar al servidor sin pasar
  por él: quien entre directamente podría inventarse su IP y saltarse el límite.
  El servidor toma el **último** valor de `X-Forwarded-For`, el que escribe el
  proxy que tiene delante: confía en un solo salto. Con varios proxies en
  cadena (p. ej. una CDN y luego Caddy), haz que el último reemplace la
  cabecera por la IP real del cliente. Es una decisión de despliegue (S-04).
  Una red IPv6 /64 cuenta como un solo cliente, y si la tabla de límites se
  llena se olvida la IP más antigua en vez de bloquear a todos.
- **CORS restringido** al mismo origen, y las escrituras que lanza otra web se
  rechazan con `403`. Los programas que no son un navegador no se ven afectados.
  La app de escritorio solo atiende a `127.0.0.1`, `localhost` y `::1`: así, una
  web que apunte su dominio a tu equipo recibe `421` en vez de tus datos.
- **Correos**: una dirección y solo una. Se rechazan comas, comillas, paréntesis,
  `<>` y espacios, que podían hacer que el correo de una cuenta le llegara a otra
  persona. Las cuentas anteriores con una dirección así siguen entrando, pero no
  se les envía correo.
- **Conexiones**: 256 simultáneas como máximo, y 128 de un mismo cliente (una IP,
  o una red IPv6 /64); las siguientes reciben `503`.
  Las contraseñas se comprueban como mucho de una en una por núcleo (PBKDF2
  ocupa un núcleo entero); quien espera más de 5 s recibe `503` y los
  guardados no pasan por ese tope. Cifras medidas en `docs/ops/produccion.md`.
- **Libros grandes**: leer, comprobar o guardar un libro ocupa mientras tanto unas
  20 veces su tamaño. Los de más de 1 MB (unos 4000 asientos) pasan de uno en uno
  y los demás, de cuatro en cuatro y sin esperar a los grandes; quien no entra en
  30 s recibe `503` con `Retry-After`, y la app lo reintenta. Un mismo cliente
  puede tener a la vez 40 MB de libros en curso.
- **Lo borrado, borrado**: los datos que se eliminan se sobrescriben en el archivo
  de la base de datos (`secure_delete`), así que no pasan a las copias que se
  hagan después. La primera vez que arranca con una base de datos anterior a la
  2.23.0, el servidor la limpia de lo que quedara; para eso necesita libre en el
  disco el doble de lo que ocupa. Si no puede, arranca igual, lo avisa y lo
  intenta la próxima vez.
- **HTTP/1.1 con keep-alive**: los estáticos y el libro van comprimidos con
  gzip y con `ETag` y `304`; `HEAD` responde con las mismas cabeceras y sin
  cuerpo. Los estáticos usan `Cache-Control: no-cache` (revalidan siempre) y la
  API `no-store`. Las cabeceras de una petición tienen que llegar en 20 s y el
  cuerpo, a 1 KB/s como mínimo; tras 15 s sin datos se cierra la conexión. Un
  fallo no controlado responde `500` JSON con `Content-Length` y la cierra. Una
  petición cuya longitud admite dos lecturas (`Transfer-Encoding`,
  `Content-Length` repetido o no numérico, cabeceras mal formadas) se rechaza y
  cierra la conexión, para que su cuerpo no pase por otra petición.
- **CSP estricta** (sin `unsafe-inline`) y service worker con caché acotada:
  la carcasa sigue disponible sin conexión y la API nunca se cachea.
- **Métricas de latencia**: con `NEVERRED_METRICS=1` (o `NEVERRED_LOG_FILE`)
  cada petición deja una línea JSON con método, ruta, estado, milisegundos e
  `user_id`; nunca incluye cuerpos. Los latidos `/api/ping` se omiten.
- **HTTPS**: con `NEVERRED_TLS_CERT` + `NEVERRED_TLS_KEY` el servidor habla TLS; si falta uno de los dos o no existe, no arranca. En producción, sírvelo siempre por HTTPS (directo o tras Caddy; ver `Caddyfile`).
  Tras un proxy, la cookie `Secure` y HSTS necesitan `NEVERRED_TRUST_PROXY=1` y
  que el proxy envíe `X-Forwarded-Proto` (Caddy lo hace).
- Cada guardado en la app se sincroniza con la BD (con copia local por usuario como caché).
- **Sincronización completa**: cada guardado envía `accounts`, `entries`,
  `budgets` y `recurring` completos (con 800 ms de debounce). Es adecuado para
  miles de asientos; con decenas de miles y conexiones lentas conviene una
  sincronización incremental (mejora futura, no incluida).
- **Clave del servidor** (`secret.key`): cifra las claves de Alpha Vantage
  (`market_keys`) y las de la verificación en dos pasos. Vive fuera de la BD, en
  `NEVERRED_SECRET_KEY` (32 caracteres o más) o, si no existe, en el fichero
  `secret.key` (`0600`) junto a la BD, o donde diga `NEVERRED_SECRET_KEY_FILE`,
  que se crea la primera vez que hace falta. Quien tenga solo la BD o una copia de
  seguridad no puede leerlas. **Guarda una copia de `secret.key`**, aparte de las
  copias de la BD. Si se pierde, el libro no se ve afectado, pero cada usuario tiene que
  volver a escribir su clave de Alpha Vantage, y quien use la verificación en dos pasos
  solo entra con un código de recuperación; después se vuelve a activar con **Cambiar de
  móvil**. Si está vacía, recortada o dañada, NeverRed avisa al arrancar y sigue
  funcionando sin las claves de Mercado ni los códigos de la aplicación hasta que la
  restaures o la borres; un servidor público no arranca.
- **Clave de Alpha Vantage de respaldo**: si defines `NEVERRED_ALPHA_VANTAGE_KEY`, el
  servidor la usa como respaldo para los usuarios que no han guardado la suya:
  esa clave es compartida y la cuota diaria (25 peticiones/día) también, así
  que el contador que ve cada usuario incluye el consumo de los demás.
- **Cada usuario tiene su propia contabilidad aislada**: al registrar una cuenta nueva se parte del plan base vacío; al cerrar sesión se borran el estado en memoria y su copia local (si hay cambios sin sincronizar, antes pregunta), y nadie hereda los datos de otro usuario. Si la sesión caduca (401) con cambios aún sin sincronizar, la copia local se conserva para recuperarla tras volver a entrar. Los tickers de Mercado y la clave de Alpha Vantage también son por usuario.
- **Tu cuenta es tuya**: puedes cambiar la contraseña (cierra las demás sesiones), activar la verificación en dos pasos o eliminar tu cuenta y todos tus datos desde el menú con tu nombre, arriba a la derecha. Quien administra la instalación puede ayudarte a entrar, pero en la app no ve tu contabilidad, solo cuánto ocupa.
- **Dos cuentas en el mismo navegador**: la sesión es una para todas las pestañas.
  Si en otra se entra con una cuenta distinta, la primera deja de leer y de guardar
  y lo explica; lo que tuviera sin subir espera a que esa cuenta vuelva a entrar.
- **Demo**: siempre la última en la lista de acceso; crea una cuenta temporal con
  6 meses de movimientos de muestra en el idioma de la app, sin pedir contraseña.

> Sin el servidor en marcha (p. ej. abriendo `index.html` directamente), la pantalla de acceso avisará de que no hay conexión.

## Integridad y migración de datos

Los importes se guardan en **céntimos enteros** dentro de la base de datos
(`schema_version: 2`), mientras que la API y el export/import JSON siguen en
**decimales**: un export de esta versión se puede importar en la 2.8.0. El
formato anterior (decimal) se sigue leyendo sin migrar, pero conviene pasarlo
al nuevo. Detén el servidor antes de migrar y usa las utilidades de este
repositorio. La imagen Docker las lleva; los paquetes de escritorio, no, pero
sirven igual si pasas la ruta de su base de datos en `--db`:

```bash
python3 backend/diagnose_data.py --db backend/neverred.db   # informe, no escribe
python3 backend/migrate_data.py  --db backend/neverred.db   # simulación (dry-run)
python3 backend/migrate_data.py  --db backend/neverred.db --apply
```

- `diagnose_data.py` lista IDs duplicados (cuentas, asientos y recurrentes),
  importes con más de dos decimales, asientos descuadrados con comparación
  exacta y versiones de formato desconocidas. Acepta `--json` para revisar un
  export, `--format json` para el informe en JSON y sale con código 1 si hay
  hallazgos. El endpoint autenticado `GET /api/diagnose` devuelve lo mismo
  para el usuario de la sesión.
- `migrate_data.py` no escribe nada sin `--apply`. Antes de migrar crea una
  copia en `backend/backups/` (o `--backup-dest`) y exige
  `PRAGMA integrity_check` correcto; después migra cada usuario en su propia
  transacción y verifica el resultado. Los IDs duplicados de asientos y
  recurrentes se reparan con sufijos deterministas (`e1-r2`). Los subcéntimos
  y los descuadres se preguntan uno a uno en una terminal interactiva y
  **nunca se redondean solos**; sin terminal, ese usuario queda intacto y se
  informa. Las cuentas duplicadas, los importes ilegibles y los formatos
  desconocidos se listan y no se tocan.
- Para volver atrás, restaura la copia previa: son bases SQLite completas. Un
  blob ya migrado al formato 2 no lo entiende una versión anterior del
  servidor, así que el export JSON (decimal) es la vía para mover datos entre
  versiones.
- El **historial de versiones** de la app no sustituye a una copia de
  seguridad: las copias de `backup.py` son bases SQLite completas y los
  snapshots son blobs por usuario que solo se gestionan desde la app.
  «Borrar todo» los elimina, menos una copia de lo que se borra.

## Qué incluye

- **Navegación**: cuatro pestañas, Inicio, Contabilidad (Diario, Mayor,
  Cuentas e Informes; vuelve a la última que usaste), Presupuestos y
  Herramientas. El menú con tu nombre reúne los primeros pasos, la cuenta (nombre, correo,
  contraseña, verificación en dos pasos, sesiones, telemetría), los datos (exportar,
  importar, historial), aparte y en rojo lo que borra datos, y Salir. Si tu cuenta es
  administradora, también **Administrar cuentas** (2.22.0) y, en la app de escritorio,
  **Copias automáticas** (2.23.0).
- **Idiomas** (2.15.0): español, galego, inglés, portugués, alemán, francés,
  italiano, japonés, chino y ruso, en la app, los textos legales y los correos.
  Por defecto el del navegador; la cuenta recuerda el que elijas. Tus datos no
  se traducen.
- **Asistente de inicio**: eliges la moneda y crea tu asiento de apertura (efectivo + banco − deudas = capital inicial).
- **Primeros pasos** (2.21.0): la primera vez, un recorrido de nueve pasos enseña a usar
  la app con tu propio libro: cuentas y saldos, categorías de gasto, un asiento, el diario,
  el mayor, los informes, los presupuestos, las herramientas y el menú de tu cuenta. Una
  ficha dice qué hacer, señala dónde y oscurece el resto. Se puede saltar cualquier paso o
  dejarlo; si se corta, sigue donde iba, también en otro equipo. Se repite en el menú con
  tu nombre → **Primeros pasos**.
- **Moneda**: una por libro, de una lista de 147. Se puede cambiar en el menú de tu
  cuenta; los importes no se convierten.
- **Libro diario**: asientos con N líneas, validación `Debe = Haber`, edición, borrado, filtros y búsqueda (paginado de 50 en 50).
- **Libro mayor**: movimientos y saldo acumulado por cuenta, con naturaleza deudora/acreedora; abre la cuenta con más movimientos y muestra la evolución del saldo de activos y pasivos.
- **Plan de cuentas**: 5 familias (Activo, Pasivo, Patrimonio, Ingreso, Gasto), crear/editar/archivar (archivar oculta la cuenta pero su saldo sigue contando; los asientos que la usan la conservan al editarlos). Al crear una de activo o de pasivo, o al editar una sin movimientos, se puede poner su **saldo inicial** (2.21.0): se guarda como un asiento de hoy contra «Capital inicial».
- **Informes**: balance general y PyG lado a lado, cascada del mes «del
  ingreso al ahorro», tasa de ahorro de los últimos 12 meses, calendario del
  gasto diario, evolución diaria de activos y pasivos (con gráficas
  plegables) y balance de comprobación (con CSV).
- **Herramientas**: Mercado (gráficas de tickers con tu clave gratuita de
  Alpha Vantage y cuota visible; hasta 20, reordenables arrastrando
  o con ↑/↓),
  simulador de préstamos (capitalización y periodicidad de cuota, carencia,
  comisiones, TAE, amortizaciones parciales y cancelación) y simulador de
  rendimientos (capitalización, frecuencia y momento de las aportaciones,
  subida anual, retiradas, comisión, impuesto e inflación); se recalculan al
  cambiar cualquier dato.
- **Panel**: accesos rápidos (sueldo, gasto, transferencia), que proponen las cuentas de número más pequeño y luego las últimas que usaste en ese navegador, e indicadores con su cambio frente al mes anterior, con los avisos de copia y de presupuesto al lado; gráfico ingresos vs gastos 6 meses con la tasa de ahorro, gasto del mes por categoría, últimos asientos en filas y la ecuación fundamental en vivo junto a la explicación de la doble partida.
- **Presupuestos**: pestaña propia con un límite mensual por cuenta de gasto; avisa al 80 % y al superarlo, y marca en cada barra la parte del mes ya pasada.
- **Recurrentes**: plantillas mensuales (nómina, alquiler) con generación sin duplicados.
- **Importar CSV** del banco como asientos cuadrados: reconoce separador,
  codificación, fechas y columnas (también con cabeceras en los otros nueve
  idiomas), y antes de guardar enseña los totales, las filas que no entiende y los
  posibles duplicados (sin marcar).
- **PWA**: instalable (iconos para Android e iOS, capturas en el manifiesto) y
  utilizable sin conexión con la copia de ese navegador, si entraste con
  **Recuérdame**. Mientras trabajas así busca el servidor cada 20 s, y al
  encontrarlo sube lo que hayas cambiado. Si la red tarda más de 3 s, se abre con
  la carcasa guardada. Una versión nueva se aplica sola solo
  si no hay nada abierto ni sin guardar; si no, avisa para recargar. Instalada,
  pide al navegador que no borre la copia local y, manteniendo pulsado su icono (con el
  botón derecho en un ordenador), ofrece **Nuevo asiento** (2.23.0; no en el iPhone ni en
  el iPad, que no lo permiten).
- **Tus datos**: viven en la base de datos del servidor y se sincronizan con
  una caché local por usuario. Exporta/importa JSON para copia o traslado
  (la app te avisa si llevas más de 30 días sin exportar). Importar muestra un
  resumen, pide confirmación y exige poder guardar antes una copia, así que
  necesita conexión con el servidor. Si el archivo trae números de asiento
  repetidos, el resumen dice cuántos se vuelven a numerar.
- **Dos dispositivos a la vez**: al volver a la app se ve lo que hayas cambiado en el
  otro (2.23.0). Si los dos han cambiado el libro, el aviso dice cuántos asientos hay
  solo en cada copia y cuántos son distintos, y eliges cuál se queda. La otra pasa
  antes al historial.
- **Historial de versiones**: el servidor guarda copias del estado anterior
  (una automática por hora como máximo, otra al importar, otra de la copia que
  descartas en un conflicto y otra antes de restaurar). Desde el
  menú de tu cuenta → Historial puedes descargarlas o restaurarlas con
  confirmación. Se conservan 20 por usuario y 5 MB por usuario; el total del
  servidor se limita a 1 GB (`NEVERRED_SNAPSHOT_TOTAL_MB`). Se comprueba cada
  hora y, si se supera, se quitan las más antiguas de quien más ocupa, nunca la
  última de nadie. «Borrar todo» deja solo una copia de lo borrado.
- **Accesibilidad**: objetivo WCAG 2.1 AAA en los pares de contraste críticos
  (7:1 para texto), foco visible y atrapado en diálogos, enlace de salto,
  pestañas y modales con patrón ARIA, errores anunciados con `aria-invalid`,
  tablas con cabeceras `scope` y alternativa textual a los gráficos. Los
  colores de los gráficos se distinguen con los tipos habituales de daltonismo.

## Capturas

![Acceso](docs/NeverRed-Login.jpeg)
![Inicio](docs/NeverRed-Inicio.jpeg)
![Libro diario](docs/NeverRed-Diario.jpeg)
![Informes](docs/NeverRed-Informes.jpeg)
![Herramientas](docs/NeverRed-Herramientas.jpeg)

## Reglas contables aplicadas

- Todo asiento exige ≥ 2 líneas, importes > 0 y `Σ Debe = Σ Haber`.
- Ninguna línea mezcla debe y haber.
- Los importes admiten como máximo **dos decimales**: la base de datos guarda
  céntimos enteros y el servidor rechaza el resto en lugar de redondearlo.
- El máximo por importe es **9.999.999.999.999,99**.
- Activo y Gasto son de naturaleza **deudora** (suben por el debe); Pasivo, Patrimonio e Ingreso, **acreedora** (suben por el haber).
- Ecuación verificada en vivo: `Activo = Pasivo + Patrimonio + (Ingresos − Gastos)`.

## Accesibilidad

La interfaz se revisa contra **WCAG 2.1 AA/AAA** con comprobaciones estáticas y
manuales:

- **Contraste**: `frontend/tests/contrast.test.mjs` lee las variables de los dos
  temas (`:root` y `:root[data-theme="light"]`) y exige 7:1 en texto y estados,
  4,5:1 en el texto de ejemplo de las casillas, y 3:1 en el recuadro del foco, el
  borde de las casillas y lo que marca lo elegido. Con el contraste alto de Windows
  (`forced-colors`), que ninguna barra ni muestra de color desaparezca.
- **Tema**: sigue al del sistema; el botón del sol o la luna (cabecera, acceso
  y páginas legales) cambia al otro y lo recuerda en ese navegador. Volver a
  elegir el del sistema deja de fijarlo (`lib/theme.js`).
- **Teclado y foco**: las pestañas siguen el patrón ARIA, los diálogos atrapan
  `Tab`, `Escape` los cierra, el foco vuelve al disparador y el contenido de
  fondo queda `inert` mientras hay un diálogo o el acceso abierto. En los primeros pasos
  solo se puede usar lo señalado y la ficha, y `Escape` los deja. Hay enlace «Saltar al
  contenido».
- **Formularios**: etiquetas asociadas, errores con `role="alert"`,
  `aria-describedby` y `aria-invalid` en los campos afectados.
- **Gráficos**: los SVG tienen nombre accesible; los canvas son decorativos
  (`aria-hidden`) y sus datos equivalentes están en tablas o resúmenes.
- **Movimiento**: `prefers-reduced-motion` desactiva animaciones y transiciones.
- **Sin color exclusivo**: los estados llevan texto o símbolo además del color.

VoiceOver en macOS se revisó a mano el 2026-12-24, sin problemas. No se ha probado con
**NVDA** (Windows), VoiceOver en iPhone ni TalkBack: lo que leen (nombres, estados y avisos)
solo se comprueba de forma automática. Lo revisado en cada navegador está en
[`docs/ops/navegadores.md`](docs/ops/navegadores.md). Las exclusiones AAA no aplicables
(lengua de signos, alternativa sin CSS) se documentan en el informe de auditoría.

## Estructura

```
index.html                — vistas + modales + acceso + registro del SW
styles.css                — tema oscuro/claro, responsive
js/main.mjs               — punto de entrada ESM (carga app.js)
app.js                    — composición: contexto compartido, cableado y arranque
js/core/                  — estado, API, sincronización, telemetría y formatos
js/views/                 — inicio, diario, mayor, cuentas y presupuestos, informes y herramientas
js/data/                  — CSV, historial, copias de seguridad (también las automáticas) y bienvenida
js/ui/                    — modales y foco, navegación, gráficos, sesiones, contraseña y correo, verificación en dos pasos, código QR, administración de cuentas y primeros pasos
js/auth.mjs               — acceso, usuarios conocidos y ciclo de sesión
js/i18n/                  — idiomas: t()/tn(), traducción del HTML y una tabla JSON por idioma
lib/contabilidad.js       — lógica contable pura (navegador y tests node)
lib/served.js             — marca la carcasa servida por HTTP (aviso de file://)
lib/theme.js              — tema claro u oscuro: el del sistema o el elegido
icon.svg                  — icono pixelado estilo panel de bolsa
manifest.webmanifest, sw.js — PWA instalable con carcasa offline
backend/server.py         — arranque, conexiones, sesión y tabla de rutas (solo stdlib)
backend/routes_*.py       — rutas de cuenta, verificación en dos pasos, administración, datos e historial, mercado y telemetría
backend/ratelimit.py      — límites de intentos por IP, por cuenta y del latido
backend/auditlog.py       — registro de auditoría
backend/accounts.py       — limpieza de cuentas temporales e inactivas y del historial, y reglas de los administradores
backend/secretbox.py      — cifrado de las claves de Alpha Vantage y de la verificación guardadas en la BD
backend/twofactor.py      — verificación en dos pasos: códigos TOTP y de recuperación
backend/mail.py           — correos de la cuenta (recuperación, confirmación, inactividad, avisos de seguridad)
backend/mail_i18n.py      — textos de esos correos en cada idioma
backend/demo.py           — usuario y datos de la demo de la pantalla de acceso
backend/healthcheck.py    — comprobación de salud de la imagen Docker
backend/config.py         — rutas, versión y configuración compartida
backend/schema.py         — conexión SQLite, esquema y migraciones
backend/auth.py           — contraseñas y usuarios públicos
backend/validation.py     — validación y reparación de los datos contables
backend/market.py         — proxy Alpha Vantage y caché por símbolo
backend/static.py         — lista blanca, ETag/gzip y estáticos
backend/telemetry*.py     — telemetría: guardado local, envío firmado y catálogo de eventos
backend/backup.py         — copias de la BD con retención y las automáticas de la app de escritorio
backend/money.py          — importes exactos (céntimos) y formato de datos
backend/integrity.py      — diagnóstico compartido (duplicados, descuadres…)
backend/diagnose_data.py  — CLI de diagnóstico de solo lectura
backend/migrate_data.py   — migración explícita al formato 2 (céntimos)
backend/seed_demo.py      — usuario de pruebas con 6 meses de movimientos (desarrollo)
backend/tests/            — suites unittest (server, market, telemetry, integración…)
backend/neverred.db       — base de datos (se crea al arrancar; no se versiona)
frontend/tests/           — tests node ESM de la lógica pura, carcasa, SW y accesibilidad
packaging/macos/          — Launcher.sh + build.sh (.app + .dmg sin dependencias)
packaging/windows/        — launcher.py + update_run.py + build.ps1 + installer.iss (Inno Setup)
packaging/update-common.sh — firma, descarga y versiones comunes a macOS/Linux
packaging/i18n/           — textos de los lanzadores y del actualizador, uno por idioma
packaging/e2e_update.py   — instalar y actualizar de verdad (solo en el CI)
Dockerfile, compose.yaml, Caddyfile — despliegue
.github/workflows/        — CI (pruebas, e2e, Docker y paquetes) y release, que llama a packaging-macos/-linux/-windows (tags v*)
.github/dependabot.yml    — avisos mensuales de versiones nuevas de lo que va fijado
docs/                     — capturas y notas de operación redactadas (la web se mantiene en la rama `docs`)
```

## API

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/register` | `{name, email, password}` (y `lang` opcional desde la 2.15.0) → `201 {token, user}` (409 si el correo existe). Con `NEVERRED_VERIFY_EMAIL=1` solo cuentan `{email, lang}` y la respuesta es siempre `202 {pending: true}`, sin sesión: el enlace llega por correo |
| POST | `/api/terms` | `{version}` acepta las condiciones vigentes; se piden cuando `user.terms_required` trae su versión (409 si ya no es la vigente) |
| POST | `/api/verify` | `{token}` del enlace de confirmación → `200 {pending: true, email}`, sin cambiar nada. Con `{token, name, password, terms}` (y `lang` opcional) crea la cuenta con esos datos → `200 {token, user}` y abre sesión. `terms` es la versión de `/api/health`. 400 con `code: "link"` si el enlace no vale y con `code: "terms"` si faltan las condiciones |
| POST | `/api/login` | `{email, password}` → `200 {token, user}` (401 si falla; 403 con `code: "unverified"` en una cuenta sin confirmar anterior a la 2.16.0, y se reenvía el enlace; 403 con `code: "suspended"` si está suspendida, 2.23.0). Con SMTP pone la cookie `nr_device`: un programa que no la guarde es cada vez un navegador nuevo y su dueño recibe el aviso, como mucho 5 al día. Con la verificación en dos pasos, `401` con `code: "second_factor"` y un `ticket` de 5 minutos: aún no hay sesión |
| POST | `/api/login/code` | `{ticket, code}` (2.20.0) → `200 {token, user}`. `code` es el de la aplicación o uno de recuperación; con este, la respuesta trae `recovery_left`, los que quedan. `403` con `code: "ticket"` si el permiso ha caducado |
| POST | `/api/logout` | Invalida el token (cabecera `Authorization: Bearer …`) |
| POST | `/api/password` | `{current, new, code}` cambia la contraseña, cierra las demás sesiones y anula los enlaces de recuperación pendientes (esto último, 2.23.0) |
| POST | `/api/email` | `{current, code, email}` cambia el correo de la cuenta (2.23.0). Con SMTP no cambia nada todavía → `202 {ticket}`, y llega un código de 6 cifras a la dirección nueva (si es de otra cuenta, le llega a ella un aviso); `429` tras 5 en un día. Sin SMTP, `200 {user}` (409 si es de otra cuenta) |
| POST | `/api/email/confirm` | `{ticket, code}` termina el cambio → `200 {user}`. `403` con `code: "mail_code"` si no es el código y con `code: "ticket"` si ha pasado más de una hora |
| GET | `/api/second-factor` | Verificación en dos pasos (2.20.0) → `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}` (y `code` si ya está activada, para cambiar de móvil) → `200 {secret, ticket}`: la clave para la aplicación, en base32, y un permiso de 30 minutos. No cambia nada todavía |
| POST | `/api/second-factor/enable` | `{ticket, code}` la activa con el primer código de la aplicación → `200 {user, recovery_codes}`. Cierra las demás sesiones. Los códigos de recuperación no se vuelven a enseñar |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`: diez nuevos; los anteriores dejan de valer |
| POST | `/api/second-factor/disable` | `{current, code}` la quita (`403` en un servidor público) |
| POST | `/api/second-factor/later` | No volver a ofrecerla al entrar |
| POST | `/api/reset-request` | `{email}` envía enlace de recuperación (1 h, sin filtrar usuarios); a una cuenta sin confirmar, el enlace para crearla |
| POST | `/api/reset-confirm` | `{token, new}` completa la recuperación |
| POST | `/api/demo` | Crea una demo temporal propia (`user.demo: true`) y abre sesión; se borra a las 4 h. `{lang}`, opcional (2.18.0), es el idioma de sus datos. `503` si hay demasiadas a la vez |
| DELETE | `/api/account` | `{current, code}` elimina el usuario y todos sus datos. `409` si es la única cuenta administradora y hay otras (2.22.0) |
| GET | `/api/me` | Usuario de la sesión actual + `last_export` (última copia). `user.remember` es `false` si se entró sin «Recuérdame»; `user.tour` (2.21.0) es el paso de los primeros pasos: `0` sin empezar, `-1` terminado o dejado; `user.admin` (2.22.0) es `true` si la cuenta es administradora y no aparece si no lo es (los tres, también en las respuestas que abren sesión) |
| PUT | `/api/me` | `{name}` cambia el nombre de la cuenta; `{lang}` (2.15.0), el idioma de la app y de los correos (`es`, `gl`, `en`, `pt`, `de`, `fr`, `it`, `ja`, `zh` o `ru`; 400 con otro); `{tour}` (2.21.0), el paso de los primeros pasos, un entero de -1 a 99 |
| POST | `/api/export-log` | Marca una exportación manual (para el aviso de copia) |
| GET | `/api/sessions` | Sesiones propias (sin exponer tokens). `device` (2.18.0) es su navegador y su sistema, por ejemplo `Firefox · Windows`, o `""` si no se sabe |
| POST | `/api/sessions/rotate` | Cierra todas las sesiones salvo la actual |
| GET | `/api/data` | Datos contables del usuario (importes en decimal) → `200 {data, etag}`, comprimido con gzip si se acepta. `etag` es la versión, igual que en la cabecera `ETag`; úsala del cuerpo si hay un proxy que comprime, porque cambia la cabecera. Con `If-None-Match`, `304` si no ha cambiado. Si lo guardado está dañado, `500` con `code: "data_unreadable"` |
| PUT | `/api/data` | Guarda `{accounts, entries, seq, currency, budgets, recurring}` (validado; máx. 2 decimales y 9999999999999.99 por importe, sin exponentes). Con `If-Match`, `409` si otro dispositivo ha guardado o borrado los datos entretanto. `413` con `code: "quota"` si supera `NEVERRED_USER_MAX_BYTES` y hace crecer el libro |
| DELETE | `/api/data` | `{current, code}` borra todos tus datos contables y tu historial de versiones, menos una copia de lo borrado |
| GET | `/api/data/snapshots` | Metadatos del historial (fecha, motivo, tamaño; sin el blob) |
| POST | `/api/data/snapshots` | `{reason}` copia explícita del estado actual antes de importar (`"import"`) o de sobrescribirlo al resolver un conflicto (`"conflict"`). Con `data` (el mismo formato que en `PUT /api/data`) guarda esos datos en vez de los del servidor; `413` con `code: "quota"` si no caben. Un cuerpo ilegible o de más de 10 MB es un `400` y no copia nada (2.23.0) |
| POST | `/api/data/snapshots/<id>/restore` | `{code}` restaura esa versión; exige `If-Match` con el ETag vigente y guarda antes la actual |
| GET | `/api/data/snapshots/<id>/download` | Descarga esa versión en el mismo JSON decimal que el export |
| GET | `/api/diagnose` | Diagnóstico de integridad de tus datos (solo lectura) |
| GET | `/api/admin/accounts?after=<id>` | Cuentas de la instalación (2.22.0), de la más antigua a la más nueva y de 20 en 20 → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`. `next` es el `after` de la página siguiente, o `null`; `book_max`, la cuota (`0` = sin cuota); `suspended`, desde cuándo lo está (`0` = no lo está). No salen las demos ni los registros sin confirmar |
| POST | `/api/admin/accounts` | `{q, after}` (2.23.0): lo mismo, solo las que tienen `q` en el nombre o en el correo, sin distinguir mayúsculas ni tildes |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` da (`true`) o quita (`false`) el rol. `409` si es la primera cuenta o la única administradora |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` crea un enlace de un solo uso para elegir contraseña → `200 {sent: true}` si se ha enviado por correo (`502` si falla) o `200 {link, expires_at}` si el servidor no tiene correo |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` quita a esa cuenta la verificación en dos pasos (`409` si no la usa) |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}` (2.23.0) suspende la cuenta (`true`) o la reactiva (`false`). `409` si es administradora |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}` (2.23.0) elimina la cuenta y todos sus datos. `409` si es administradora |
| GET | `/api/market/status` | ¿Hay clave propia? + nº de tickers + cuota diaria restante |
| POST | `/api/market/key` | `{key}` guarda tu clave personal de Alpha Vantage (solo servidor) |
| DELETE | `/api/market/key` | Olvida tu clave de Alpha Vantage |
| GET | `/api/market/tickers` | Tus tickers con último cierre y tendencia (de caché, sin gastar cuota) |
| POST | `/api/market/tickers` | `{symbol}` añade un ticker (valida y descarga su serie) |
| PUT | `/api/market/order` | `{order}` guarda tu orden personalizado de tickers (lista de tus símbolos) |
| DELETE | `/api/market/tickers?symbol=X` | Quita un ticker (la serie en caché se conserva) |
| GET | `/api/market/history?symbol=X` | Serie diaria de cierre (~100 sesiones; sin ajustar, la ajustada es premium) + mín/máx/variación + dividendos/splits (`&refresh=1` fuerza descarga) |
| POST | `/api/ping` | `{tab, hidden, closing}` latido de pestaña para el autoapagado (sin auth). `hidden` y `closing` son opcionales: `true` si está oculta o se está cerrando. Responde `{ok, quit_when_idle}`; con `false`, la app no envía más |
| GET | `/api/health` | Salud del servicio → `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}` (usado por Docker; `mail` dice si hay SMTP y `terms` es la versión de las condiciones que exige el registro, o `0`). En la app de escritorio añade `updates`: si busca actualizaciones al abrirse. `disk` es `"low"` con menos de 500 MB libres junto a la BD; en el servicio público (`NEVERRED_VERIFY_EMAIL=1`) responde entonces `503` con `ok: false`. Con `NEVERRED_BACKUP_DIR` añade `backup`: `"ok"`, `"failed"` o `"pending"` (aún sin hacer), según la última copia. En la app de escritorio también (2.23.0), con `"off"` si están apagadas, y con `copies: true` |
| POST | `/api/telemetry` | Telemetría opt-in (solo conteos; 403 sin consentimiento; 429 con más de 2000 eventos por cuenta y día o 600 lotes por IP cada 10 min) |
| GET | `/api/telemetry-consent` | Estado de la opción de telemetría |
| PUT | `/api/telemetry-consent` | Activa o desactiva (desactivar borra lo acumulado) |
| GET | `/api/telemetry-summary` | Tus eventos de los últimos 30 días guardados en este servidor → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | Estado de los envíos al receptor: si hay destino, el último correcto, los fallos y el próximo intento |
| POST | `/api/telemetry-forward` | Envía ahora lo pendiente → `200 {configured, pending, sent}` (403 en la demo; 429 si se ha enviado hace menos de un minuto) |
| PUT | `/api/updates` | `{enabled}` (2.18.0): si la app de escritorio busca actualizaciones al abrirse. Vale para toda la instalación y, desde la 2.23.0, solo para cuentas administradoras. `404` fuera del escritorio |
| GET | `/api/backups` | Copias automáticas de la app de escritorio (2.23.0) → `200 {enabled, folder, path, last, problem}`: la carpeta elegida (`""` = la de los datos), dónde se guardan, la fecha de la última (`0` = ninguna) y qué falla (`""`, `"missing"` si no aparece la carpeta o `"failed"`). Solo administradoras. `404` fuera del escritorio o con `NEVERRED_BACKUP_DIR` |
| PUT | `/api/backups` | `{enabled, folder, current, code}`: guarda el ajuste y responde lo mismo. Hace antes la copia que toque: si no puede, no cambia nada y responde `400` con `code: "folder"` |

Una petición puede llevar `X-NeverRed-User` con el `id` de la cuenta cuyos datos
tiene el cliente (2.18.0; la app lo envía siempre). Si la sesión es de otra cuenta,
la respuesta es `401`, y `POST /api/logout` no cierra esa sesión. Sin la cabecera
todo funciona como antes.

`code`, junto a `current`, solo hace falta si la cuenta usa la verificación en dos pasos
(2.20.0): es un código de la aplicación o uno de recuperación. Si falta, no vale o ya se ha
usado, la respuesta es `403` (`429` tras demasiados fallos) con `code: "second_factor"`; si
lo que falla es la contraseña, `403` sin `code`. En un servidor público, una sesión sin la
verificación activada solo sirve para activarla, aceptar las condiciones, cambiar el nombre
o el idioma y eliminar la cuenta: lo demás responde `403` con
`code: "second_factor_required"`.

Las rutas de `/api/admin/`, `/api/updates` y `/api/backups` son solo para cuentas
administradoras: a las demás les responden `403` con `code: "admin"`. En ellas, `current` y
`code` son los de quien administra.

### Carcasa, caché y versiones

El identificador de carcasa `SHELL` (`backend/config.py`) es independiente de la
versión de release. Debe coincidir con `NEVERRED_BUILD` (`app.js`), con
`styles.css?v=` (`index.html`, `privacidad.html` y `condiciones.html`) y con
`CACHE` (`sw.js`, `neverred-<SHELL>`): `/api/health` lo publica como `build` y el
frontal comprueba al arrancar que la carcasa cargada es la misma que sirve el
servidor (si no, limpia service worker y cachés y recarga). Sube los cuatro al
cambiar cualquier asset de la carcasa, aunque no cambie la versión.
`frontend/tests/shell.test.mjs` falla si alguno diverge.

## Despliegue

### Opción A — Docker (recomendada)

```bash
docker build -t neverred .
docker run -d --name neverred -p 127.0.0.1:8000:8000 -v neverred-data:/data --restart unless-stopped neverred
```

O con Compose (incluido `compose.yaml`):

```bash
docker compose up -d --build
```

- La BD vive en el volumen (`/data/neverred.db` vía `NEVERRED_DB`) y sobrevive a rebuilds.
- ⚠️ El ejemplo publica el puerto solo en localhost. **Déjalo así también para
  abrirlo a Internet**, con Caddy delante en el mismo equipo (ver `Caddyfile`) y
  `-e NEVERRED_TRUST_PROXY=1`. Si lo publicas en todas las interfaces, se podrá
  entrar sin cifrar y sin pasar por Caddy (ni por `ufw`: los puertos que abre
  Docker no pasan por él), y quien entre por ahí podrá inventarse su IP para
  saltarse los límites de intentos. Solo tiene sentido si es NeverRed quien
  habla TLS (`NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`), y entonces **sin**
  `NEVERRED_TRUST_PROXY`.
- Variables: `HOST` (por defecto `0.0.0.0` en Docker), `PORT`, `NEVERRED_DB`.
- La imagen usa `python:3.12-slim`, usuario no-root y un healthcheck contra
  `/api/health` que respeta el `PORT` y el TLS configurados. Desde la 2.19.0, la
  publicada vale para `amd64` y `arm64` (Raspberry Pi y servidores ARM, con un
  sistema de 64 bits).
- Compose arranca el contenedor sin permisos de más: solo puede escribir en `/data`
  y `/tmp`, no tiene ningún privilegio del sistema y ocupa como mucho 512 MB de
  memoria (`mem_limit`: súbelo si lo usa mucha gente). Con `docker run`, lo mismo se
  consigue con `--read-only --tmpfs /tmp --cap-drop ALL --security-opt
  no-new-privileges --memory 512m --pids-limit 512`.
- Copia de seguridad desde el host (cron): `backup.py` la crea dentro del
  volumen, junto a la BD, así que hay que sacarla de ahí para que sobreviva a
  la pérdida del volumen. Con `docker run`:
  ```bash
  0 3 * * * docker exec neverred python3 backend/backup.py --db /data/neverred.db --dest /data/backups && docker cp neverred:/data/backups/. /ruta/de/copias/
  ```
  También puedes dejar que el propio servidor la haga cada día con
  `NEVERRED_BACKUP_DIR`, apuntando a un segundo volumen o a una carpeta del
  host (`-v /ruta/de/copias:/backups -e NEVERRED_BACKUP_DIR=/backups`).
  Con Compose el contenedor no se llama `neverred`: usa
  `docker compose exec neverred python3 backend/backup.py …` y
  `docker compose cp neverred:/data/backups/. /ruta/de/copias/` desde la
  carpeta del proyecto. Para comprobar una copia sin modificarla:
  `python3 backend/backup.py --verify <copia>.db` (integridad y que cada
  libro se lea; sale con error si no vale).

<details><summary>Más variables de configuración (todas opcionales)</summary>

| Variable | Por defecto | Para qué sirve |
|---|---|---|
| `NEVERRED_SMTP_PORT`, `NEVERRED_SMTP_USER`, `NEVERRED_SMTP_PASS`, `NEVERRED_SMTP_FROM` | `587`, —, —, `neverred@localhost` | Correos de la cuenta, junto con `NEVERRED_SMTP_HOST`. Con el puerto `465`, cifrado desde el principio (2.23.0) |
| `NEVERRED_RESET_TTL` | `3600` | Segundos que valen el enlace de recuperación y el código para cambiar el correo |
| `NEVERRED_SECRET_KEY` | — | Clave para cifrar en la BD las claves de Alpha Vantage y las de la verificación en dos pasos (32 caracteres o más). Sin ella se usa el fichero de `NEVERRED_SECRET_KEY_FILE` |
| `NEVERRED_SECRET_KEY_FILE` | `secret.key` junto a la BD | Fichero de esa clave (se crea con `0600` si no existe; su carpeta debe existir). Úsalo para guardarla fuera del repositorio o del volumen de las copias |
| `NEVERRED_2FA_OFF` | — | Correo de la cuenta a la que se quita la verificación en dos pasos al arrancar ([cuándo usarla](#entrar-sin-el-móvil-ni-los-códigos)). Quítala después |
| `NEVERRED_ADMIN` | — | Correo de la cuenta que se hace administradora al arrancar, si la primera de la instalación no es la tuya ([administrar cuentas](#administrar-cuentas)). Quítala después |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT` | — | Quién presta el servicio, para `privacidad.html` y `condiciones.html`: nombre o razón social, NIF, dirección y contacto (2.23.0). La dirección web sale de `NEVERRED_APP_URL` |
| `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL` | — | Proveedor y país del alojamiento y del envío de correos, para `privacidad.html` |
| `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | Días que se guardan el registro de visitas del proxy (`0` si no lo hay) y las copias de seguridad, para `privacidad.html` |
| `NEVERRED_BACKUP_DIR` | — | Carpeta donde el servidor hace una copia de la BD al día y conserva las 14 últimas. Mejor fuera del volumen o el disco de la BD. En la app de escritorio, manda sobre el ajuste de **Copias automáticas** |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | MB que puede ocupar el historial de versiones de todo el servidor (`0` = sin tope). Aparte, cada usuario conserva 20 versiones y 5 MB |
| `NEVERRED_RATE_WINDOW` | `600` | Segundos de la ventana de `NEVERRED_RATE_MAX` |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | Cuentas nuevas por IP y día con `NEVERRED_VERIFY_EMAIL=1` (`0` = sin tope) |
| `NEVERRED_RATE_MAX_KEYS` | `10000` | Direcciones que se recuerdan a la vez |
| `NEVERRED_PING_MAX` | `240` | Latidos por minuto y dirección |
| `NEVERRED_AUDIT_MAX` | `5000` | Filas del registro de actividad, sin contar los cambios de seguridad, que solo se borran a los 90 días |
| `NEVERRED_MAX_TABS` | `64` | Pestañas que vigila el autoapagado |
| `NEVERRED_FORWARD_EVERY` | `900` | Segundos entre envíos de telemetría |
| `NEVERRED_NO_BROWSER` | `0` | `1`: el AppImage no abre el navegador ni muestra avisos |
| `NEVERRED_NO_UPDATE` | `0` | `1`: la app de escritorio no busca actualizaciones y oculta ese ajuste |

`NEVERRED_FAST_HASH`, `NEVERRED_PARENT_PID`, `NEVERRED_DESKTOP_DIR`, `NEVERRED_APPDATA_ROOT`,
`NEVERRED_VERSION` y `NEVERRED_DIALOG_TIMEOUT_MS` son internas: las usan las
pruebas y los lanzadores.

</details>

### Opción B — Servidor/VPS clásico

```bash
python3 backend/server.py --host 127.0.0.1 --port 8000
```

El servidor escucha en localhost; el acceso externo debe ir por un proxy con TLS
(Caddy, con ejemplo listo en `Caddyfile`) delante de `127.0.0.1:8000`. Para
producción, sirve siempre por **HTTPS**: tras Caddy o con TLS directo usando
`NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`, y supervísalo
con systemd o similar. Tras Caddy, exporta `NEVERRED_TRUST_PROXY=1` para que
el rate-limit vea la IP real de cada cliente y la cookie de sesión lleve `Secure`.
Copias de seguridad:

```bash
python3 backend/backup.py              # backend/backups/, conserva las 14 últimas
```

o por cron cada noche (ver cabecera del script). La app también permite
Exportar JSON manual. Tests:

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # backend (solo stdlib)
node --test frontend/tests/*.test.mjs                              # frontal (sin dependencias)
python3 packaging/windows/selftest.py                              # paquete de Windows
node e2e/e2e.mjs                                                   # recorrido en Chrome (ver e2e/README.md)
```

Todas usan bases de datos temporales y servidores locales.

## Releases (automáticas con GitHub Actions)

Publicar un tag `v*` comprueba que sea la versión de la app, ejecuta todas las pruebas y,
solo si pasan, crea una Release **en borrador** con las notas, le adjunta el `.dmg` (Intel
y ARM), el `.AppImage`, el instalador y los zips de Windows, y sube la imagen Docker para
`amd64` y `arm64` (→ `ghcr.io/emilio-devesa/neverred:X.Y.Z`, sin la «v»). El borrador se
publica a mano después de firmar los paquetes, y entonces `X.Y` y `latest` pasan a ser la
imagen nueva ([`docs/ops/releases.md`](docs/ops/releases.md)):

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Antes del tag: deja el árbol limpio (`git status`) y actualiza este README si
hay cambios visibles. La versión de release (`VERSION` en `backend/config.py`)
y el identificador de carcasa (`SHELL` en `backend/config.py`) son distintos:
`SHELL` debe coincidir con `NEVERRED_BUILD` en `app.js` y con
`styles.css?v=` en `index.html` (ver [Carcasa, caché y versiones](#carcasa-caché-y-versiones)).
Si cambia la carcasa o el service worker, sube también `CACHE` en `sw.js`.

### Telemetría de uso (beta, opcional)

La app puede ayudar a mejorar registrando **qué funciones se usan**. Está
**apagada por defecto**: en el primer arranque se pregunta una sola vez
(Sí / Ahora no).

**Qué se recopila:** cuántas veces se usa cada función (abrir una vista, crear
un asiento, importar un CSV, usar un simulador…), agrupado por día y hora, la
versión de la app, el sistema operativo y el recuento de envíos y fallos.
Desde la 2.13.0, también, siempre como recuentos:

- los errores al guardar o importar, solo su tipo (red, servidor, rechazo);
- lo que tardan la carga y el guardado, en tramos (por ejemplo, menos de 1 s);
- la primera vez que una cuenta crea una cuenta contable, un asiento o una
  copia, o completa la bienvenida;
- el modo de instalación (escritorio, Docker, servidor, aplicación web
  instalada) y la versión principal del sistema (por ejemplo, macOS 15);
- cuántas cuentas abren la app cada día en la instalación;
- el tamaño aproximado del libro: hasta 100, hasta 1000 o más asientos.

Desde la 2.15.0, además, el idioma de la interfaz (como mucho una vez al día
por cuenta) y el país aproximado, que el relay del receptor deduce de la
dirección IP de cada envío sin guardarla ni registrarla. En una instalación de
servidor o Docker ese país es el del servidor, no el de quien la usa.

Nunca importes, textos, nombres, correos, mensajes de error ni ningún otro
dato contable. Quien había aceptado con la 2.14.3 o antes vuelve a ver la
pregunta: hasta que responda, no se registra nada.

**A quién se envía:** los datos se guardan primero en tu propio servidor, con
purga automática a los 90 días. Si la instalación tiene un receptor
configurado, los conteos **salen de tu equipo** hacia él. Los paquetes
oficiales traen el de quien mantiene NeverRed; puedes verlo y cambiarlo en
`telemetry.conf`, o quitarlo dejando la línea vacía
(`NEVERRED_TELEMETRY_SINK=`): si borras o comentas la línea, vuelve el del
paquete. Sin receptor no sale nada.

**Con qué identificador:** los envíos llevan un identificador aleatorio y fijo
de la instalación (`install.id`) y, salvo con token compartido, van firmados con
una clave propia de ella. Son datos **seudónimos, no anónimos**: no dicen quién eres, pero
permiten reconocer los envíos de una misma instalación. Se crean cuando alguien da su
consentimiento y hay un receptor; hasta entonces no se contacta con él.

**Cómo cambiarlo:** en cualquier momento, menú de tu cuenta → **Telemetría**. Al
desactivarla se borra lo que hubiera en tu servidor y, si nadie más la tiene
activada en la instalación, cesan los envíos; también se borra al eliminar la
cuenta. Lo ya enviado **no** se borra del receptor.

La configuración del envío y el procedimiento de release están en
[`docs/ops/telemetry.md`](docs/ops/telemetry.md) y
[`docs/ops/releases.md`](docs/ops/releases.md) (copias redactadas, sin
secretos). Para abrir NeverRed al público en un servidor propio, sigue
[`docs/ops/produccion.md`](docs/ops/produccion.md); las comprobaciones en navegadores y
dispositivos están en [`docs/ops/navegadores.md`](docs/ops/navegadores.md). Para avisar de un
fallo de seguridad sin hacerlo público, sigue [`SECURITY.md`](SECURITY.md). El receptor (monitor y relay) se desarrolla aparte, en la rama
[`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor).

## Licencia

NeverRed es software libre, con la [GPL 3.0 o posterior](LICENSE): puedes usarlo, copiarlo y
cambiarlo, y quien reciba de ti una versión tiene que tener su código y los mismos permisos.
No tiene garantía. En [`AVISOS.md`](AVISOS.md) están el aviso completo, un permiso adicional
para los programas de Windows y las licencias de lo que es de otros.
