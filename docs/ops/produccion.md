# Servicio público — operación (copia redactada)

> Guía para abrir NeverRed al público en un servidor propio (Linux con Docker y
> Caddy). No contiene hostnames, direcciones ni credenciales reales: los
> valores entre `<…>` son ejemplos que hay que sustituir fuera del repositorio.

## 1. Antes de abrir

- [ ] Textos legales: poner los datos de quien presta el servicio en
      `NEVERRED_LEGAL_*` (sección 2), abrir `privacidad.html` y `condiciones.html` y
      comprobar que no queda nada entre corchetes, y hacer que los revise un
      profesional. Si cambia algo esencial más adelante, subir `TERMS_VERSION`
      en `backend/config.py`.
- [ ] Disco del servidor **cifrado**: la contabilidad se guarda sin cifrado de
      extremo a extremo, como avisa `privacidad.html`, y quien se llevara el disco
      podría leerla.
- [ ] Dominio con TLS en Caddy (`Caddyfile`) y NeverRed escuchando solo en
      `127.0.0.1`.
- [ ] Correo con SPF, DKIM y DMARC (sección 3).
- [ ] Copias fuera del servidor y un simulacro de restauración hecho
      (sección 4).
- [ ] Vigilancia de `/api/health` (sección 5).
- [ ] Contacto de soporte y abusos publicado en las páginas legales, y el
      procedimiento de incidentes (sección 7) a mano.
- [ ] **Tu cuenta, la primera.** La primera que se confirma es la administradora y no se
      le puede quitar el rol: créala antes de dar la dirección a nadie.

## 2. Configuración

Variables del contenedor para el servicio público (en un fichero `.env`
fuera del repositorio, nunca en `compose.yaml`):

```sh
NEVERRED_VERIFY_EMAIL=1          # confirmar el correo; exige también las condiciones y la verificación en dos pasos
NEVERRED_APP_URL=https://<dominio>
NEVERRED_TRUST_PROXY=1           # Caddy delante: IP real para los límites y cookie Secure
NEVERRED_SMTP_HOST=<smtp>
NEVERRED_SMTP_PORT=587
NEVERRED_SMTP_USER=<usuario>
NEVERRED_SMTP_PASS=<contraseña>
NEVERRED_SMTP_FROM=<remitente@dominio>
NEVERRED_INACTIVE_DAYS=730       # 24 meses, como dice privacidad.html
NEVERRED_SECRET_KEY_FILE=/claves/secret.key   # fuera del volumen de datos
NEVERRED_BACKUP_DIR=/copias      # copia diaria local (14); además, la externa
NEVERRED_USER_MAX_BYTES=5242880  # 5 MB por libro (por defecto con VERIFY_EMAIL)
NEVERRED_REGISTER_PER_IP_DAY=5   # cuentas nuevas por IP y día (0 = sin tope)
NEVERRED_SNAPSHOT_TOTAL_MB=1024  # historial de versiones de todo el servidor
# Lo que dicen privacidad.html y condiciones.html de quien presta el servicio
NEVERRED_LEGAL_NAME=<nombre o razón social>
NEVERRED_LEGAL_ID=<NIF>
NEVERRED_LEGAL_ADDRESS=<dirección postal>
NEVERRED_LEGAL_CONTACT=<correo de contacto>
NEVERRED_LEGAL_HOSTING=<proveedor del servidor, país>
NEVERRED_LEGAL_MAIL=<proveedor del correo, país>
NEVERRED_LEGAL_IP_DAYS=0         # días que Caddy guarda las visitas; 0 si no las registra
NEVERRED_LEGAL_BACKUP_DAYS=14    # días que se guardan las copias, contando las de fuera
```

`/claves` y `/copias` son carpetas aparte de `/data`. El contenedor solo puede
escribir en `/data`, en `/tmp` y en los volúmenes que se le añadan, así que van en
un `compose.override.yaml` junto al `compose.yaml`; Compose lo lee solo:

```yaml
services:
  neverred:
    env_file: <ruta del .env>
    volumes:
      - <carpeta de claves>:/claves
      - <carpeta de copias>:/copias
    mem_limit: 1g   # ver «Capacidad»
```

Las dos carpetas tienen que ser del usuario 1000, el del contenedor:
`sudo install -d -o 1000 -g 1000 -m 700 <carpeta>`.

- Publica el contenedor solo en `127.0.0.1:8000`, como hace `compose.yaml`. Con
  `NEVERRED_TRUST_PROXY=1`, quien llegue al puerto sin pasar por Caddy puede
  inventarse su IP y saltarse los límites; y los puertos que abre Docker no pasan
  por `ufw`. Compruébalo desde otro equipo: `curl http://<dominio>:8000` no debe
  responder.
- `NEVERRED_REGISTER_PER_IP_DAY`: súbelo si muchos usuarios salen por la misma IP
  (una oficina, una universidad, una red móvil). Una red IPv6 /64 cuenta como una.
- `NEVERRED_SNAPSHOT_TOTAL_MB`: cada usuario puede llegar a 5 MB de historial, así
  que con 1 GB caben enteros los de unos 200 que lo llenen. Por encima, cada hora
  se quitan las versiones más antiguas de quien más ocupa; todos conservan al
  menos la última. Súbelo según crezca el servicio y el disco.
- Sin `NEVERRED_SMTP_HOST` o `NEVERRED_APP_URL`, el servidor **no arranca** con
  `NEVERRED_VERIFY_EMAIL=1` ni con `NEVERRED_INACTIVE_DAYS`.
- `NEVERRED_LEGAL_*`: el servidor arranca aunque falten, pero lo avisa en el registro y las
  dos páginas enseñan el hueco. El `Caddyfile` del repositorio no registra las visitas; si le
  añades `log`, pon en `NEVERRED_LEGAL_IP_DAYS` los días que se guardan.
- `secret.key` cifra las claves de Alpha Vantage y las de la verificación en dos
  pasos. El servidor la crea al arrancar si no existe. Guárdala aparte de las
  copias de la BD (otro volumen montado en `/claves`) y haz copia de ella por
  separado. **Si se pierde, la aplicación de códigos deja de servir a todos**: cada
  usuario entra con un código de recuperación y la activa otra vez, y quien no los
  tenga necesita que se la quites. Los libros no se ven afectados. Si está vacía,
  recortada o dañada, el servidor no arranca; si no es la de siempre, arranca y lo
  avisa: mira el registro después de moverla o restaurarla.
- La demo (`NEVERRED_DEMO`) y el registro (`NEVERRED_REGISTRATION`) siguen
  abiertos por defecto. La demo crea cuentas temporales de 4 horas, como mucho
  1000 a la vez.

### Administradores

Desde la 2.22.0, la cuenta más antigua es administradora. En su menú, **Administrar
cuentas** enseña todas (nombre, correo, espacio que ocupan y si usan la verificación en dos
pasos) y permite elegir quién más administra, enviar un enlace para cambiar la contraseña y
quitar la verificación. Desde la 2.23.0, también buscar, suspender y eliminar. No enseña la
contabilidad de nadie.

- Todas las administradoras pueden lo mismo, también quitarse el rol entre ellas, salvo a la
  primera. Cuantas menos, mejor: quien se haga con una puede quitar la verificación a
  cualquier cuenta, y entonces basta con su contraseña o con su correo; y puede eliminar todas
  las cuentas normales, que solo se recuperarían de una copia de seguridad.
- Si la más antigua no es la tuya, añade `NEVERRED_ADMIN=<correo>` al `.env`, repite
  `docker compose up -d`, busca `NEVERRED_ADMIN` en `docker compose logs` y borra la línea.
  La primera sigue siendo administradora mientras exista.
- Cada cambio pide la contraseña y el código de quien lo hace, avisa por correo a la otra
  persona y queda en la tabla `audit_log` 90 días (`admin_on`, `admin_off`, `admin_reset`,
  `2fa_off`, `admin_suspend`, `admin_resume` y `admin_delete`, con el número de quien lo hizo).
  Estas filas, y las de los cambios de contraseña, de correo y de verificación, no cuentan
  para `NEVERRED_AUDIT_MAX`.
- Las administradoras no se borran por inactividad, ni las suspendidas.
- **Suspender** sirve ante un abuso o si alguien ha perdido el control de su cuenta. Quien
  intenta entrar lo lee solo tras acertar la contraseña.
- **Volver a una versión anterior a la 2.23.0** deja entrar otra vez a las cuentas suspendidas.
  A una anterior a la 2.22.0, además, quita el panel mientras tanto. Los roles y las
  suspensiones se conservan.

### Peticiones de los titulares

Quien puede entrar en su cuenta lo hace todo desde ella: descargar sus datos, cambiar su
nombre o su correo y eliminarla. Si alguien escribe porque no puede entrar:

1. Comprobar que es su titular con algo más que el correo desde el que escribe. Si ha perdido
   la contraseña o el móvil, casi siempre basta con ayudarle a entrar.
2. Para eliminarla: **Administrar cuentas**, buscarla por su correo y **Eliminar**. Al titular
   le llega un aviso. No se puede deshacer.
3. Sus datos siguen en las copias de seguridad hasta que se borran: 14 días en
   `NEVERRED_BACKUP_DIR`, y lo que duren las de fuera. Si se restaura una copia anterior,
   hay que eliminar la cuenta otra vez: apuntar la fecha y el número de cuenta de cada petición,
   sin el correo.
4. Responder en el plazo que diga la ley (en la Unión Europea, un mes) y contar lo anterior.

### Verificación en dos pasos

Es obligatoria: quien se registra la activa antes de entrar, y las cuentas anteriores a la
2.20.0, la próxima vez que abran o recarguen la aplicación. Hasta entonces no pueden leer ni
guardar; lo que tuvieran sin subir sigue en su navegador.

- **Hora:** el servidor tiene que estar en hora (`timedatectl` debe decir `System clock
  synchronized: yes`). Con más de medio minuto de diferencia empiezan a fallar códigos y,
  desde un minuto, no vale ninguno.
- **Quitársela a una cuenta**, solo si su titular ha perdido el móvil y los códigos de
  recuperación:
  1. Comprobar que lo pide su titular con algo más que el correo de la cuenta: quien lo
     controle puede cambiar también la contraseña, y la verificación es lo único que lo
     frena. Por ejemplo, el nombre de la cuenta y desde qué navegador entra.
  2. En **Administrar cuentas**, buscar la suya y pulsar **Quitar la verificación**. Al
     entrar tendrá que activarla de nuevo.
  3. Si la que se ha quedado fuera es la única administradora: añadir
     `NEVERRED_2FA_OFF=<correo>` al `.env`, `docker compose up -d`, buscar en
     `docker compose logs` la línea `verificación en dos pasos quitada`, borrar la línea del
     `.env` y repetir `docker compose up -d`.
- **Volver a una versión anterior a la 2.20.0** deja las cuentas sin ella mientras tanto:
  esa versión no pide el código.

## 3. Correo

- Un proveedor SMTP con dominio propio verificado. Publicar SPF, firmar con
  DKIM y una política DMARC (al principio `p=none` con informes; después
  `quarantine`).
- Puerto 587 (STARTTLS) o 465 (cifrado desde el principio, desde la 2.23.0).
- Además de los enlaces, salen avisos de seguridad (2.23.0): contraseña, correo,
  verificación, cuenta eliminada y acceso desde un navegador nuevo, como mucho 5 al día de
  cada clase y cuenta. El día que se actualiza, cada persona recibe uno al volver a entrar:
  tenlo en cuenta si tu proveedor limita los envíos.
- Prueba antes de abrir: registrarse con direcciones de dos o tres
  proveedores grandes y comprobar que el enlace llega a la bandeja de entrada,
  no a spam, y que abre el formulario para crear la cuenta.
- Un fallo de envío sale en el registro como `No se pudo enviar el correo`,
  seguido del error del servidor SMTP (que puede incluir la dirección
  rechazada): trata los registros como datos personales.

## 4. Copias de seguridad y restauración

**Diaria, cifrada y fuera del servidor.** `NEVERRED_BACKUP_DIR` hace una
copia consistente al día en el mismo host (sirve ante errores, no ante la
pérdida del servidor). Además, una vez al día, sube esa carpeta a otro sitio
con una herramienta que cifre en el origen (por ejemplo restic o borg, con
la contraseña fuera del servidor). `secret.key` se copia aparte, por otro
camino.

**Comprobar cada copia** antes de fiarse de ella:

```bash
docker compose exec neverred python3 backend/backup.py --verify /copias/<copia>.db
```

Comprueba la integridad de SQLite y que cada libro se lea como lo lee el
servidor. No modifica la copia y solo muestra recuentos e identificadores de
usuario. Sale con error si la copia está dañada o algún libro es ilegible.

**Simulacro de restauración, cada trimestre**, en una máquina o carpeta
aislada, nunca sobre el servidor en uso:

1. Descargar la última copia externa y descifrarla.
2. `python3 backend/backup.py --verify <copia>.db`.
3. Copiarla como `neverred.db` en una carpeta vacía y arrancar un servidor
   con `NEVERRED_DB` apuntando ahí y `NEVERRED_SECRET_KEY_FILE` a la copia de
   `secret.key`, escuchando solo en `127.0.0.1`.
4. Entrar con una cuenta de prueba propia, con el código de la aplicación (solo
   vale si `secret.key` es la buena), y comprobar sus asientos y su clave de
   Mercado.
5. Apuntar la fecha y el resultado. Borrar la carpeta del simulacro.

Comprobado en local con datos sintéticos (diciembre de 2026): la copia
restaurada abre la sesión con todos los asientos; sin la `secret.key`
original también, pero solo con un código de recuperación, y la clave de
Mercado deja de leerse.

**Restaurar de verdad:** parar el contenedor, guardar aparte la BD dañada (no
borrarla), copiar la copia verificada como `/data/neverred.db`, comprobar que
`secret.key` es la de siempre y arrancar. Los cambios posteriores a la copia
se pierden en el servidor; los usuarios que tengan cambios sin sincronizar en
el navegador verán el aviso de conflicto al volver.

## 5. Vigilancia

- **`/api/health`** desde fuera (cualquier monitor externo), cada minuto.
  Responde `200 {"ok": true}` con el servicio sano. En el servicio público
  responde `503 {"ok": false, "disk": "low"}` cuando quedan menos de 500 MB
  libres junto a la BD: con el disco lleno no se puede guardar nada. El
  `HEALTHCHECK` de Docker también lo marca como averiado.
- **Copia diaria:** con `NEVERRED_BACKUP_DIR`, `/api/health` dice en `backup` cómo
  fue la última: `ok`, `failed` o `pending` (aún sin hacer). Un fallo no cambia el
  `200`, porque el servicio sigue funcionando: haz que el monitor avise también si
  la respuesta contiene `"backup": "failed"`. Si es porque la BD está dañada, no se
  borra ninguna copia anterior.
- **Disco:** además, una alarma del sistema al 80 % de uso, para tener margen.
- **Registros:** `docker compose logs`. Buscar `500`, `database is locked`,
  `No se pudo enviar`, `La copia de seguridad automática ha fallado` y, al
  arrancar, `Aviso`.

## 6. Capacidad

Medida con `e2e/carga.py` (servidor local, BD temporal, usuarios sintéticos,
PBKDF2 real, libros de 1000 asientos y 198 KB por guardado), en un Mac de 10
núcleos con Python 3.9 y la 2.22.1:

| Escenario | Por segundo | p50 | p95 |
|---|---|---|---|
| Inicios de sesión, 10 a la vez | 48–53 | 0,2 s | 0,2 s |
| Guardados, 20 usuarios a la vez | 84–85 | 0,2 s | 0,3–0,4 s |
| Guardados durante 64 inicios de sesión a la vez | 34–36 | 0,5 s | 0,9–1,1 s |
| Esos 64 inicios de sesión | 45–49 | 1,0–1,3 s | 2,8–3,6 s |
| Guardados de 9 MB, 12 equipos a la vez | 1,8 | 6,6 s | 6,7 s |

- Cada comprobación de contraseña ocupa un núcleo. El servidor admite tantas a
  la vez como núcleos (mínimo 2); quien espera más de 5 s recibe `503
  «El servidor está ocupado»`, y los guardados no pasan por ese tope. En un
  servidor pequeño (1–2 núcleos) esto es lo que protege a los guardados.
- El límite real en esta máquina es la escritura en SQLite (una a la vez).
  Hasta 2.13.1 la espera por el bloqueo era de 5 s y, en esa ráfaga, algunas
  peticiones recibían `500 database is locked`. Desde 2.14.0 es de 30 s
  (`DB_BUSY_SECONDS` en `backend/schema.py`): ningún error, y la petición más
  lenta tarda unos 12 s. El frontal espera hasta 60 s cada guardado.
- **Memoria:** con libros normales, 65 MB de pico (26 en reposo). Leer, comprobar o
  guardar un libro ocupa mientras tanto unas 20 veces su tamaño; por eso, desde la
  2.22.1, los de más de 1 MB pasan de uno en uno y los demás, de cuatro en cuatro y
  sin esperar a los grandes (`S-70`). Con doce guardados de 9 MB a la vez, el pico es
  de 270 MB, y de 330 si los doce acaban en conflicto; la 2.22.0 llegaba a 1,9 y a
  3 GB. Mientras tanto, `/api/health` responde en menos de 0,3 s y un guardado
  normal, en menos de 0,7.
- Quien no entra en 30 s recibe `503` con `Retry-After: 5`, y la app lo reintenta.
  Una misma IP puede tener a la vez 40 MB de libros en curso; lo que pase de ahí
  recibe también `503`. Sin sesión, ninguna petición pasa de 64 KB (`S-69`).
- `compose.yaml` pone un máximo de 512 MB, y el CI comprueba que esos doce guardados
  caben. Un libro que espera su turno ocupa lo que mide: en el servicio público,
  donde puede haber más equipos a la vez, pon 1 GB (`mem_limit`). Al superarlo,
  Docker reinicia el contenedor: no se pierde nada guardado, pero se corta lo que
  estuviera a medias.
- Además, como mucho 256 conexiones a la vez, y 128 peticiones a la vez de una
  misma IP; las siguientes reciben `503`. Las cabeceras de una petición tienen
  20 s para llegar y el cuerpo, 1 KB/s como mínimo. El `Caddyfile` del
  repositorio pone sus propios plazos delante.
- **Repetir la medición en el servidor de destino** antes de abrir y anotar
  aquí las cifras:

  ```bash
  python3 e2e/carga.py --segundos 30
  ```

## 7. Incidentes y brechas de seguridad

1. **Contener:** cortar el acceso afectado (parar el contenedor, rotar
   credenciales del SMTP o del servidor, invalidar sesiones borrando la tabla
   `sessions` si hace falta). No borrar pruebas: copiar la BD y los registros.
2. **Evaluar:** qué datos, cuántas cuentas, desde cuándo. Apuntar todo con
   fecha y hora en un registro de incidentes (obligatorio aunque no haya que
   notificar, RGPD art. 33.5).
3. **Notificar a la AEPD en 72 horas** desde que se conoce, salvo que sea
   improbable que suponga un riesgo para las personas (RGPD art. 33), por la
   sede electrónica de la AEPD.
4. **Avisar a los afectados** sin demora si el riesgo es alto (art. 34):
   qué ha pasado, qué datos, qué se ha hecho y qué pueden hacer (por ejemplo,
   cambiar la contraseña). Si han podido leer a la vez la BD y `secret.key`,
   también tienen las claves de la verificación en dos pasos: hay que activarla
   otra vez con «Cambiar de móvil».
5. **Corregir y revisar:** arreglar la causa, restaurar si hace falta
   (sección 4) y añadir una prueba que lo cubra.

## 8. Actualizar el servidor

1. Leer el `CHANGELOG.md` de la versión.
2. Hacer una copia y verificarla (sección 4).
3. Con el `compose.yaml` del repositorio, que construye la imagen: `git fetch
   --tags`, `git checkout vX.Y.Z` y `docker compose up -d --build`. Si en el
   servidor usas la imagen publicada (`image:` con su versión en vez de `build: .`),
   cambia la versión, `docker compose pull` y `docker compose up -d`.
4. Comprobar `/api/health` (la `version` nueva) y entrar con la cuenta de
   prueba. Los navegadores con la app abierta ven «Hay una versión nueva» y
   recargan cuando no hay nada a medias.

**De una versión anterior a la 2.22.1:** hasta entonces, lo que se borraba podía seguir
en el archivo de la BD y en las copias hechas después (`S-71`). La imagen de Docker no
tenía el problema: su SQLite ya sobrescribe lo borrado. Donde no lo hacía, como con el
Python de macOS o el de Homebrew, el primer arranque reescribe la BD una vez; necesita
libre en el disco el doble de lo que ocupa y, si no puede, lo avisa en los registros («no
se ha podido limpiar la base de datos») y lo intenta en el siguiente. Las copias
anteriores conservan los restos hasta que caducan.
