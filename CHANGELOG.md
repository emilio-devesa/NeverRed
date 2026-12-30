# NeverRed — Historial de cambios

## v2.23.0 — Cuentas, avisos y copias automáticas
No cambia lo que ya tengas apuntado, el formato de los datos ni la telemetría. La base de datos
añade una columna y una tabla; si vuelves a la 2.22.0, esa versión las ignora, y las cuentas
suspendidas podrían entrar otra vez.

**Novedades**

- **Copias automáticas en la app de escritorio:** cada día que se usa, guarda una copia de
  todas las cuentas junto a tus datos y conserva las 14 últimas. Vienen activadas. En el menú
  de tu cuenta, una administradora puede elegir otra carpeta, por ejemplo en otro disco o en
  la de tu nube, o apagarlas. Si dejan de hacerse, la app lo dice en Inicio. Van sin cifrar.
  El README explica cómo recuperar una.
- **Administrar cuentas:** se puede buscar por nombre o por correo, **suspender** una cuenta
  (cierra sus sesiones y no la deja entrar, sin tocar sus datos, y se puede deshacer) y
  **eliminarla** con toda su contabilidad, por ejemplo si lo pide alguien que ya no puede
  entrar. No vale con las administradoras. Pide la contraseña y el código, y se avisa por
  correo a la otra persona.
- **Avisos por correo:** si el servidor envía correos, te llega uno cuando cambian tu
  contraseña, tu correo, tu verificación en dos pasos o tus códigos de recuperación, cuando se
  elimina tu cuenta y cuando se entra en ella desde un navegador nuevo. Al actualizar, el
  primer acceso desde cada navegador también avisa.
- **Cambiar el correo** de tu cuenta, en su menú. Antes había que crear otra y pasar los datos.
  Si el servidor envía correos, pide el código que llega a la dirección nueva.
- **Dos dispositivos:** al volver a la app se ve lo que hayas cambiado en el otro. Antes seguía
  lo de antes, y al editar había que elegir entre dos copias.
- **«Nuevo asiento» desde el icono** de la app instalada, en Android y en ordenadores. El
  iPhone y el iPad no lo permiten.
- **Licencia:** NeverRed es software libre, con la GNU GPL versión 3 o cualquiera posterior. El
  texto (`LICENSE`) y los avisos de lo que incluye de otros autores (`AVISOS.md`) van dentro de
  todos los paquetes.

**Datos y guardado**

- **Cuentas eliminadas:** lo que se borraba seguía dentro del archivo de la base de datos
  hasta que otra cosa ocupaba su sitio, y pasaba a las copias de seguridad que se hacían
  después. Ahora se sobrescribe. La primera vez que arranca, NeverRed limpia lo que quedara
  de antes: necesita libre en el disco el doble de lo que ocupa la base de datos y, si no
  puede, lo avisa y lo intenta en el siguiente arranque. Las copias ya hechas no cambian: si
  te importa, haz una nueva y borra las anteriores.
- **Conflictos entre dispositivos:** la copia que descartas pasa antes al historial. Si no
  llegaba bien al servidor, por ejemplo porque pasa de 10 MB, este guardaba la suya como si
  fuera la descartada. Ahora la rechaza, y la app te avisa antes de descartar nada.
- **Volver a tener conexión:** si trabajas sin conexión, la app busca el servidor cada 20
  segundos y sube lo que hayas cambiado. Antes esperaba a que hicieras otro cambio o pulsaras
  «Reintentar conexión».
- **Cerrar la pestaña en Safari:** un cambio hecho justo antes se quedaba en el navegador hasta
  la siguiente visita. Ahora suele llegar antes al servidor.
- **Importar:** si el archivo trae números de asiento repetidos, se vuelven a numerar y el
  resumen dice cuántos. Antes se importaban así, y podían seguir repitiéndose en los nuevos.
- **Importes con separador de miles:** en los simuladores, «120.000» se tomaba por 120 y el
  cálculo salía mal sin decir nada; ahora se avisa. En los asientos ya se rechazaban, pero el
  aviso no decía que van sin separar los miles, como 1234,56.

**Interfaz**

- **Menú de tu cuenta** en dos columnas en las ventanas anchas: con las opciones nuevas ya no
  cabía entero en un portátil.
- **Condiciones de uso:** cuando un servidor público pide aceptarlas otra vez, se pueden
  exportar los datos y eliminar la cuenta sin aceptarlas. Antes solo se podía salir, y si al
  salir se cancelaba la pregunta de los cambios sin guardar, la pantalla se quedaba vacía.
  Con la verificación en dos pasos, las condiciones salían debajo del formulario del código,
  que ya no servía.
- **Abrir sin conexión:** cada dirección con parámetros (`?utm=…`, un enlace de un correo)
  ocupaba un sitio entre los archivos guardados en el navegador, hasta echar a los de la
  aplicación. Ya no se guardan los parámetros.
- **Historial de versiones:** al descargar una versión con la sesión terminada o sin conexión,
  la aplicación desaparecía y en su lugar quedaba un mensaje de error.
- **Pulsar dos veces:** en la demo, al cambiar la contraseña y al recuperarla, cada clic
  mandaba otra petición. Dos clics en la demo creaban dos.
- **Textos:** el aviso de «sin conexión» ya no pide arrancar el servidor desde el código, los
  gráficos de evolución dicen que también se pueden tocar y Mercado explica que tu clave se
  envía a Alpha Vantage para pedir las cotizaciones.

**Seguridad**

- **Contraseñas fáciles:** al elegir una ya no se admiten las que se prueban primero: las más
  comunes, una fila del teclado, algo repetido, o tu nombre o tu correo. Con la que ya tengas
  sigues entrando.
- **Cambiar la contraseña** anula los enlaces de recuperación que estuvieran pendientes. Valían
  hasta una hora.
- **Buscar actualizaciones al abrir** vale para todos los que usan la instalación, y ahora solo
  lo cambia una cuenta administradora. A las demás se les explica.
- **Registro de actividad:** muchos accesos fallidos podían borrar lo que había hecho quien
  administra. Los cambios de seguridad ahora se guardan siempre 90 días.
- **Nombres y correos** con caracteres que no se ven: podían desordenar la lista de cuentas o
  hacer que un correo pareciera otro. Se quitan de los nombres y no se admiten en los correos.
- **Vulnerabilidades:** `SECURITY.md` explica cómo contar una en privado.

**Paquetes de escritorio**

- **Windows:** la ventana de actualización salía borrosa con la pantalla al 125 % o al 150 %,
  partía las palabras de las novedades y llevaba el icono de otro programa. Además,
  certificados raíz de diciembre de 2026 e instalador hecho con Inno Setup 6.7.4.
- **macOS:**
  - El icono del Dock es ya como el de las demás apps: al pulsarlo, NeverRed se abre en el
    navegador, y con «Salir» se cierra del todo. Antes saltaba más de un minuto y solo dejaba
    «Forzar salida».
  - La ventana de una versión nueva responde al teclado y a VoiceOver.
  - Con Safari, la app seguía en marcha después de cerrar su pestaña: dos minutos, o hasta una
    hora si no estaba a la vista. Ahora se cierra en medio minuto, como con los demás navegadores.
  - En un Mac con Apple Silicon ya no necesita Rosetta. Sin ella, no se abría en macOS 15 ni en
    macOS 26.
  - Con el Python de python.org, el que propone la app si falta, macOS preguntaba por los
    dispositivos de la red y la app no arrancaba. Además viene sin certificados, y Mercado no
    podía pedir cotizaciones.
  - Apple anuncia que retirará la orden con la que se abre el `.dmg` de cada actualización. Si
    falta, se usa la que la sustituye.

**Si alojas tu propio servidor**

- **Memoria:** varios libros grandes a la vez podían dejarlo sin ella. Con doce de 9 MB llegaba
  a 1,9 GB; ahora, a 270 MB. Los de más de 1 MB pasan de uno en uno y los demás, de cuatro en
  cuatro y sin esperar a los grandes. Quien no entra en 30 segundos recibe un `503`, y la app
  lo reintenta sola.
- **Quién presta el servicio:** los datos que la ley pide en la política de privacidad y en las
  condiciones (nombre, NIF, dirección, contacto, alojamiento y plazos) se ponen con
  `NEVERRED_LEGAL_*` y salen en los diez idiomas. Hasta ahora había que editar las páginas y
  cada actualización lo deshacía: si lo hiciste, pasa esos datos a las variables. Con
  `NEVERRED_VERIFY_EMAIL=1`, el arranque avisa de los que falten.
- **Política de privacidad y ajuste de telemetría:** dicen que los datos de uso enviados se
  guardan sin plazo, qué puede hacer quien administra, la cookie que reconoce tu navegador y
  cómo ejercer tus derechos sin entrar en la cuenta. Los servidores públicos piden aceptar de
  nuevo las condiciones.
- **Copias del servidor (`NEVERRED_BACKUP_DIR` y `backup.py`):** al quitar las antiguas borraba
  también cualquier otro `neverred-….db` de esa carpeta. No funcionaban si la ruta tenía `%`,
  `#` o `?`, y una hecha con el reloj adelantado impedía las siguientes.
- **Servidor de correo por el puerto 465**, el cifrado desde el principio: no se podía usar. Los
  correos llevan además fecha e identificador, que algunos filtros exigen. En portugués e
  italiano, el de «ya tienes una cuenta» llamaba al botón de recuperar la contraseña por otro
  nombre.
- **Mercado:** la espera entre consultas a Alpha Vantage se saltaba cambiando de clave. Ahora
  cuenta también por cuenta, y la clave se puede cambiar 10 veces cada 10 minutos.
- **Docker:** `latest` y `X.Y` cambian al publicar la versión, a la vez que los demás paquetes.
  Antes cambiaban al construirla, sin revisar, y corregir una versión antigua habría
  devuelto a ella a quien usa `latest`.
- **API:**
  - Nuevas: `POST /api/email` y `/api/email/confirm`; `POST /api/admin/accounts` (buscar),
    `…/<id>/suspend` y `…/<id>/delete`; `GET` y `PUT /api/backups`.
  - `PUT /api/updates` responde `403` a quien no es administradora.
  - Con correo configurado, entrar pone la cookie `nr_device`. Un programa que no la guarde es
    cada vez un navegador nuevo.
  - `503` con `Retry-After` si el servidor está ocupado con otros libros.
  - `POST /api/data/snapshots` con un cuerpo ilegible o de más de 10 MB responde `400`.
  - Guardar un libro con cientos de niveles anidados, o una clave de Mercado que no es texto,
    da `400` y no `500`.

## v2.22.0 — Administradores y accesos rápidos
No cambia lo que ya tengas apuntado, el formato de los datos ni la telemetría. La base de
datos añade una columna, el rol de cada cuenta; si vuelves a la 2.21.1, esa versión la
ignora. En los servidores públicos hay que aceptar otra vez la política de privacidad, que
ahora dice qué ve quien administra.

- **Administrar cuentas:** la primera cuenta de cada instalación es administradora. En el
  menú con su nombre tiene **Administrar cuentas**, la lista de todas con su nombre, su
  correo, el espacio que ocupan y si usan la verificación en dos pasos. De la contabilidad
  de los demás no se ve nada más.
  - Puede hacer administradora a otra cuenta, crear un enlace para que alguien elija otra
    contraseña y quitar la verificación en dos pasos a quien se ha quedado sin el móvil y
    sin los códigos. Cada cambio pide su contraseña, y su código si usa la verificación.
  - Si el servidor envía correos, el enlace y los avisos le llegan a esa persona. Si no,
    como en la app de escritorio, el enlace se enseña para que se lo des tú.
  - Si ya había varias cuentas, la administradora es la más antigua. En un servidor
    compartido en el que no sea la tuya, `NEVERRED_ADMIN=<correo>` le da el rol también a
    la tuya al arrancar.
  - La única administradora no se puede eliminar mientras haya otras cuentas, y ninguna
    administradora se borra por inactividad.
- **Accesos rápidos:** «+ Nuevo asiento», «Cobrar sueldo», «Pagar gasto» y «Transferencia»
  proponen las cuentas de número más pequeño (570 y 700, 600 y 570…), sin un importe ya
  puesto. Al guardar, cada botón recuerda las dos cuentas que has usado para la próxima vez.
  Se recuerdan solo en ese navegador y, si entras sin «Recuérdame», mientras no cierres ni
  recargues la página.
- **Gallego:** en los navegadores basados en Chrome, los meses y los días salían en el
  idioma del navegador («Diciembre de 2026» o «December 2026») y, con el navegador en
  inglés, también las fechas y los importes tenían otro formato.
- **Meses en las frases:** en ruso no se declinaban, en francés faltaba el apóstrofo
  («d’octobre») y en italiano, la preposición («ad agosto»). Las plantillas recurrentes
  dicen el mes con su nombre y no como «2026-12».
- **Fechas del diario y del mayor:** se veían como 2026-12-05 en todos los idiomas. Ahora,
  como en el resto de la app. En el mayor se puede buscar de las dos formas.
- **Tablas de los gráficos:** la que tenías abierta en Inicio, en Informes o en Mercado se
  cerraba al cambiar el tema, el ancho de la ventana o el mes.
- **Cuentas eliminadas:** al eliminar tu cuenta, tu nombre y parte de tu correo seguían en
  la pantalla de acceso de ese navegador. Si el servidor no permite eliminarla, ahora se
  dice por qué; antes, solo que había fallado.
- **Cambiar de idioma sin recargar:** al entrar con una cuenta en otro idioma que el del
  navegador, o al cambiarlo con algo sin guardar, el saludo de Inicio, el indicador de
  sincronización y algún aviso seguían en el idioma anterior hasta recargar la página.
- **Historial de versiones:** en francés y en ruso los tamaños salían en KB y MB, y no en Ko
  y Mo o КБ y МБ.
- **API:** pedir una versión del historial con un número enorme respondía `500` en vez de
  `404`.

## v2.21.1 — El primer clic cuenta
Corrige un fallo de la interfaz. No cambia lo que ya tengas apuntado, el formato de los
datos, la base de datos ni la telemetría.

- **Botones que no respondían a la primera:** si el tema o el ancho de la ventana cambiaba
  mientras escribías en un campo, el primer clic en un botón de una lista no hacía nada y
  había que repetirlo. Pasaba, por ejemplo, con «Editar» y «Eliminar» en el diario después
  de buscar, y con los valores de Mercado. Ahora el tema y el ancho solo vuelven a dibujar
  los gráficos, y el primer clic funciona.

## v2.21.0 — Primeros pasos
No cambia lo que ya tengas apuntado, el formato de los datos ni la telemetría. La base de
datos añade una columna, el paso del recorrido de cada cuenta; si vuelves a la 2.20.0, esa
versión la ignora.

- **Primeros pasos:** la primera vez, un recorrido de nueve pasos enseña a usar NeverRed
  con tu propio libro: tus cuentas y sus saldos, las categorías de gasto, un asiento, el
  libro diario, el mayor, los informes, los presupuestos, el mercado y los simuladores, y
  el menú de tu cuenta. Una ficha dice qué hacer, señala dónde y oscurece el resto.
  - Empieza solo en las cuentas nuevas, después de la bienvenida. Si ya usabas NeverRed, y
    en la demo, está en el menú con tu nombre → **Primeros pasos**.
  - Cuando guardas lo que pide un paso, pasa al siguiente. Cualquiera se puede saltar, y
    el recorrido se deja con «Dejar el recorrido» o con Escape.
  - Si se corta, sigue donde iba, también en otro equipo. Si lo dejas, no vuelve a salir solo.
  - Se maneja también con el teclado, con lector de pantalla y desde el móvil.
- **Saldo inicial de una cuenta:** al crear una cuenta de activo o de pasivo, o al editar
  una sin movimientos, puedes poner cuánto hay o cuánto debes hoy. Se guarda como un
  asiento con fecha de hoy contra «Capital inicial».
- **Japonés y chino:** la cuenta «Capital inicial» se llamaba como el capital de una
  inversión. Quien ya la tiene la conserva con su nombre, y «Restablecer plan base» no la
  repite.
- **iPhone:** un diálogo alto, como un asiento de varias líneas, se salía de la ventana y
  cortaba el botón de guardar. Al escribir en una casilla, la página se ampliaba y se
  quedaba así; al girar el móvil, parte del texto cambiaba de tamaño.
- **Móviles estrechos:** el diálogo del asiento obligaba a deslizar de lado y, en varios
  idiomas, cortaba el botón de guardar. En las listas de cuentas, plantillas, versiones y
  cuentas recordadas se partían los nombres y los saldos, sobre todo en alemán, ruso,
  japonés y chino.
- **Textos largos:** un concepto o un nombre de cuenta sin espacios ensanchaba la página,
  también en el ordenador. Ahora pasa a otra línea.
- **Importes grandes:** se salían de su sitio o se partían en Inicio, en los asientos, en el
  Mayor, en los informes y en los ejes de los gráficos. Ahora se ven enteros; con once
  cifras o más, alguna tabla se desliza dentro de su tarjeta.
- **Tablas anchas:** las de datos de los informes y de los simuladores arrastraban toda su
  tarjeta. Ahora se deslizan solas, también con las flechas del teclado. En el móvil, el
  balance de comprobación se lee en tarjetas, como el Mayor.
- **Simuladores:** los resultados se quedan a la vista mientras bajas por un formulario
  largo. La 2.14.3 ya lo anunciaba, pero no funcionaba. Además, si cambiabas el tema o el
  ancho desde otra vista, al volver los gráficos salían con la letra a la mitad.
- **Aviso de versión nueva:** tapaba el final de la página, con los enlaces a las condiciones
  y a la privacidad, y el botón de guardar de un diálogo alto.
- **Teclado:** al volver atrás con Mayús+Tab, el botón o la casilla de turno podía quedar
  debajo de la cabecera. En una ventana estrecha, o con mucho zoom, el recuadro que señala
  las pestañas salía cortado; también el de los resultados de los simuladores, con su tabla
  abierta. En el tema claro, ese recuadro apenas se distinguía del fondo: ahora es de un
  azul más oscuro, con un contraste de más de 3:1 en toda la app.
- **Contraste:** el borde de las casillas y el de la sección elegida en la cabecera casi no
  se distinguían del fondo. Ahora se ven bien en los dos temas, y una casilla con un error
  tiene el borde más grueso, además de rojo. Los textos de ejemplo de las casillas, como
  «Ej. Nómina enero», se leen mejor. En el tema claro, también el aviso que sale al pedir el
  enlace para cambiar la contraseña, las casillas marcadas y dónde va a caer un valor de
  Mercado al arrastrarlo.
- **Contraste alto de Windows:** desaparecían las barras de los presupuestos y de los gastos,
  los colores de las leyendas y las marcas de un error y de dónde cae un valor de Mercado, y
  no se sabía en qué sección estabas. Si el tema de NeverRed era el contrario al de Windows,
  los rótulos de los gráficos apenas se leían. Ahora se ve todo, con los colores que hayas
  elegido en Windows; los gráficos conservan los de sus datos.
- **Cambio automático de tema:** si el sistema pasaba al modo claro u oscuro mientras
  escribías un límite en Presupuestos, se perdía lo escrito. Ahora espera a que termines.
- **Importar un CSV:** en el móvil, el diálogo obligaba a deslizar de lado y cortaba las
  listas de cuentas. Con conceptos o nombres de cuenta largos, también en el ordenador.
- **Al cerrar un diálogo,** la página podía moverse sola y perder el sitio, sobre todo en
  el iPhone. Ahora se queda donde estaba.
- **API:** `GET /api/me` y las respuestas que abren sesión añaden `user.tour`, el paso del
  recorrido; `PUT /api/me` lo cambia con `{tour}`.
- **Textos legales:** la política de privacidad dice que se guarda por qué paso vas. No se
  vuelve a pedir que la aceptes.

## v2.20.0 — Verificación en dos pasos
No cambia la contabilidad, el formato de los datos ni la telemetría. La base de datos
añade una tabla, la de los códigos de recuperación, y tres columnas en la de usuarios.

- **Verificación en dos pasos:** además de la contraseña, un código de 6 cifras que sale
  en una aplicación del móvil (Google Authenticator, Microsoft Authenticator, Aegis…) y
  cambia cada 30 segundos. Se activa escaneando un código QR al crear la cuenta; a las que
  ya existían se les ofrece la próxima vez que entren. En tu equipo y en tu propio servidor
  es opcional: se puede dejar para luego, y activarla o quitarla en el menú de tu cuenta.
- **También en lo que no se puede deshacer:** «Borrar todo», «Eliminar mi cuenta», cambiar
  la contraseña, restaurar una versión del historial y cambiar o quitar la verificación
  piden un código. Cada uno vale una sola vez: para dos cosas seguidas hay que esperar al
  siguiente, 30 segundos como mucho.
- **Códigos de recuperación:** diez, de un solo uso, para entrar si pierdes el móvil. Se
  enseñan al activarla y se pueden renovar. Si tampoco los tienes, quien tiene el equipo o
  administra el servidor puede quitarla al arrancar con `NEVERRED_2FA_OFF=<correo>`.
  «¿Olvidaste tu contraseña?» no la quita.
- **Sin servicios ajenos:** el código QR se dibuja en el navegador. La clave que comparten
  la aplicación y el servidor se guarda cifrada con `secret.key` y, de los códigos de
  recuperación, solo una huella.
- **En un servidor público** (`NEVERRED_VERIFY_EMAIL=1`) es **obligatoria**: nadie llega a
  su libro sin activarla, tampoco las cuentas que ya existían. Si administras uno:
  - Guarda una copia de `secret.key`. Sin ella, los códigos de la aplicación dejan de valer
    y solo se entra con los de recuperación. Si está dañada, el servidor no arranca.
  - Comprueba que está en hora: con más de medio minuto de diferencia empiezan a fallar
    códigos y, desde un minuto, no vale ninguno.
  - Si vuelves a una versión anterior, esa versión no pide el código.
- **API:** entrar en una cuenta que la usa son dos peticiones, `/api/login` y
  `/api/login/code`. Borrar los datos o la cuenta, cambiar la contraseña y restaurar una
  versión aceptan `code`. Con las demás cuentas, todo responde como antes.
- **Textos legales:** la política de privacidad dice qué se guarda para la verificación y
  las condiciones, que cada persona guarda sus códigos de recuperación. No se vuelven a
  pedir.

## v2.19.0 — Docker en ARM y dependencias al día
No cambia la contabilidad, el formato de los datos, la base de datos ni la
telemetría. Casi todo está en cómo se construye y se publica NeverRed.

- **Docker en ARM:** la imagen publicada vale también para `arm64`: una Raspberry Pi o
  un servidor ARM, con un sistema de 64 bits. Lleva Python 3.12.16, con sus últimas
  correcciones de seguridad.
- **Contenedor sin permisos de más:** con `compose.yaml`, el servidor solo puede
  escribir en `/data` y en `/tmp`, no tiene ningún privilegio del sistema y ocupa como
  mucho 512 MB de memoria. **Si guardas las copias o la clave en otra carpeta**
  (`NEVERRED_BACKUP_DIR`, `NEVERRED_SECRET_KEY_FILE`), esa carpeta tiene que ser un
  volumen. Si lo usa mucha gente, sube `mem_limit`.
- **Memoria del servidor:** cualquiera, sin haber entrado, podía enviar hasta 10 MB por
  petición, y ocho a la vez ocupaban 1 GB. Ahora esas peticiones llegan como mucho a
  64 KB; para guardar tu libro, el límite sigue en 10 MB.
- **Arranque en macOS y Linux:** desde la 2.18.0, si el servidor tardaba un instante en
  arrancar, la aplicación podía decir que no había podido abrirse y cerrarse.
- **Linux:** si a Python le faltan `sqlite3` o `ssl`, que algunas distribuciones
  empaquetan aparte, la aplicación dice qué instalar. Antes culpaba al puerto.
- **Windows:** los paquetes estropeaban las tildes del propio lanzador. Desde la 2.18.0
  solo se notaba en un comentario de `telemetry.conf` y en una línea de `update.log`.
- **Actualización en macOS:** `update.log` llamaba «ya instalada» a una versión que se
  había omitido.
- **Cadena de suministro:** PyInstaller y todo lo que instala, el runtime del AppImage y
  el emulador que construye la imagen ARM van fijados por hash, como ya lo iban las
  acciones y la imagen base. Dependabot propone una vez al mes las versiones nuevas; nada
  se fusiona solo.
- **CI y publicación:**
  - Las pruebas de macOS van en su propio flujo. Si GitHub no tiene un Mac libre, ya no
    se queda sin publicar también lo demás.
  - La autoprueba de Windows se ejecuta en un Windows de verdad con cada cambio, no solo
    al publicar: la 2.18.0 se paró ahí por tres pruebas que solo pasaban en español.
  - Cada paquete se puede volver a construir a mano, también los de Windows y Linux.
  - Se prueba con Python 3.15 y Node 24, y `compose.yaml` se arranca de verdad en las
    dos arquitecturas.
- **Documentación:** las guías de operación, la del recorrido en navegador y
  `AGENTS.md` describen lo que hay ahora; el arranque de pruebas de
  `docs/ops/navegadores.md` no funcionaba. `docs/ops/produccion.md` añade la memoria que
  hace falta y cómo montar las copias y la clave.

## v2.18.0 — Sin conexión, en tu moneda y en tu idioma
No cambia la contabilidad, el formato de los datos ni la telemetría. La base de
datos añade una columna: el navegador y el sistema de cada sesión.

- **Dos cuentas en el mismo navegador:** si otra persona entraba en otra pestaña, la
  primera tomaba el libro ajeno por una versión del suyo: lo enseñaba y, al elegir
  «Mantener los míos», lo sustituía. Ahora esa pestaña deja de leer y de guardar, y
  lo explica.
- **Salir sin conexión:** la sesión seguía abierta en el servidor y, al volver la
  conexión, se entraba sin contraseña. Ahora se cierra antes de nada.
- **Trabajar sin conexión:** la aplicación se podía abrir, pero no llegar al libro. Si
  entraste con «Recuérdame» y no has salido, ahora puedes seguir con la copia de ese
  navegador, hasta 30 días después de la última vez con conexión. Al volver, los
  cambios se suben solos; solo pregunta si también ha cambiado algo en el servidor.
- **Moneda:** hay 147 en lugar de 4 y se puede cambiar en el menú de tu cuenta, sin
  convertir los importes. En las que no usan decimales, como el yen, 1234,50 se veía
  como 1235: ahora se ve lo que está apuntado.
- **Idiomas:** se traduce lo que seguía en español: los tipos de cuenta en los
  selectores, los mensajes del servidor, el botón del tema, los datos de la demo y el
  nombre de la aplicación al instalarla. En ruso y en chino, tu nombre se pedía con la
  palabra que se usa para las cosas. En el escritorio se traducen también las ventanas
  de actualización y de error, y el instalador de Windows, que en un equipo en gallego
  sale en español y en uno en chino, en inglés, porque Inno Setup no los trae.
- **Teclado y contraseñas:** Intro guarda en los diálogos de asiento, cuenta,
  bienvenida y contraseña, y los gestores de contraseñas reconocen el cambio. Al
  elegir una contraseña se puede ver lo escrito con «Mostrar contraseña».
- **Contraseña olvidada sin correo:** si la instalación no puede enviar correos, como
  la app de escritorio, se dice al pedir el enlace, y la guía explica cómo
  obtenerlo.
- **Cambiar el tipo de una cuenta** con asientos cambia también los informes de los
  meses anteriores: ahora avisa antes. Una cuenta nueva sin código toma el siguiente
  libre de su tipo, no uno que podía repetirse.
- **Plantillas mensuales:** «Quitar» pide confirmación.
- **Importar CSV:** reconoce las cabeceras habituales en los diez idiomas, las fechas
  con el año delante o con dos cifras y las codificaciones habituales de Rusia, China
  y Japón. Si una fecha admite dos lecturas, no la adivina: lo explica.
- **Pregunta de la telemetría:** las dos respuestas se ven igual, ninguna está
  preseleccionada y no se abre encima de otro diálogo, donde un Intro la contestaba.
- **Sesiones abiertas:** cada una dice su navegador y su sistema («Firefox ·
  Windows»). No se guarda nada más del navegador.
- **Pantalla de acceso:** ya no parpadea si tienes la sesión abierta, sus pestañas
  funcionan con las flechas y pulsar dos veces no envía dos veces.
- **App de escritorio:**
  - Si otro programa usa el puerto 8000, prueba hasta el 8009 en vez de no arrancar.
  - En un equipo compartido podía abrir el NeverRed de otra persona, si era el que
    tenía ese puerto. Ahora solo abre el de tus datos.
  - «Buscar actualizaciones al abrir», en el menú de tu cuenta, permite no preguntar a
    GitHub en cada apertura. Con mala conexión, la espera baja de 15 a 6 segundos.
  - `server.log` se escribe al momento: sus avisos podían perderse al cerrar.
- **Detalles:** con una red lenta, la aplicación ya no te devuelve a Inicio si habías
  cambiado de pestaña. En una ventana baja se llega a todas las opciones del menú de
  la cuenta. La tabla del gráfico de Inicio dice el mes y el año, las fechas del
  historial llevan el año, los nombres recortados de los gráficos se leen al pasar el
  ratón y Mercado enlaza a Yahoo Finanzas en tu idioma.
- **API:**
  - Cabecera opcional `X-NeverRed-User`: si la sesión es de otra cuenta, `401`.
  - `GET /api/sessions` añade `device`; `/api/health`, `mail` y, en el escritorio,
    `updates`, que se cambia con `PUT /api/updates`. `POST /api/demo` admite `lang`.
  - Los mensajes con datos dentro llevan además su plantilla en `i18n`, para
    traducirlos.

## v2.17.0 — Más rápida, más resistente y más discreta en equipos compartidos
No cambia la contabilidad, el formato de los datos ni la base de datos. **Si
entras por HTTPS, tendrás que iniciar sesión otra vez al actualizar**; en la app
de escritorio, no.

- **Equipos compartidos:** sin «Recuérdame», el navegador ya no guarda tu nombre,
  tu correo ni una copia de tu libro: solo los cambios que aún no han llegado al
  servidor, hasta que se suben. Con «Recuérdame», la copia se borra si la sesión
  caduca. Antes quedaban a la vista de quien usara el equipo después.
- **Conflictos entre dispositivos:** el aviso dice cuántos asientos hay solo en
  cada copia y cuántos son distintos, y la que descartes queda en el historial,
  también si es la de este navegador.
- **Asientos y cuentas que ya no existen:** si se borran desde otro dispositivo
  mientras editas un asiento, «Guardar» no hacía nada o cambiaba la cuenta por
  otra. Ahora lo explica y no pierdes lo escrito.
- **Conexiones lentas:** la aplicación pide todos sus archivos a la vez y, si la
  red tarda más de 3 segundos, se abre con la versión guardada y se actualiza
  después. Con 200 ms por petición, la primera visita pasa de 2,1 a 0,7 segundos.
- **Libros grandes:** con 20 000 asientos, «Informes» se dibuja en 16 ms (antes,
  139) y el libro ocupa al descargarse 0,28 MB (antes, 4). En los gráficos de
  evolución basta con acercarse a una línea para leer su saldo.
- **Descargas largas:** un libro grande no se podía descargar con mala conexión,
  porque los 15 segundos de espera eran para la respuesta entera. Ahora solo se
  corta si deja de avanzar.
- **Asistente de bienvenida:** un importe negativo se guardaba como cero y uno con
  más de dos decimales se redondeaba, sin avisar. Ahora se rechaza y se explica.
- **Importar:** un archivo de más de 50 MB se rechaza sin leerlo, porque podía
  bloquear la página. Una descripción larga cortada por la mitad de un emoji ya no
  impide guardar el libro.
- **Idiomas:** se traducen los textos que seguían en español en las plantillas
  mensuales, «Mercado», la telemetría, los avisos al importar, el historial y las
  etiquetas para lectores de pantalla de las líneas de un asiento.
- **Historial de versiones:** el tope de todo el servidor pasa de 64 MB a 1 GB y se
  cambia con `NEVERRED_SNAPSHOT_TOTAL_MB`. Se comprueba cada hora y no en cada
  guardado, y nunca se quita la última versión de nadie.
- **Copias automáticas del servidor:** cada copia se comprueba antes de darla por
  buena, para que una base de datos dañada no sustituya a las copias sanas.
  `/api/health` dice cómo fue la última.
- **Servidor más difícil de bloquear:** las peticiones a cuentagotas se cortan y
  un mismo cliente ocupa como mucho 128 de las 256 conexiones. La telemetría tiene
  topes por cuenta y por IP, y la demo no puede forzar envíos.
- **Correo:** se rechazan las direcciones con comas, comillas, paréntesis o `<>`,
  que podían hacer que el mensaje le llegara a otra persona. Un enlace de
  recuperación vale una sola vez aunque se use dos veces a la vez, confirma el
  correo de la cuenta y no se manda a las demos. Lo que tarda en responder el
  servidor ya no revela si un correo tiene cuenta.
- **App de escritorio:** solo atiende a `127.0.0.1`, `localhost` y `::1`. Una web
  que apuntara su dominio a tu equipo podía hablar con ella.
- **Clave del servidor** (`secret.key`): aunque estuviera vacía o recortada, se
  usaba, y las claves de Mercado quedaban sin protección real. Ahora se avisa al
  arrancar y no se guardan hasta arreglarla; lo demás sigue funcionando.
- **Actualización en Windows:** la descarga tiene límites de tiempo y de tamaño.
- **Telemetría:** corregir un asiento ya no cuenta como crear otro. El reenvío
  interno (`/api/telemetry-ingest` y `/api/telemetry-enroll`, con
  `NEVERRED_SINK_LOCAL`) desaparece: desde la 2.11.0 lo hace un programa aparte.
- **API:**
  - `GET /api/data` responde `{data, etag}`, comprimido si se acepta, y `304` con
    `If-None-Match`. Usa el `etag` del cuerpo: un proxy que comprime cambia el de
    la cabecera, y el guardado siguiente salía como conflicto.
  - `POST /api/data/snapshots` admite `data`, para guardar en el historial una
    copia que no está en el servidor.
  - `user` lleva `remember`, `POST /api/ping` responde `quit_when_idle` y
    `/api/health` añade `backup` si hay copias automáticas.
  - Respuestas nuevas: `421` en el escritorio con otro `Host`, y `429` en la
    telemetría. Una cuenta con un identificador que no es texto da `400`, no `500`.
  - Con HTTPS la cookie se llama `__Host-nr_session`.

## v2.16.1 — Autoapagado, conflictos y teclado
No cambia la contabilidad, el formato de los datos, la base de datos ni la
telemetría.

- **Autoapagado del escritorio:** NeverRed ya no se apaga con su pestaña abierta
  detrás de otra. El navegador frena las pestañas ocultas y el servidor las daba
  por cerradas. Ahora la página avisa cuando se oculta y cuando se cierra, y el
  servidor se apaga unos 20 segundos después de cerrar la última. Si una página
  deja de dar señales sin despedirse (el navegador ha fallado o la ha congelado),
  espera 2 minutos, o una hora si estaba oculta; en macOS, «Salir» la cierra al
  momento. Suspender el equipo tampoco la apaga.
- **«Borrar todo» desde otro dispositivo:** un navegador que aún guardaba el
  libro lo volvía a subir solo y deshacía el borrado. Ahora pregunta qué copia
  conservar, y quedarse con el libro vacío pide confirmación.
- **Conflictos entre dispositivos:** al elegir «Mantener los míos», lo que había
  en el servidor pasa antes al historial, aunque ya hubiera una copia de esa
  hora. Si no se puede guardar, no se sobrescribe nada.
- **Cuentas en otros idiomas:** la bienvenida y los accesos rápidos buscaban las
  cuentas por su nombre en español. En inglés, por ejemplo, el saldo del banco
  iba a la caja y la transferencia proponía la misma cuenta en los dos lados.
  Ahora mandan el código del plan base y el tipo de la cuenta. Los asientos de
  apertura ya creados no se tocan: si el tuyo está mal, edítalo en el diario.
- **Importes ilegibles:** lo que el navegador no entiende como número (por
  ejemplo, `1e`) se trataba como una casilla vacía y la línea se descartaba sin
  avisar. Ahora se rechaza y se explica en los asientos, en la bienvenida y en
  los presupuestos.
- **Cerrar la sesión:** la contraseña se quedaba escrita en el acceso y un clic
  en «Entrar» volvía a abrir la cuenta. Ahora se borra al entrar y al salir, y no
  queda ningún diálogo abierto.
- **Pantalla de acceso:** recuperar la contraseña, «Trabajar sin conexión» y los
  avisos de sesión caducada o de datos dañados salían detrás de ella y no se
  veían.
- **Teclado y lectores de pantalla:** quitar, archivar o mover un elemento de una
  lista, «Mostrar más» y cambiar un límite de presupuesto ya no devuelven el foco
  al principio de la página.
- **Cuentas:** los botones de editar, archivar y eliminar responden también al
  pulsar sobre el dibujo.
- **Mercado:** con la sesión caducada y la interfaz en otro idioma ya no sale un
  error sin sentido.
- **Plantillas mensuales:** una fecha imposible en un fichero importado, como el
  año 1, ya no bloquea la aplicación.
- **API:** `PUT /api/data` con `If-Match` responde `409` si los datos se han
  borrado entretanto; antes los volvía a crear. `POST /api/data/snapshots` admite
  el motivo `conflict`, y `POST /api/ping`, los campos opcionales `hidden` y
  `closing`.

## v2.16.0 — Registro y servidor más seguros
No cambia la contabilidad, el formato de los datos, la base de datos ni la
telemetría. En la app de escritorio solo se nota en la actualización de Linux.

- **Registro del servicio público** (`NEVERRED_VERIFY_EMAIL=1`): son dos pasos.
  Primero solo se pide el correo; el enlace que llega abre el formulario con el
  nombre, la contraseña y las condiciones, y ahí se crea la cuenta. Antes,
  cualquiera podía registrarse con el correo de otra persona y su contraseña
  valía en cuanto esa persona confirmaba la cuenta. El correo de confirmación
  sale en el idioma de la pantalla, no siempre en español. Las cuentas sin
  confirmar de la 2.15 siguen valiendo: al abrir el enlace se elige otra
  contraseña.
- **API:** con confirmación del correo, `POST /api/register` solo usa `email` y
  `lang`, y `POST /api/verify` con `{token}` a secas ya no abre sesión: responde
  `{pending: true, email}`. Para crear la cuenta hay que enviar además `name`,
  `password` y `terms`. Sin confirmación (escritorio y servidores propios) no
  cambia nada.
- **Servidor detrás de un proxy:** el cuerpo de una petición rechazada o con la
  longitud ambigua ya no puede pasar por otra petición de la misma conexión. Lo
  que no se entiende de una sola manera (`Transfer-Encoding`, `Content-Length`
  repetido o no numérico, cabeceras mal formadas) se rechaza y cierra la
  conexión.
- **Memoria:** pedir un mismo fichero estático con rutas distintas (`//`, `./`)
  llenaba la memoria sin iniciar sesión. Ahora responden `404`.
- **Límites por IP:** entrar, registrarse, confirmar el correo, recuperar la
  contraseña y abrir la demo llevan cada uno su cuenta, así que agotar una no
  bloquea las demás. El tope de 5 cuentas nuevas al día se cambia con
  `NEVERRED_REGISTER_PER_IP_DAY`.
- **Actualización en Linux:** antes de instalar se comprueba que el paquete
  lleva dentro la versión anunciada, como ya se hacía en macOS y Windows. Una
  versión antigua con su firma auténtica ya no puede pasar por nueva.
- **Documentación:** detrás de Caddy, el puerto de Docker se publica solo en
  `127.0.0.1`. El README aconsejaba abrirlo a toda la red. Si tu servidor sigue
  aquel consejo, cámbialo.

## v2.15.1 — Inicio reordenado
No cambia la contabilidad, el formato de los datos, la API ni la telemetría.

- **Inicio:** el saludo y los accesos rápidos (nuevo asiento, cobrar sueldo,
  pagar gasto y transferencia) van arriba y, debajo, los avisos de copia de
  seguridad y de presupuestos. Cada aviso ocupa una columna de al menos
  320 px: en escritorio no llenan todo el ancho y en el móvil se apilan; sin
  ninguno visible, la fila desaparece. Siguen los indicadores y los gráficos.
- **Últimos asientos:** vuelven a media anchura, junto a la ecuación
  fundamental. Cada asiento muestra sus líneas de debe y haber, como en el
  diario, y un botón «Editar» que lo abre. «Ver el diario» no cambia.
- **Capturas:** Inicio en el README, en la web y en el manifiesto de la PWA.

## v2.15.0 — Diez idiomas
No cambia la contabilidad ni el formato de los datos exportados. La base de
datos añade una columna, la API acepta el idioma de la cuenta y la telemetría
mide el idioma y el país aproximado, por lo que se vuelve a pedir el
consentimiento.

- **Idiomas:** la aplicación, los textos legales y los correos están en
  español, galego, inglés, portugués (de Portugal), alemán, francés, italiano,
  japonés, chino (simplificado) y ruso. Por defecto se usa el idioma del
  navegador; se cambia en la pantalla de entrada o en el menú de la cuenta →
  Idioma, y la cuenta lo recuerda en los demás dispositivos. Números, fechas y
  meses siguen el idioma elegido. Lo que escribe el usuario (cuentas, asientos,
  descripciones) no se traduce, y el CSV exportado mantiene sus cabeceras y
  tipos en español porque es un formato de datos.
- **Textos legales:** la privacidad y las condiciones añaden el apartado
  «9. Idioma» (si una traducción difiere, vale el texto en español); la
  privacidad cuenta que se guarda el idioma de la cuenta y que la telemetría
  incluye el idioma y el país aproximado. El enlace a Telemetría ya no apunta
  al pie, sino al menú de la cuenta.
- **API:** `POST /api/register` acepta un `lang` opcional y `PUT /api/me`
  acepta `{lang}` con uno de los diez códigos (400 con cualquier otro).
- **Base de datos:** nueva columna `users.lang`, añadida al arrancar en las
  bases existentes; las cuentas que no la tienen siguen en español.
- **Telemetría:** nuevos eventos `idioma_<código>`, como mucho uno al día por
  cuenta, y el país aproximado, que el relay público deduce de la dirección IP
  de cada envío y pasa al monitor solo como código de dos letras, sin guardar
  ni registrar la dirección. `CONSENT_NOTICE` pasa a 3: quien había aceptado
  vuelve a ver el aviso y no se envía nada hasta que responda. El monitor y el
  relay de la rama `telemetry-monitor` deben desplegarse antes que esta
  versión.
- **PWA:** las tablas de idioma se guardan en la caché para usarse sin
  conexión y se piden primero a la red, como el resto de la aplicación; la
  caché admite 64 entradas.
- **Arreglo:** el aviso de consentimiento de la telemetría decía que se cambia
  en el pie; desde la 2.14.2 está en el menú de la cuenta.

## v2.14.3 — Gráficos nuevos y revisión de accesibilidad
No cambia la contabilidad, el formato de los datos, la API ni la telemetría.
Los gráficos nuevos se dibujan en el navegador, sin dependencias, y cada uno
tiene su alternativa en texto o en tabla.

- **Inicio:**
  - los cuatro indicadores pasan bajo el saludo (en 2×2 cuando hay avisos al
    lado) y cada uno dice cuánto ha cambiado desde el mes anterior, con flecha y
    palabras. El resultado del mes se compara con el anterior hasta el mismo
    día, no con el mes entero;
  - la copia de seguridad se avisa a la derecha del saludo, encima de los
    presupuestos;
  - nueva tarjeta «¿En qué se va el dinero?»: el gasto del mes por categoría,
    de más a menos, con la media de los tres meses anteriores hasta el mismo
    día como referencia;
  - la tasa de ahorro del mes, bajo el gráfico de ingresos y gastos;
  - «Últimos asientos» muestra una fila por asiento; al pulsarla se abre.
- **Informes:**
  - «Del ingreso al ahorro»: cascada del mes, de los ingresos a lo que queda,
    con su propio selector de mes;
  - tasa de ahorro de los últimos 12 meses (un mes sin ingresos no la tiene);
  - calendario del gasto diario de las últimas 26 semanas, con el importe del
    día al tocarlo y tablas de los días de más gasto y por semanas;
  - con un solo pasivo ya no se dibuja la línea de total encima de la misma
    línea.
- **Mayor:** abre la cuenta con más movimientos y muestra la evolución del
  saldo de los activos y los pasivos, con el valor del punto que se toca.
- **Presupuestos:** una raya marca la parte del mes que ya ha pasado, con una
  nota que explica que supone un gasto repartido por igual. Las cuentas sin
  límite ya no muestran una barra vacía.
- **Simuladores:** datos y resultados lado a lado en pantallas anchas; los
  resultados se quedan a la vista y se pueden recorrer con el teclado.
  «Calcular» pasa a ser un botón secundario, porque se recalcula solo.
- **Móvil:** los gráficos se dibujan al ancho de la pantalla, así que la letra
  ya no encoge, y se repintan al girarla. Las cuatro pestañas caben en una fila
  desde 390 px y, si no caben, el borde se difumina para indicar que la fila se
  desliza.
- **Accesibilidad:** las flechas de los cambios no se leen en voz alta, los
  gráficos nuevos tienen nombre y la raya del ritmo de presupuesto contrasta en
  los dos temas.
- **Interno:** Inicio suma ingresos y gastos en céntimos, con el mismo cálculo
  que los informes; los nombres de los meses salen de un solo sitio y se
  quitaron exportaciones sin uso.

## v2.14.2 — Navegación por pestañas, menú de la cuenta y simuladores completos
No cambia la contabilidad, el formato de los datos ni la API. La telemetría
añade un evento, `vista_presupuestos`.

- **Navegación:** cuatro pestañas: Inicio, Contabilidad, Presupuestos y
  Herramientas. Contabilidad agrupa Diario, Mayor, Cuentas e Informes, y al
  volver abre la última que usaste. Presupuestos deja de estar al final de
  Informes y tiene su propia pestaña.
- **Menú de la cuenta:** el botón de la cabecera muestra tu nombre y reúne lo
  que antes estaba en el pie y en el menú «Datos»: Cuenta (nombre, contraseña,
  sesiones y telemetría), Datos (exportar, importar e historial), las acciones
  que borran datos aparte y en rojo, y Salir. Se abre con Intro y Escape lo
  cierra. Las píldoras de sincronización y de cuadre siguen siempre a la vista.
  El pie queda en una línea con la versión, más los enlaces legales cuando
  existen.
- **Inicio:** los avisos de presupuesto ocupan el sitio de la ecuación, junto al
  saludo. La ecuación fundamental se une a la explicación de la doble partida,
  al final de la página.
- **Simuladores:**
  - el de préstamos admite capitalización (diaria, mensual, trimestral,
    semestral o anual), periodicidad de la cuota, carencia, comisiones de
    apertura y de amortización, amortizaciones parciales que reducen la cuota o
    el plazo, y cancelación total; calcula además la TAE;
  - el de rendimientos admite capitalización, frecuencia y momento de las
    aportaciones, subida anual, retiradas, comisión de gestión, impuesto e
    inflación;
  - los dos se recalculan solos al cambiar un dato y también con Intro, que
    antes no hacía nada. Son estimaciones y nunca llegan a la contabilidad.
- **Daltonismo:** los avisos de presupuesto dicen con una palabra visible si el
  límite está superado o cerca. La barra de un presupuesto superado lleva
  rayas. Las gráficas de Mercado mantienen el rojo y el verde y colorean
  también el área bajo la línea.
- **Cuentas ordenadas por código** en los desplegables del asiento, del Mayor y
  de la importación de CSV.
- **Telemetría:** abrir Presupuestos envía `vista_presupuestos` (desde la
  2.14.2). El panel lo cuenta solo con las instalaciones que ya lo envían; un
  monitor anterior lo descarta sin rechazar el lote. Contabilidad envía el
  evento de su subpestaña, como antes cada pestaña. Los simuladores cuentan una
  vez por sesión, porque ahora recalculan solos. No hace falta volver a pedir
  el consentimiento.
- **Pruebas:** 324 del backend, 269 del frontal, 44 del empaquetado de Windows
  y el recorrido e2e, en verde.

## v2.14.1 — Mayor en el móvil, pie ordenado y sin emojis
No cambia la contabilidad, el formato de los datos, la API ni la telemetría.

- **Mayor en el móvil:** cada movimiento se ve como una tarjeta (fecha y
  asiento; descripción; debe, haber y saldo). Ya no hay que desplazar la
  tabla para ver el saldo.
- **Pie:** tres filas. Arriba el aviso; en medio «Tu cuenta», con las acciones
  que borran datos aparte y en rojo; abajo, la versión y los enlaces legales.
- **Iconos:** los emojis de color pasan a ser iconos de trazo que siguen el
  tema, y puntos de color en los estados. El aviso de presupuesto dice además
  con palabras, para los lectores de pantalla, si está superado o cerca del
  límite: antes solo lo distinguía el color.
- **Pruebas:** 324 del backend, 234 del frontal, 44 del empaquetado de Windows
  y el recorrido e2e, en verde.

## v2.14.0 — Preparación para el servicio público
No cambia la contabilidad ni el formato de los datos y las exportaciones. La
app de escritorio y los servidores propios funcionan como antes: lo nuevo del
servicio público solo se activa con `NEVERRED_VERIFY_EMAIL=1`. El servicio no
se abrirá al público hasta la 3.0.0, que cifrará los datos de extremo a extremo.

- **PWA instalable** (`U-25`, `U-26`): icono opaco para iPhone, iconos de 192 y
  512 px (también adaptable) y capturas en el manifiesto.
- **Actualizaciones seguras** (`D-92`): una versión nueva solo recarga la
  página si no hay un diálogo abierto ni cambios sin guardar; si los hay, un
  aviso ofrece recargar. Instalada como app, pide almacenamiento persistente
  (`D-93`).
- **Cuentas** (`S-44`, `S-45`): con `NEVERRED_VERIFY_EMAIL=1`, el registro
  envía un enlace de confirmación que caduca a las 48 horas, responde igual
  exista o no el correo y admite 5 cuentas por IP y día. Exige SMTP y
  `NEVERRED_APP_URL` para arrancar. **API nueva:** `POST /api/verify`; el
  registro responde `202 {pending: true}` y el acceso, `403` con
  `code: "unverified"` mientras falte confirmar.
- **Cuota por libro** (`S-46`): `NEVERRED_USER_MAX_BYTES`. Por defecto, 5 MB en
  el servicio público y sin cuota en el resto. Un guardado mayor se rechaza
  con `413` (`code: "quota"`) solo si hace crecer el libro.
- **Demo por visitante** (`S-48`): cada visitante tiene su propia demo
  temporal, sin contraseña, que se borra a las 4 horas (`POST /api/demo`). La
  demo compartida desaparece.
- **Privacidad y condiciones** (`S-49`): `privacidad.html` y
  `condiciones.html` (borradores con datos por completar). En el servicio
  público, el registro exige aceptarlas y `POST /api/terms` acepta una versión
  nueva.
- **Cuentas inactivas** (`D-94`): `NEVERRED_INACTIVE_DAYS` (desactivado por
  defecto) avisa por correo y borra la cuenta 30 días después si nadie entra.
- **Claves de Alpha Vantage cifradas** en la base de datos (`S-47`), con una
  clave fuera de ella (`NEVERRED_SECRET_KEY` o `NEVERRED_SECRET_KEY_FILE`). Las
  claves guardadas se cifran solas al arrancar. **Si vuelves a la 2.13.1**,
  tendrás que introducir la clave de nuevo.
- **Operación** (`W-18`, `D-95`): como mucho un cálculo de contraseña por
  núcleo (503 si la espera pasa de 5 s); `/api/health` avisa con poco disco
  (`disk: "low"`, y 503 en el servicio público); `backup.py --verify`
  comprueba una copia; la espera de SQLite pasa de 5 a 30 s, porque ráfagas
  de guardados daban «database is locked». Guía nueva en
  `docs/ops/produccion.md`.
- **Navegadores y accesibilidad** (`U-27`, `U-13`): en Safari, Tab ya no se sale
  de los diálogos; con un diálogo abierto, el fondo queda inerte; Escape
  cierra la bienvenida; zonas táctiles de 24 px como mínimo. Lista de
  comprobación en `docs/ops/navegadores.md`.
- **Tema claro u oscuro:** sigue al del sistema y un botón de sol o luna
  (cabecera, acceso y páginas legales) cambia al otro y lo recuerda.
- **Revisión visual:** en el móvil, las cuentas del diario y del asiento ya no
  se parten letra a letra y el aviso de versión nueva usa todo el ancho; la
  casilla de telemetría va junto a su texto; la subpestaña activa se distingue
  en los dos temas; bordes más visibles en el tema claro. El CSS se reorganiza
  sin cambiar ningún estilo calculado.
- **Base de datos:** columnas nuevas en `users` (`email_verified`,
  `terms_version`, `terms_at`, `last_active`, `inactive_warned`) y tabla
  `email_verifications`. Se crean solas al arrancar; las cuentas existentes
  cuentan como confirmadas.
- **Pruebas:** 324 del backend, 230 del frontal, 44 del empaquetado de Windows
  y el recorrido e2e, en verde.

## v2.13.1 — Revisión visual
No cambia la contabilidad, el formato de los datos ni las exportaciones.

- **Gráficos:** los ejes usan valores redondos (0, 5.000, 10.000…) en lugar de
  tercios exactos; el rótulo del primer mes ya no pisa al segundo; solo se
  dibuja el último punto de cada serie (el resto aparece al pasar el puntero);
  el gráfico de Inicio tiene escala y su tarjeta ya no se estira (`U-21`).
- **Miles:** los importes de cuatro cifras también llevan punto («1.016,54 €»),
  como los demás (`U-21`).
- **Asientos:** en Diario e Inicio, Debe y Haber van en columnas fijas con
  cabecera y quedan alineados entre asientos (`U-20`). Con ratón, Editar,
  Duplicar, Mensual y Eliminar aparecen al pasar por encima o al llegar con el
  teclado; en pantallas táctiles siguen siempre visibles (`U-24`).
- **Nuevo asiento:** el formulario ya no se abre en rojo con «Debe ≠ Haber», y
  cada error marca solo los campos a los que se refiere (`U-22`).
- **Cabecera:** Exportar, Importar e Historial pasan al menú «Datos»; en el
  móvil las pestañas ocupan una sola fila desplazable (`U-23`).
- **Diario:** los filtros de fecha tienen las etiquetas «Desde» y «Hasta», el
  buscador ya no corta su texto y «Mes siguiente» se ve desactivado cuando lo
  está (`U-23`).
- **Cuentas:** dos columnas, con botones del tema que no se salen de la fila
  (`U-24`).
- **Pie:** «Eliminar mi cuenta» y «Borrar todo» van aparte y en rojo (`U-23`).
- **Telemetría:** el aviso de consentimiento dice lo mismo, en forma de lista.
- **Acceso:** la pestaña «Iniciar sesión» ya no invita a registrarse.

## v2.13.0 — Telemetría ampliada, con nuevo consentimiento
No cambia la contabilidad ni el formato de los datos y las exportaciones.

- **Telemetría ampliada:** con tu permiso, además de qué funciones se usan, se
  registran como recuentos:
  - los errores al guardar o importar, solo su tipo;
  - lo que tardan la carga y el guardado, por tramos;
  - la primera vez que una cuenta crea una cuenta contable o un asiento,
    exporta una copia o completa la bienvenida;
  - el uso de los simuladores, el mercado, los filtros, el balance en CSV, el
    archivo de cuentas y las plantillas recurrentes;
  - el modo de instalación, la versión principal del sistema, cuántas cuentas
    abren la app cada día y el tamaño del libro por tramos (hasta 100, hasta
    1000 o más asientos).
  Nunca importes, textos, nombres, correos ni mensajes de error. Los asientos
  de la demo se cuentan también aparte.
- **Nuevo consentimiento:** el texto cambia (`CONSENT_NOTICE` 2). Quien había
  aceptado vuelve a ver la pregunta y, hasta que responda, no se registra ni
  se envía nada suyo.
- **Receptor:** un monitor anterior rechaza el lote entero si trae un evento
  que no conoce, así que **hay que actualizar el monitor antes que la app**.
  El monitor nuevo descarta esos eventos sin rechazar el lote.
- **API:** `POST /api/telemetry` responde 400 si el navegador envía un evento
  que solo pone el servidor (modo, sistema, libro, cuentas activas).
- **Base de datos:** tabla nueva `telemetry_milestones` (se crea sola al
  arrancar; se borra con la cuenta y al retirar el consentimiento).

## v2.12.0 — «Borrar todo» con red, copias automáticas y cambio de nombre
No cambia la contabilidad ni el formato de los datos y las exportaciones.
Resuelve los hallazgos de la auditoría de la 2.11.0.

- **Borrar todo:** pide tu contraseña y deja una versión «Antes de borrar
  todo» en el historial, que puedes restaurar si te arrepientes. **Cambia la
  API:** `DELETE /api/data` exige ahora `{"current": "<contraseña>"}`
  (403 si no es correcta).
- **Cambiar nombre:** botón en el pie y `PUT /api/me {name}`. El nombre que
  escribes en la bienvenida ya se guarda; antes se perdía al volver a entrar.
- **Copias automáticas:** con `NEVERRED_BACKUP_DIR`, el servidor hace una copia
  de la base de datos al día y conserva las 14 últimas. El README explica cómo
  sacar la copia del volumen en Docker. Las copias de una base en WAL ya no
  dejan un fichero `-shm` sobrante.
- **Actualizaciones:** en macOS y Linux, si falla la instalación de una
  actualización se avisa con una ventana, como en Windows.
- **Demo:** ya no hereda el consentimiento de telemetría ni los eventos del
  visitante anterior, y recupera su nombre en cada visita.
- **Telemetría:** una línea `NEVERRED_TELEMETRY_SINK=` vacía en
  `telemetry.conf` quita el destino del paquete.
- **Servidores públicos:**
  - como mucho 3 correos de recuperación por cuenta cada 10 minutos;
  - las direcciones IPv6 cuentan por red /64, y una tabla de límites llena
    olvida la IP más antigua en vez de bloquear a todos;
  - con `NEVERRED_TRUST_PROXY` vale el último valor de `X-Forwarded-For`;
  - el tope global del historial ya no borra la última versión de otros
    usuarios;
  - sin SMTP, el registro ya no guarda la dirección de correo, y el correo
    de recuperación dice el plazo real.
- **Datos:** una marca de mes imposible en una plantilla recurrente (mes 13 o
  00) se rechaza al guardar y se repara al cargar, sin bloquear a nadie.
- **Código:** la validación está en `validation.py`; las rutas de cuenta, en
  `routes_auth.py`, con `ratelimit.py`, `auditlog.py` y `mail.py`; y
  `server.py` despacha con una tabla de rutas. El CI comprueba que el contrato
  de telemetría es idéntico al de la rama `telemetry-monitor`.

- **Tests:** backend 261, frontal 190 y selftest de Windows 43: **494 en
  total**, todas en verde, más el recorrido en Chromium.

## v2.11.0 — el monitor de telemetría se desarrolla aparte
No cambia la contabilidad, los datos, las exportaciones, la interfaz ni lo que
se envía con la telemetría.

- **Monitor de telemetría:** el receptor (`telemetry_sink.py`) y su relay
  independiente (`telemetry_relay.py`) salen de `main` y se desarrollan en la
  rama `telemetry-monitor`, con su historial y sus pruebas. La app conserva
  todo su lado: consentimiento, envío, firma Ed25519 y el relay integrado.
- **Docker:** la imagen ya no incluye el monitor, que nunca se usaba desde
  ella. Si alguien lo arrancaba desde la imagen, ahora debe hacerlo desde la
  rama `telemetry-monitor`.
- **Pruebas:** el envío de la app se prueba de punta a punta contra un receptor
  de prueba con el mismo contrato que el monitor, que también comprueba la
  firma. Las pruebas del propio monitor están en su rama.
- **Documentación:** `docs/ops/telemetry.md` describe el lado de la app y remite
  a `telemetry-monitor` para el panel, las copias y el despliegue.

- **Tests:** backend 247, frontal 184 y selftest de Windows 42: **473 en
  total**, todas en verde, más el recorrido en Chromium. Las 42 pruebas que
  solo cubrían el monitor siguen en su rama, donde pasan.

## v2.10.2 — el aviso de actualización se ve bien en todas las plataformas
Versión de mantenimiento. No cambia la contabilidad, los datos, las exportaciones
ni la interfaz.

**Al actualizar desde la 2.10.1 en macOS** puede salir todavía el aviso antiguo,
con letras raras en las notas: es el de la versión que tienes. «Instalar»
funciona igual y desde esta versión ya se ve el nuevo.

- **macOS:** el aviso de actualización es una ventana nativa del sistema. El de
  antes usaba el Tk del Python de Apple, que en macOS recientes se cerraba de
  golpe («Python se ha cerrado inesperadamente»), y el aviso de respaldo
  mostraba las tildes rotas («Versi√≥n»).
- **Linux:** sin `python3-tk`, el aviso sale con zenity o, en KDE, con kdialog.
  Antes un `&` o un `<` en las notas estropeaban el de zenity, y sin zenity
  solo había un mensaje en la consola.
- **Windows:** si el aviso no se puede abrir, se pregunta con el cuadro de
  mensajes de Windows. Antes contaba como «Más tarde» y no se veía nada.
- **Notas en el aviso:** se muestran como texto limpio, sin los símbolos de
  formato (`##`, `**`…), y la versión sin la «v» de la etiqueta.
- **Iconos:** el de macOS ya no tiene esquinas blancas y tiene el tamaño de los
  demás iconos del sistema. En Windows, el programa, el actualizador y el
  instalador llevan por fin el icono de NeverRed.
- **CI:** el aviso se abre de verdad en macOS, Linux y Windows en cada prueba, y
  se comprueba que el icono de macOS es transparente.

- **Tests:** backend 288, frontal 184 y selftest de Windows 42: **514 en
  total**, todas en verde, más el recorrido en Chromium.

## v2.10.1 — limpieza tras actualizar en Windows y notas de la versión corregidas
Versión de mantenimiento. No cambia la contabilidad, los datos, las exportaciones
ni la interfaz.

**Desde la 2.9.x en Windows y Linux:** instala esta versión a mano una vez, igual
que con la 2.10.0. Los datos se conservan. Desde la 2.10.0 se actualiza sola.

- **Windows:** al actualizar se reintenta el borrado de la versión antigua. Si
  Windows retenía algún fichero, la carpeta se quedaba hasta la siguiente
  actualización.
- **Docker:** el comando de las notas de la versión pedía una imagen que no
  existe (`:vX.Y.Z`); la correcta no lleva la «v».
- **Notas de la versión:** enlazan al historial de su propia etiqueta y no al de
  `main`, que cambia con el tiempo (W-08, en parte).
- **CI:** si Chrome no responde al arrancar se abre otra vez, y la prueba de
  Windows espera a que el aviso tenga texto. Antes podían frenar una publicación
  sin que hubiera un fallo en la app.

- **Tests:** backend 283, frontal 184 y selftest de Windows 37: **504 en
  total**, todas en verde, más el recorrido en Chromium.

## v2.10.0 — importaciones seguras, cifras exactas y mercado sin sorpresas
Corrige 28 de los 29 fallos que quedaban pendientes de la auditoría; el otro
(W-08) solo afectaba si `main` pasaba a ser la app nativa. Corrige también los
hallazgos de una segunda auditoría, hecha antes de publicar. No cambia el formato
de los datos (`schema_version: 2`) y las exportaciones siguen siendo
intercambiables con la 2.9.1.

**Qué notarás al actualizar:**

- **Windows y Linux, desde la 2.9.x:** instala esta versión a mano una vez. El
  actualizador de esas versiones no termina el cambio en Windows (D-67) y en
  Linux tu icono seguiría abriendo la antigua (D-68). Los datos se conservan.
- **Recurrentes:** si faltan meses por generar, se muestran y eliges si crear
  todos o solo el mes en curso. Antes se perdían sin avisar (D-73).
- **Escape** pregunta antes de descartar un formulario con cambios (U-12).
- **Balance de un mes:** incluye todo lo anterior a ese mes, no solo sus
  movimientos. Las cifras de un mes pasado cambian respecto a la 2.9.x (D-41).
- **Simulador de préstamos:** el total es exactamente el capital más los
  intereses del cuadro. Puede variar unos céntimos (D-64).
- **Importar** una copia necesita conexión con el servidor: sin ella no se puede
  guardar antes una copia de lo que tienes (D-51).
- **Extractos del banco:** las filas dudosas se descartan y se explican, en vez
  de importarse con una cifra adivinada (D-47).
- **Datos antiguos** que las reglas actuales no admiten se corrigen al entrar,
  con un aviso y sin tocar ningún importe (D-63).
- **Aviso de copia:** quien nunca ha exportado en una cuenta creada antes de la
  2.10.0 puede tardar hasta 30 días en verlo, porque el alta anotaba una
  exportación que no existió (D-55).

**Cifras e informes**

- «Hoy» y los meses usan la zona horaria de tu equipo, no UTC (D-42).
- Los asientos del mismo día salen siempre en el orden en que se crearon
  (D-43).
- Los presupuestos avisan con el porcentaje exacto, igual en Inicio y en
  Informes (D-44). No admiten límites negativos ni con más de dos decimales, y se
  quitan si la cuenta deja de ser de gasto (D-45).
- Generar los recurrentes dos veces, o con el reloj atrasado, no los duplica
  (D-40).
- Las cuentas archivadas se ven y se pueden restaurar (D-46).
- Un asiento antiguo sin descripción ya no rompe la búsqueda (D-63).

**Importar y exportar**

- **Copias:** antes de sustituir nada se enseña un resumen y se pide
  confirmación; se conserva la divisa, se exige la unidad de los importes y cada
  fallo tiene su mensaje (D-50 a D-53, S-19).
- **CSV del banco:** se reconocen la codificación, el separador, las columnas y
  los formatos de importe y fecha. Los posibles duplicados salen sin marcar
  (D-47, D-48, D-49).
- **Balance en CSV:** lleva coma decimal y marca de codificación, como espera
  una hoja de cálculo en español (D-54), y un texto que empiece por `=` no se
  ejecuta como fórmula (S-14).

**Mercado y simuladores**

- Cada fallo de Alpha Vantage dice su causa: clave, símbolo, plan de pago,
  límite por minuto, cuota diaria o conexión (D-58). Los precios que no son
  mayores que cero se ignoran (D-59).
- Todos los valores caducados se renuevan, de uno en uno (D-60), y lo que falla
  se puede reintentar o quitar. Máximo: 20 valores; quien tenga más los conserva
  (D-61).
- Los simuladores piden el interés en vez de suponer un 0 % y avisan si el
  resultado es desmedido (D-64).

**Uso**

- Gráficos con colores que se distinguen con daltonismo: ingresos en azul y
  gastos en naranja. Desde la sexta cuenta se agrupan como «Otras cuentas»
  (U-09).
- Los enlaces de Mercado y del acceso se leen también en el tema oscuro.
- La bienvenida solo aparece la primera vez (U-08).
- «↻ Mensual» avisa si la plantilla ya existe, el límite de un presupuesto usa tu
  divisa y eliminar la cuenta solo culpa a la contraseña si es la causa (U-10).
- Este historial recupera las 22 versiones que faltaban (W-07).

**Datos**

- Un libro que ya no cabe en el navegador no pierde asientos al recargar, y la
  app avisa de que no habrá copia sin conexión (D-66).
- Con un conflicto entre dos equipos sin decidir, editar y recargar ya no pisa los
  datos del otro: se vuelve a preguntar (D-81).
- El diagnóstico detecta todo lo que el servidor rechazaría (D-71) y la copia de
  seguridad nunca se borra a sí misma ni pisa otra (D-72).
- Dos avisos a la vez se muestran uno detrás de otro (D-69), y las acciones que
  fallan lo dicen (D-70).

**Móvil y accesibilidad**

- Ninguna vista se sale de la pantalla a 320 px (U-11). Todos los controles tienen
  nombre para un lector de pantalla (U-13) y las subpestañas se manejan con las
  flechas (U-14).
- **Mayor:** número de asiento, descripción y contrapartida en su columna (U-15),
  cuentas archivadas (U-16) y los 200 últimos movimientos, con un botón para ver
  los anteriores (D-76).
- Los gráficos se leen en el tema claro (U-17) y la bienvenida ya no propone saldos
  inventados (U-18). La app abre sin conexión también tras cerrar sesión (D-75).

**Si alojas tu propio servidor**

- Cambios que pueden requerir algo de tu parte:
  - El certificado del servidor de correo se comprueba; para una autoridad propia
    está `NEVERRED_SMTP_CA` (S-25).
  - Con TLS a medias o sin el fichero, el servidor no arranca (S-27).
  - Las escrituras que lanza otra web reciben un 403. Los programas que no son un
    navegador no cambian (S-33).
  - Tras un proxy HTTPS de confianza, la cookie lleva `Secure` (S-28).
- Acertar una contraseña ya no borra los fallos anteriores, y hay un límite por
  cuenta (S-22, S-31). Una conexión callada no bloquea el servidor (S-23) y hay un
  máximo de 256 a la vez (S-34).
- La demo borra lo del visitante anterior (S-24). Se puede desactivar con
  `NEVERRED_DEMO=0`, y cerrar el registro con `NEVERRED_REGISTRATION=0`.
- El enlace de recuperación no queda en los registros (S-26) ni delata si una cuenta
  existe (S-32). Un JSON que no es un objeto ya no da un error 500 (D-74).
- La cuota de Alpha Vantage se cuenta por clave y los restos se limpian (D-79). El
  contenedor se marca sano también con TLS u otro puerto (D-78).
- **Monitor de telemetría:** no se puede sustituir la clave de una instalación ya
  aprobada (S-29) y rechaza los datos imposibles (S-30). Hay que volver a
  desplegarlo.

**Paquetes y publicación**

- **Actualizaciones en Windows:** si una falla, se avisa y se vuelve a ofrecer
  (D-83); la versión portable ya no deja abierta una consola que bloqueaba las
  siguientes (D-84), y no se puede cerrar por error otro programa (D-82).
- Si el puerto está ocupado por otro programa, la app lo dice en vez de abrirlo
  (D-77). En macOS avisa si falta Python 3 (W-11).
- Una versión solo se publica si pasan todas las pruebas, y primero como borrador
  (W-12). El CI añade el recorrido en un navegador, Docker, Python 3.9 (W-13) y
  actualizaciones completas con paquetes reales en Windows y Linux.
- `server.py` se divide por temas, sin cambiar rutas (D-80).

- **Tests:** backend 282, frontal 184 y selftest de Windows 37: **503 en
  total**, todas en verde, más el recorrido en Chromium.

## v2.9.2 — guardado fiable, privacidad de la telemetría y cuentas archivadas
Publicado el 2026-12-16. Versión de mantenimiento que corrige 22 fallos de
pérdida de datos, seguridad y privacidad. No cambia el formato de los datos
(`schema_version: 2`) ni el de las exportaciones. Al arrancar se añade sola una
columna a la base de datos (`telemetry_consent.notice`).

**Qué notarás al actualizar:**

- Si habías aceptado la telemetría, se te vuelve a preguntar: el texto anterior
  no decía que los datos pueden salir de tu equipo. Hasta que respondas no se
  registra ni se envía nada tuyo, y se borran de tu servidor los eventos
  guardados.
- Cada importe admite como máximo 9.999.999.999.999,99. Si ya tenías uno mayor,
  se conserva y la app lo señala al entrar, pero no se pueden guardar cambios
  hasta corregirlo.
- Los asientos a los que la 2.9.1 ya cambió la cuenta al editarlos (`D-39`) no
  se pueden detectar, porque siguen cuadrados. Si editaste asientos con cuentas
  archivadas, revísalos.

**Guardado y pérdida de datos**

- **Sincronización:** ya no se pierde un asiento al recargar justo después de
  guardarlo, los cortes de red se reintentan solos y la app deja de entrar en
  conflicto consigo misma si el servidor tarda (D-34, D-35, D-36).
- **Cerrar sesión** avisa si hay cambios sin sincronizar, en vez de borrarlos
  (D-33).
- **Guardados bloqueados:** las plantillas mensuales nuevas, el asiento de
  apertura con más deudas que dinero, borrar una cuenta usada por una plantilla
  y las fechas imposibles del CSV ya no impiden guardar todo lo demás (D-29 a
  D-32). Si el servidor rechaza los datos, la app dice qué elemento falla.
- **Datos dañados:** se explican y se ofrece restaurar la última versión válida
  del historial; antes se mostraban como una contabilidad vacía (D-37).
- **Importar** un archivo no válido ya no cambia nada, y hacerlo con la sesión
  caducada no deja cuentas a la vista (D-38, S-18).

**Exactitud contable**

- Editar o duplicar un asiento con una cuenta archivada conserva la cuenta;
  antes pasaba a la primera de la lista sin avisar (D-39).
- Los asientos ya no guardan un campo interno del formulario (`invalid`).

**Seguridad y privacidad**

- **Importes:** solo se admiten cifras normales con dos decimales como máximo.
  Una petición pequeña con un número enorme ya no bloquea el servidor (S-13,
  D-62).
- **Telemetría:** sin el permiso de alguien de la instalación no se crea
  identificador ni clave, ni se contacta con el receptor (S-15). El interruptor
  solo cambia si el servidor lo confirma (S-16). Los textos explican qué se
  envía, a quién y con qué identificador (S-17).
- **Envíos:** un lote que el receptor rechaza se descarta en vez de bloquear los
  siguientes (D-56, D-57). El monitor reconoce `iOS` (D-65).
- **Eliminar la cuenta** borra también el correo de los accesos fallidos (S-20).
- **Compilar el proyecto** ya no incluye un destino de telemetría: se indica con
  `NEVERRED_BUILD_SINK` (S-21).

- **Tests:** backend 236, frontal 103 y selftest de Windows 28: **367 en
  total**, todas en verde.

## v2.9.1 — panel de telemetría plegable, ordenable y con copias
Publicado el 2026-12-14. Mejora solo el monitor local de telemetría
(`backend/telemetry_sink.py`): no cambia el esquema de la base de datos, el
contrato de la API de la app, la telemetría que envía el cliente ni el
frontal. No requiere migración ni invalidación de caché del service worker.

- **Fichas colapsables:** las cuatro secciones de datos pasan a `<details>`
  nativos abiertos por defecto, con `<summary>` enfocable, indicador `▸`,
  foco visible y respeto a `prefers-reduced-motion`. Sin JavaScript.
- **Versión del panel:** el pie muestra `PANEL_VERSION` y
  `/api/sink-summary` la publica como `panel_version`, para saber qué código
  está desplegado sin abrir el módulo.
- **Listados ordenables:** funciones, versiones y plataformas se ordenan por
  nombre, total o porcentaje con enlaces GET (`sort_event`, `sort_version`,
  `sort_platform`); las instalaciones, por nombre o actividad reciente
  (`sort_install`). El estado activo se anuncia con `aria-current` y una
  flecha, el enlace conserva el resto de parámetros, el orden es compartible
  por URL y un valor inválido cae al orden por defecto. La tarta y sus
  colores no cambian; las barras se escalan sobre el máximo real.
- **Exportación completa:** `GET /api/sink-export` descarga como adjunto un
  JSON `neverred-sink` v1 con todos los lotes, identidades y estadísticas
  (no solo las 100 instalaciones visibles), en orden determinista y con
  `Cache-Control: no-store`. No incluye tokens, pero sí identificadores
  seudónimos y claves públicas.
- **Importación aditiva:** `POST /api/sink-import` acepta fichero,
  contenido pegado o API JSON, siempre con token CSRF y las mismas defensas
  de loopback y origen que el resto del panel. Solo añade: nunca sobrescribe
  lotes, estadísticas ni estados existentes, y reimportar la misma copia no
  duplica nada. Valida la copia completa antes de escribir, escribe en una
  transacción con rollback y limita el cuerpo a 8 MiB, los lotes a 200 000 y
  las identidades/estadísticas a 20 000. Las identidades importadas quedan
  siempre pendientes de aprobación manual. El panel muestra el resumen de lo
  añadido y de lo ya existente.
- **Tests:** backend 217, frontal 74 y selftest de Windows 28: **319 en
  total**, todas en verde.

## v2.9.0 — integridad contable, snapshots y accesibilidad
Publicado el 2026-12-13. Cierra el ciclo de la auditoría 2.8.0 con las
correcciones de bajo riesgo, la contabilidad en céntimos, el frontal ESM,
el historial de versiones y la accesibilidad AAA. La API mantiene el
contrato decimal con dos cifras y las bases 2.8.0 siguen abriendo: la
migración a céntimos es opcional (`backend/migrate_data.py`) y, al guardar,
los datos se reescriben ya en el formato 2. Abrir `index.html` como archivo
local deja de funcionar: la app debe servirse por HTTP (lanzador, Docker o
`backend/server.py`).

- **Correcciones de bajo riesgo (S-09, S-10, U-06, U-07, W-03, W-05,
  W-06):** contexto Docker sin bases ni secretos, CI también en ramas de
  desarrollo con selftest y comprobaciones estáticas, contraste AAA en el
  tema claro, notas de release publicadas solo en loopback, foco atrapado
  en el acceso y restaurado al cerrar los modales, `.tmp` de backup en
  `0600` y variables de sesión documentadas.
- **Contabilidad en céntimos (D-11, D-12, RC-43):** los importes se
  guardan como enteros de céntimos con `schema_version: 2`; la API sigue
  devolviendo decimales y el export v2 se puede importar en 2.8.0. Se
  rechazan importes con más de dos decimales e IDs de asiento o recurrente
  duplicados. `backend/diagnose_data.py` y `GET /api/diagnose` permiten
  revisar los datos sin escribir.
- **Migración explícita:** `backend/migrate_data.py` hace dry-run por
  defecto, exige `--apply`, crea y verifica una copia previa, migra cada
  usuario en su transacción y pregunta los subcéntimos y descuadres uno a
  uno; nunca redondea solo y deja intacto lo que no puede resolver.
- **Frontal ESM (A-04):** `app.js` queda como raíz de composición y la
  lógica se reparte en 21 módulos (`js/core`, `js/views`, `js/data` y
  `js/ui`), con `js/main.mjs` como entrada. `/js/` se sirve con el MIME
  correcto, el service worker precarga la carcasa completa y hay fallback
  sin HTML. Se retira la apertura por `file://` y el CORS `Origin: null`.
- **Historial de versiones (P-F2):** `data_snapshots` guarda copias en el
  servidor: una automática como mucho cada hora y otra explícita antes de
  importar. La restauración exige `If-Match`, guarda el estado actual y
  devuelve un ETag nuevo; cada copia se puede descargar en JSON decimal.
  Se conservan 20 copias y 5 MB por usuario (64 MB globales), con poda de
  las más antiguas. «Borrar todo» usa `DELETE /api/data` atómico y vacía
  datos e historial juntos.
- **Accesibilidad AAA (P-F6):** gráficos con nombre accesible, canvas
  decorativos con los datos equivalentes en tablas, cabeceras `scope` y
  `aria-label` en las tablas, errores de formulario con
  `aria-describedby`/`aria-invalid`, diálogos descritos, utilidad
  `.sr-only` y `prefers-reduced-motion` para desactivar animaciones.
  Queda pendiente la validación manual con VoiceOver/NVDA y en la app
  empaquetada.
- **Empaquetados (macOS, Linux y Windows):** los tres scripts copian
  `money.py` e `integrity.py`, que el servidor importa desde la fase de
  céntimos; sin ellos el paquete arrancaba y fallaba con
  `ModuleNotFoundError`. `backend/tests/test_packaging.py` importa `server`
  con exactamente los módulos declarados por cada script y falla si una
  lista se queda corta. Este fix llegó después del primer tag: `v2.9.0` se
  recreó sobre el árbol corregido.
- **Tests:** backend 203, frontal 74 y selftest de Windows 28: **305 en
  total**, todas en verde.

## v2.8.0 — integridad, endurecimiento y accesibilidad
Publicado el 2026-12-08. Cierra las tres fases del plan de la auditoría de
la 2.7.0 (P1/P2/P3) sin cambios de contrato de API ni de formato de datos.
Las bases 2.7.0 siguen abriendo, pero **la migración de sesiones invalida
las sesiones abiertas**: hay que volver a iniciar sesión una vez.

- **Escritura contable atómica (D-01):** columna `user_data.etag` y `PUT`
  condicional (`UPDATE … WHERE etag=?` + `rowcount`), con migración,
  backfill y ruta de reparación; dos guardados simultáneos ya no se pisan
  (uno recibe `409`). Test con 5 hilos.
- **Migración del sink segura (D-02):** solo migra si faltan `hour` o
  `platform`, conserva el detalle horario y recupera la tabla huérfana.
- **Copias locales protegidas (D-03/D-04):** un fallo de sincronización
  marca los datos como `pending` y un `401` no borra la copia local; tras
  reautenticar se pide decisión en lugar de perder cambios.
- **Monitor de telemetría solo local (S-01, S-02):** el panel exige `Host`
  e IP de origen de loopback; `X-Forwarded-For` solo se acepta desde
  loopback.
- **Fronteras de la telemetría (S-03, S-04, S-07):** lista blanca de
  `install_id`, `telemetry.conf` con `0600` en el lanzador y `compose.yaml`
  publicado en `127.0.0.1`.
- **Forward de telemetría sin pérdidas (D-05/D-09/D-10):** cursor por
  `id` y hora completa, reparación de `last_seen=0` y troceo de backlogs
  grandes por horas completas (≤500 agregados por envío).
- **Importación honesta (D-07):** distingue éxito, fallo y modo sin red, y
  avisa cuando los datos quedan solo en el navegador.
- **Sesiones con hash y HSTS (S-06, S-08):** en la BD solo se guarda el
  SHA-256 del token de sesión; `Strict-Transport-Security` se envía únicamente
  con TLS activo. **Las sesiones existentes se invalidan al migrar.**
- **Validación estricta (D-08):** se rechazan IDs de cuenta duplicados,
  `seq` que no sea entero positivo y divisas que no sean 3 letras mayúsculas.
- **Dashboard del sink acotado (R-02/R-03):** agregados calculados en SQL,
  índice sobre `telemetry_events(ts)` y listado de instalaciones limitado a
  las 100 más recientes con el total real.
- **Accesibilidad (U-01/U-02/U-03/U-04/U-05):** pestañas con patrón ARIA y
  teclado, estado de sincronización con `aria-live`, enlace «saltar al
  contenido», títulos en todos los diálogos y modal propio con campo de
  contraseña en lugar de `prompt()`.
- **Documentación (S-05, R-01, W-02, A-01/A-02):** se documenta la clave de
  mercado en claro y las copias de seguridad, la sincronización del blob
  completo, la rama `docs` y los ejemplos de versión con `X.Y.Z`; el
  workflow de release ejecuta las cinco suites.
- **Tests:** backend 106 (5 suites), frontal 45 y selftest de Windows 28:
  **179 en total**, todas en verde.

## Sin release (en `main`, sin etiquetar) — 2026-10-28

- **Monitor de telemetría: aprobación desde Safari.** El botón «Aprobar» del
  panel devolvía «Solicitud cruzada rechazada.» en Safari (modo privado),
  porque ese navegador manda `Origin: null` o un `Origin` sin puerto al
  enviar el formulario; la defensa anti-CSRF lo trataba como origen
  cruzado. `_misma_origen()` ahora tolera ambos casos cuando el `Host` es
  loopback y el token CSRF es válido (la barrera principal sigue siendo el
  token; el DNS-rebinding queda cubierto por la defensa de `Host`). La
  protección contra orígenes cruzados reales y el rebinding siguen activas
  (tests `test_05`/`test_06` en verde). No cambia el protocolo ni los datos;
  basta re-copiar `telemetry_sink.py` en
  `~/Library/Application Support/NeverRed-monitor/` y hacer
  `launchctl bootout`/`bootstrap`.

## v2.7.0 — consolidación tras la auditoría 2.6.9
Publicado el 2026-10-26. Esta versión recoge en un solo carril los tres
lotes (P0/P1/P2/P3) de la auditoría de la 2.6.9: seguridad y carreras en
el registro, higiene con impacto en el mercado y el borrado, y acabados
de usabilidad (modales propios, cabecera `Server:` discreta, tope del
registro interno). Sin migración de datos: las bases 2.6.9 siguen
funcionando tal cual (con una limpieza de índice automática al arrancar).

- **Registro robusto ante carreras (500 → 409):** el `IntegrityError` del
  índice UNIQUE del email ya no escapa como «Error interno.» cuando dos
  peticiones se cruzan (check-then-insert). Mismo 409 y mismo mensaje que
  el check secuencial. Blindaje idéntico aplicado al usuario demo
  (`/api/demo`) y al enrolamiento del monitor (`_enroll`), que es público
  vía funnel. `market_add` no lo necesitaba (ya usaba
  `ON CONFLICT(user_id, symbol) DO NOTHING`).
- **Panel del monitor blindado (anti-CSRF + anti-DNS-rebinding):** el
  dashboard de `telemetry_sink.py` (útil solo-lógicamente local) ahora
  exige, en sus tres rutas de control (panel, `/api/sink-summary` y
  `/api/sink-identity`):
  1. `Host` de loopback (mata el rebinding);
  2. `Origin`/`Referer` propios si el navegador los manda (rechaza
     formularios cruzados; el CLI sin navegador sigue admitido);
  3. token anti-CSRF (TTL 1 h, no de un solo uso: el panel comparte el
     token entre los formularios de la misma página), imprimido en el
     HTML como campo oculto y devuelto por `/api/sink-summary`.
  El aprobado por CLI pasa a dos pasos (comando listo en
  `docs/ops/telemetry.md`).
- **Cabeceras de privacidad en toda respuesta:** `Referrer-Policy:
  no-referrer` y `Permissions-Policy`
  `camera=(), microphone=(), geolocation=()`, inyectadas en un punto
  único (`end_headers()`) que cubre API, estáticos, OPTIONS y passthrough
  de relay, tanto en `server.py` como en `telemetry_sink.py`.
- **Tests:** backend 73 → 82 (carrera con 8 hilos; cabeceras en
  HTML/JSON/OPTIONS; 9 pruebas nuevas de defensas del panel). Frontal 42
  y selftest Windows 27 intactos.

### Lote P2 — higiene con impacto (2026-10-25)

- **Mercado honesto ante fallos de red:** un timeout o caída de Alpha
  Vantage ya no consume cuota del día, y ya no responde **404 «No se encontró el
  ticker»** (mentiroso): responde 429 «Alpha Vantage no responde…».
  `datetime.utcnow()` (deprecado en 3.12+) sustituido por
  `datetime.now(timezone.utc)`.
- **Borrar la cuenta deja cero estela en el registro interno:** `DELETE
  /api/account` anonimiza las filas de `audit_log` del usuario (el email
  del «register» incluido) conservando solo el contador de hechos.
- **Preflights CORS cacheados:** `Access-Control-Max-Age: 86400` — el
  navegador deja de repetir miles de preflights al día.
- **ETag más correcto:** la comparación de validadores débiles usa el
  prefijo real `W/` (el `lstrip` anterior casara cadenas imposibles como
  `WoW/…`).
- **Índice redundante eliminado:** `idx_sessions_token` fuera del esquema
  (token ya es PRIMARY KEY de `sessions`); migración automática
  `DROP INDEX IF EXISTS` para bases anteriores.
- **Código muerto fuera del relay:** el bloque roto-inerte
  (`do_POST.__wrapped__ if False else None` + `for _m… pass`) de
  `telemetry_relay.py` desaparece; queda el `setattr` real.
- **Empaquetado más seguro:** los tres build (`macos/build.sh`,
  `linux/build.sh`, `windows/build.ps1`) **fallan con error** si no
  deducen versión de git (antes caían a defaults antiguos 1.2.0/1.7.0/2.6.8
  que habrían etiquetado paquetes viejos).
- **Actualizadores más robustos:** Linux adopta el protocolo
  `update_pending`/`update_ok` de Windows — la «omitir versión» solo se
  marca si la AppImage nueva está viva (un fallo de arranque ya no
  descarta la versión para siempre). macOS limpia los restos
  `.nuevo.$$`/`.viejo.$$` de procesos muertos a mitad de swap. Los
  helpers `app_root`/`data_dir`/`ulog` del actualizador Windows se
  deduplican (fuente única: `launcher.py`, con respaldo local).
- **Docs de operación:** límite de confianza del `X-Forwarded-For` del
  relay y decisión Sybil del enroll público (riesgo aceptado, documentada).
- **Tests:** backend 86 (36 server + 20 market + 9 forward + 19 pairing +
  2 integration), frontal 42, selftest Windows 27 — todos en verde.

### Lote P3 — acabados y aceptaciones (2026-10-25)

- **Adiós a los `alert()`/`confirm()` nativos:** los 17 avisos y
  confirmaciones del frontal (eliminar asiento, borrar todo, eliminar
  cuenta, importar, trabajar sin conexión…) pasan a los modales propios de
  la app (`showAlert`/`showConfirm`, promesas sobre la infraestructura
  `.modal-backdrop`): mismo estilo que el resto de la interfaz, no cortan
  el hilo de render, heredan la trampa de foco (Tab) y se cierran con Esc
  (un confirm con Esc = «no»). Los destructivos van con botón rojo
  (`.btn.danger`) y los de información con el verde primario.
- **Cabecera `Server:` discreta:** `Server: NeverRed/2.6.9` — se deja de
  anunciar la versión de Python del sistema (y el espacio colgante del
  encabezado por defecto); mismo criterio ya aplicado en el relay.
- **IDs estándar en el frontal:** `uid()` usa `crypto.randomUUID()` cuando
  el contexto es seguro (https/localhost), con respaldo al generador
  anterior si la API no está (HTTP en LAN). Nunca fue un ID de seguridad;
  ahora es además el estándar.
- **Un solo `stop_server`:** el lanzador AppImage (AppRun) deja de llevar
  su copia inline de la función y carga la de `update-common.sh`, que ya
  viaja dentro del paquete (fuente única junto a los check-update de
  macOS/Linux; verificado con arnés: PID real de `server.py` detenido,
  pidfiles rancios y basura cubiertos).
- **`audit_log` con tope por tamaño:** además de la purga por antigüedad
  (90 días), la tabla no supera 5 000 filas (configurable con
  `NEVERRED_AUDIT_MAX`) — los `login_fail` no pueden engordar la BD sin
  límite entre purgas. Test nuevo.
- **Acuerdos documentados (sin código):** el triple escaneo del dashboard
  y la duplicación conceptual `seed_demo`/`demo_data` se aceptan tal cual
  hasta que el volumen de datos lo pida; la auditoría además dedujo mal el
  hallazgo F-7 (Esc y trampa de foco ya estaban implementados desde el
  27-29/09 — verificado con `git blame`).
- **Backlog del servidor más ancho (hallazgo nuevo durante el lote):** el
  `listen` usaba el backlog por defecto de TCPServer (5); una ráfaga de 8
  conexiones simultáneas dejaba fuera 2 con «Connection refused» sin rastro
  en el servidor (reproducido y capturado por el test de carrera del P1
  de forma intermitente). Ahora `request_queue_size = 128` y el test de
  carrera pasó 10/10 limpio.
- **Tests:** backend 86 → 88 (38 server: +tope de `audit_log`, +cabecera
  `Server`), frontal 42, selftest Windows 27 — todos en verde. La suite
  `test_server` usa ahora la clase de producción (`Server`) en vez de la
  base de stdlib.

## v2.6.9 — Debut en Windows y telemetría permanente
- **Instalador Windows (Inno Setup 6):** asistente en español que instala
  per-usuario y **sin permisos de administrador** en
  `%LOCALAPPDATA%\NeverRed` (el auto-update renombra su propio dir; en
  `Program Files` exigiría elevación constante), con tareas de accesos en
  menú inicio/escritorio y datos del usuario en `%APPDATA%\NeverRed` que
  **se conservan al desinstalar**. `AppMutex=NeverRedAppMutex` +
  `CloseApplications` cierra la app en el setup; el desinstalador
  silencioso con la app en marcha aborta a nivel de engine (limitación
  de Inno, documentada; con la app cerrada funciona siempre).
- **Launcher Windows:** mutex global (`NeverRedAppMutex`, ctypes) y el
  bloque de stdlib que el hijo `--serve` necesita cuando el exe está
  congelado (PyInstaller solo embebe los imports estáticos del
  entry-point: `ModuleNotFoundError: 'json'` sin él). Telemetría del
  launcher con paridad mac/Linux: entorno > `telemetry.conf` junto a los
  datos > destino por defecto del build.
- **Defecto de telemetría por plataforma:** `build.ps1` entra con el
  mismo receptor por defecto que `build.sh` (mac/Linux); un build sin
  destino se pide explícito (`-SinkUrl ''`). Antes el exe quedaba en modo
  local puro de serie («Sin receptor configurado»).
- **Relay permanente:** `backend/telemetry_relay.py`, punto de entrada
  del funnel público. Solo retransmite `ingest`/`enroll` al monitor
  (Authorization intacta; el monitor revalida) con rate-limit por IP
  (`X-Forwarded-For`, 60/600 s, fail-closed) y cuerpo ≤ 1 MB. El
  dashboard y `/api/sink-identity` (aprobar/vetar) nunca salen por el
  funnel: el proxy entra como `127.0.0.1` y «Solo local.»
  vendría de menos. Despliegue documentado como LaunchAgents con
  KeepAlive y funnel de Tailscale; end-to-end verificado desde Windows
  (`ingest` → 401 del monitor, `enroll` → `pending`).
- **Empaquetado Windows:** PyInstaller 6 + `build.ps1` con 3 bugs del
  build real arreglados (directorio `backend` creado antes de copiar;
  redirección con `Start-Process -Wait` para exes GUI; `New-Item` previo
  en el portable). `selftest.py` del paquete: 27 verificaciones (+4 del
  instalador).
- **CI:** `packaging-windows.yml` instala Inno Setup en el runner,
  ejecuta el selftest y adjunta a la Release los dos zips y el
  `NeverRed-setup-<v>.exe`. Más workflows de firma y SmartScreen
  documentados (`docs/ops/releases.md`): sin Authenticode a propósito,
  paridad con dmg/AppImage; la integridad la da la `.sig` Ed25519.
- **Documentación:** README con sección «Descargar para Windows», web
  (GitHub Pages) con instalación en Windows y cierre/actualizaciones
  generalizadas, y despliegue permanente de telemetría en
  `docs/ops/telemetry.md`.
- Service worker `v9`; versiones de la app en `config.py`, `app.js` y el
  cache-buster del `index.html` a `2.6.9`.

## v2.6.8 — Cuarta iteración de la auditoría (P3)
- **Backend modular:** `server.py` baja de 2.163 a ~1.400 líneas. Separados
  `config.py` (rutas/versión), `schema.py` (BD y migraciones), `auth.py`
  (contraseñas y validación), `static.py` (lista blanca/ETag/gzip),
  `market.py` (Alpha Vantage) y `telemetry.py` (store/forward/relay). Los
  empaquetados macOS/Linux copian los módulos nuevos.
- **Monitor de telemetría:** el dashboard escapa también comillas y atributos
  (además de `<`, `>` y `&`) en versiones, plataformas, IDs y leyendas SVG.
  Cierra el vector de XSS almacenado por una BD manipulada.
- **Limpieza:** fuera imports muertos, re-exports históricos de telemetría,
  el envoltorio `build_aggregates`, CSS `.demo-row`, una variable sin usar y
  la migración de `market.key` global.
- **Sesiones:** el error al cargar la lista usa el hueco reservado
  `#sessionsError`; solo cambia el estado de error, no el diseño normal.
- **Modo archivo:** `file://` usa siempre `http://127.0.0.1:8000`; se elimina
  la clave oculta `neverred_api` de `localStorage`.
- **Métricas:** con `NEVERRED_METRICS=1` (o log a fichero) cada petición deja
  una línea JSON con método, ruta, estado, latencia y `user_id`; sin cuerpos y
  sin los latidos `/api/ping`.
- **Forward automático:** el hilo periódico pasaba a `forward_once` sin el
  directorio de la clave de emparejamiento; el `TypeError` se tragaba el
  `except` y el envío no ocurría. Ahora lo recibe y hay test de regresión.
- **Tests:** nueva suite de integración HTTP (login → guardar → recargar →
  409 y persistencia tras logout/login); CI ejecuta 5 suites de backend.
- **Operación:** copias redactadas de telemetría y releases en `docs/ops/`.
- **Empaquetado:** `NEVERRED_BUILD_SINK=` (vacío) ahora deja la telemetría
  local; antes el `:=` de los scripts lo sustituía por el destino por defecto.
- **S-04 documentado:** `NEVERRED_TRUST_PROXY=1` sigue siendo una decisión de
  despliegue; no se cambia el comportamiento.
- Service worker `v8`; 115 tests en verde (32 backend + 19 mercado + 9 forward
  + 11 emparejamiento + 2 integración + 42 frontal).

## v2.6.7 — Tercera iteración de la auditoría (P2)
- **HTTP/1.1 de verdad:** keep-alive, `HEAD` con `Content-Length` y sin cuerpo,
  `OPTIONS` 204 sin cuerpo, gzip para estáticos y `ETag`/`Last-Modified` con
  `304`; los estáticos usan `no-cache` y la API `no-store`. Matriz de códigos
  (200/304/401/404/409/429/500) con framing correcto.
- **Errores controlados:** un fallo no controlado responde `500 JSON` con
  `Content-Length`; si ocurre después de enviar cabeceras, se cierra la conexión.
- **Timeouts:** 15 s por conexión (slowloris) y `daemon_threads`.
- **CSP estricta:** fuera `style-src 'unsafe-inline'`; los 7 estilos inline pasan
  a clases o CSSOM. **Sin cambios visuales:** 8 capturas antes/después idénticas.
- **Service worker:** caché `v7` acotada a 40 entradas, carcasa protegida, sin
  cachear `no-store` ni errores, CSS en red-primero y fallback con `ignoreSearch`.
- **Actualizadores:** lógica común en `packaging/update-common.sh` para macOS y
  Linux (firma, descarga, versiones, log). Corregido el camino Tk «Instalar» de
  Linux, que terminaba en «descárgala a mano».
- **MIME** ampliado (jpg/jpeg/webp/woff/woff2/txt/md).
- 110 tests en verde (31 backend + 19 mercado + 7 forward + 11 emparejamiento +
  42 frontal).

## v2.6.6 — Segunda iteración de la auditoría (P1)
- **Guardado más barato:** el ETag se calcula y serializa una sola vez por
  `PUT`, y la sesión se escribe como mucho cada 5 min (antes, 4 escrituras y
  un `COMMIT` por petición)
- **Integridad:** `PRAGMA foreign_keys=ON`; los `CASCADE` del esquema ahora se
  aplican de verdad
- **Fecha correcta:** `todayISO()` usa la fecha local; entre las 00:00 y las
  02:00 ya no propone el día anterior ni crea asientos en el mes equivocado
- **Rendimiento del frontal:** `Intl` memoizado, render solo de la vista activa
  y una sola descarga en vuelo por ticker de Mercado
- **Cambio de pestaña:** al entrar en otra pestaña la página empieza arriba,
  sin heredar el scroll de la anterior
- **Documentación veraz:** el pie dice que los datos viven en el servidor (con
  copia local), la serie de Mercado es «cierre diario sin ajustar», tests
  26/19/7/11, aviso TLS en Docker y consola invisible sin SMTP
- **Cadena de suministro:** `appimagetool` fijado a 1.9.1 y verificado con
  SHA-256; el binario descargado no se versiona
- 101 tests en verde

## v2.6.5 — Endurecimiento tras la auditoría (P0)
- **Privacidad:** el servidor sirve solo los archivos de la app (lista blanca).
  Informes privados, documentación, scripts de empaquetado y tests dejan de ser
  accesibles por HTTP y de viajar dentro de la imagen Docker
- **CORS:** solo se acepta el origen exacto del servidor (se acabó el
  `localhost:*`); el modo archivo (`file://`) sigue funcionando, sin cookies
- **Sin pérdida de datos:** si la carga inicial falla, la app reintenta 3 veces
  y ofrece trabajar sin conexión. No se sube nada hasta que el usuario decide
  explícitamente qué copia conservar, y esa decisión sobrevive a un recargado
- **Seguridad:** IDs escapados en el frontal y validados en el servidor; mapas
  de rate-limit y de pestañas con poda y tope; rate limit real en `/api/ping`
- **Actualizador macOS:** copia a un temporal, verifica la versión e instala
  con respaldo y rollback. Un fallo de copia ya no deja sin aplicación
- **CI:** se ejecutan las 4 suites de backend (18 tests de telemetría que antes
  no corrían) y los tests del frontal con un glob compatible con Node 22+
- **404 real** para recursos que no existen (antes devolvía la app con 200)
- Código muerto `_seed` eliminado; 99 tests en verde

## v2.6.4 — Tickers reordenables
- Los valores de Mercado se pueden **reordenar arrastrando** (o con los
  botones ↑/↓ en táctil): el orden es por usuario y se conserva al salir

## v2.6.3 — Mercado adaptado al plan gratuito actual
- Alpha Vantage ha movido la serie ajustada a premium: Mercado vuelve a
  la serie diaria gratuita (1 petición por ticker) sin cambios visibles
- Los errores de cuota ahora dicen la verdad: sin conexión, demasiadas
  peticiones seguidas o cuota diaria agotada, cada uno con su solución

## v2.6.2 — La sesión sobrevive al refresco
- Al recargar la página con sesión abierta ya no se vuelve al login:
  la app recupera la sesión de la cookie sin pedir credenciales

## v2.6.1 — Mercado ajustado, Diario paginado y aviso de copia
- Mercado con **precios ajustados** por splits y dividendos (adiós a los
  acantilados falsos) y **marcadores de dividendos y splits** en la
  gráfica y en el desplegable de cada ticker
- Las **cuentas archivadas** siguen contando en Balance, Evolución y
  Comprobación (archivadas se ocultan, el dinero no desaparece)
- **Diario paginado**: 50 asientos por tanda con botón "Mostrar más"
- **Aviso de copia**: la app te recuerda exportar si llevas más de
  30 días sin hacerlo
- La Demo vuelve a ser efímera: entrar restablece también sus tickers
- Importaciones y guardados grandes: tope ampliado de 2 a 10 MB

## v2.6.0 — Herramientas: Mercado y simuladores
- Nueva pestaña **Herramientas** con tres utilidades
- **Mercado**: añade tickers (AAPL, GOOG, AIR.MC…) y ve su gráfica de
  los últimos meses en verde/rojo según vaya al alza o a la baja, con
  máximos, mínimos y variación del periodo; cada ticker enlaza a su ficha
  de Yahoo Finanzas. Necesita tu clave gratuita de Alpha Vantage (cada
  usuario guarda la suya; la app te dice dónde conseguirla y cuánta cuota
  diaria te queda)
- **Simulador de préstamos**: cuota mensual, total e intereses de un
  préstamo francés, con gráfica anual y tabla año por año
- **Simulador de rendimientos**: interés compuesto con aportaciones
  mensuales, con gráfica anual y tabla año por año
- Informes reordenados: Balance y PyG arriba lado a lado; evoluciones
  y comprobación plegables para una página más recogida

## v2.5.0 — Evolución de los pasivos y gráficas compactas
- Nueva tarjeta en Informes: saldo diario de cada pasivo en 180 días más
  el total de pasivos, con valor al pasar el puntero y tabla de saldos
  a fin de mes (igual que la de activos)
- Gráficas de evolución a mitad de alto para que ambas tarjetas quepan
  en pantalla sin desplazar tanto

## v2.4.1 — Evolución de los activos
- Nueva tarjeta en Informes: saldo diario de cada activo en 180 días más
  patrimonio total (activos − pasivos), con valor al pasar el puntero
  y tabla de saldos a fin de mes

## v2.4.0 — Actualizador que respeta tu instalación
- Actualiza la copia que estés usando (antes forzaba /Applications)
  y solo da por buena la instalación si trae la versión esperada
- Diario del actualizador más claro ("ya instalada", nº de notas, diálogo usado)
- Notas sin retornos Windows que podían vaciar el diálogo
- La cuenta de resultados vuelve a ser una sola tarjeta con enlace
  **Vista mensual / Volver a la vista acumulada** (igual que el Mayor)
- Fuera restos del lanzador nativo (ObjC/Swift): el ejecutable es el
  script clásico y el primer arranque es el de siempre
- El Mayor tiene **Vista mensual / Vista global**: enlace sobre la tabla
  con la misma navegación por meses (anterior/siguiente, volver al actual)
  y fila de **saldo inicial** con el arrastre anterior
- El ejecutable de macOS vuelve a ser el script clásico (flujo Gatekeeper
  con Abrir igualmente); el lanzador nativo queda guardado en el repo
- La actualización muestra qué trae la versión (antes enseñaba las
  instrucciones de descarga); las releases traen "Novedades" del historial
- El diálogo dice qué versión tienes y cuál hay, y tranquiliza: los datos
  se conservan y la descarga se verifica con firma
- "Ya instalada" en el diario cuando no hay nada que hacer (antes "omitida")
- El lanzador es Objective-C universal (Intel + Apple Silicon) y el bundle
  lleva firma ad-hoc: Gatekeeper vuelve al flujo normal (Abrir igualmente)
  en vez de decir "está dañado" sin apelación (2.3.4–2.3.5)
- El actualizador escribe `update.log`: cada paso deja rastro con su motivo
- Nueva tarjeta "PyG del mes" encima de la acumulada, con la misma
  navegación del Diario (anterior/siguiente, mes centrado, volver al actual)
- Balance de comprobación y Balance general siguen acumulados (son stock)
- Nuevo lanzador nativo (Swift, sin dependencias): icono con punto de
  activa, sin rebote eterno; Salir desde el Dock detiene el servidor y
  cerrar todas las pestañas cierra la app sola
- El actualizador escribe `update.log` en la carpeta de datos (fin de
  los fallos silenciosos: cada paso deja rastro con su motivo)
- Diario: el mes/rango queda centrado también al ocultar los laterales
- Elegir Desde/Hasta activa un modo propio sobre todo el histórico
  (aunque cruce meses): oculta Mes anterior/Siguiente y el título
  muestra el rango (p. ej. 01/09/2026 - 10/10/2026)
- "Volver al mes en curso" desactiva el filtrado y devuelve el mes actual
- La hoja de estilos lleva la versión en la URL: cada release invalida
  la caché del Service Worker y los cambios visuales aparecen a la primera
- Corregía el caso real de la 2.3.1 (HTML nuevo + CSS viejo: botones
  apilados, grises y enlace sin estilo)
- Anterior a la izquierda, mes centrado, Siguiente a la derecha (rejilla real)
- Botones deshabilitados en gris para que se entienda el límite
- Enlace "Volver al mes en curso" bajo el mes cuando no es el actual
- Los asientos se ven mes a mes, con "Mes anterior / Mes siguiente" encima
  de la lista (anterior se deshabilita sin historial; siguiente, en el mes actual)
- Desde/Hasta quedan como refinamiento por día dentro del mes visible
- Crear, importar o generar salta al mes del asiento; la búsqueda convive igual
- El actualizador de macOS re-registra la app en Launch Services tras
  instalarla: el Finder ya no se queda mostrando la versión vieja
  (el contenido sí se actualizaba; eran los metadatos cacheados)
- Sin servidor, la app de escritorio ahora dice "vuelve a abrir NeverRed"
  en vez de mandar ejecutar `python3 backend/server.py` (era texto de desarrollo)
- El lanzador (macOS y Linux) elimina el `server.pid` rancio tras el
  autoapagado por inactividad, sin arrastrar estado muerto
- Causa del reporte: al cerrar la última pestaña todo se apaga solo en
  ~20 s (diseño); volver por el navegador sin reabrir la app dejaba la
  cáscara en caché sin servidor detrás
- La demo fallaba los días 1–5 de cada mes (`randint` con rango vacío):
  los días aleatorios ahora parten del día 1 (afectaba a `/api/demo` y
  a `seed_demo.py`)
- La app genera un par Ed25519 en el primer arranque y se enrola sola
- Ingesta firmada; el coordinador aprueba/veta desde el dashboard
- Sin aprobar no se almacena nada (la app retiene todo sin pérdidas)
- Releases con `telemetry.conf` por defecto hacia el receptor
- Guía de primera apertura en macOS (Gatekeeper) con capturas
- El destino de telemetría se inyecta al construir el paquete
  (prioridad: entorno > telemetry.conf > defecto del build)
- Los lanzadores usan `${VAR:-}` (el `set -u` tumbaba la app sin variables)
- Los instaladores incluyen los nuevos módulos de telemetría (la 2.1.0 no arrancaba)
- Nuevo `telemetry_common.py`: contrato compartido (catálogo + validadores)
- Nuevo `telemetry_forward.py`: forward y relay fuera de `server.py`
- El monitor se despliega con dos ficheros (ya no importa la app)
- Nuevo `telemetry.conf`: destino de telemetría externo, sin nada horneado
- El botón "Enviar ahora" informa el éxito real del envío
- README y web: telemetría y firmado solo a nivel usuario (detalles de coordinador fuera)
- Panel de telemetría simplificado a interruptor sí/no + "Enviar ahora" discreto
- Registro de uso con opt-in (catálogo cerrado, solo conteos, purga 90 días)
- Forward store-and-forward con backoff, relay público e idempotencia
- Dashboard del coordinador: totales, picos, tartas y medias de reintentos
- Diálogo de primer arranque; receptor y token beta por defecto en lanzadores

## v2.3.9 — PyG como el Mayor + limpieza del lanzador
- La cuenta de resultados vuelve a ser una sola tarjeta con enlace
  **Vista mensual / Volver a la vista acumulada** (igual que el Mayor)
- Fuera restos del lanzador nativo (ObjC/Swift): el ejecutable es el
  script clásico y el primer arranque es el de siempre

## v2.3.8 — Mayor mensual + vuelta al launcher shell
- El Mayor tiene **Vista mensual / Vista global**: enlace sobre la tabla
  con la misma navegación por meses (anterior/siguiente, volver al actual)
  y fila de **saldo inicial** con el arrastre anterior
- El ejecutable de macOS vuelve a ser el script clásico (flujo Gatekeeper
  con Abrir igualmente); el lanzador nativo queda guardado en el repo

## v2.3.7 — El diálogo cuenta las novedades
- La actualización muestra qué trae la versión (antes enseñaba las
  instrucciones de descarga); las releases traen "Novedades" del historial
- El diálogo dice qué versión tienes y cuál hay, y tranquiliza: los datos
  se conservan y la descarga se verifica con firma
- "Ya instalada" en el diario cuando no hay nada que hacer (antes "omitida")

## v2.3.6 — La app vuelve a abrirse (adiós al "dañado")
- El lanzador es Objective-C universal (Intel + Apple Silicon) y el bundle
  lleva firma ad-hoc: Gatekeeper vuelve al flujo normal (Abrir igualmente)
  en vez de decir "está dañado" sin apelación (2.3.4–2.3.5)
- El actualizador escribe `update.log`: cada paso deja rastro con su motivo

## v2.3.5 — PyG del mes en Informes
- Nueva tarjeta "PyG del mes" encima de la acumulada, con la misma
  navegación del Diario (anterior/siguiente, mes centrado, volver al actual)
- Balance de comprobación y Balance general siguen acumulados (son stock)

## v2.3.4 — App de verdad en el Dock + actualizador con diario
- Nuevo lanzador nativo (Swift, sin dependencias): icono con punto de
  activa, sin rebote eterno; Salir desde el Dock detiene el servidor y
  cerrar todas las pestañas cierra la app sola
- El actualizador escribe `update.log` en la carpeta de datos (fin de
  los fallos silenciosos: cada paso deja rastro con su motivo)
- Diario: el mes/rango queda centrado también al ocultar los laterales

## v2.3.3 — El rango de fechas manda
- Elegir Desde/Hasta activa un modo propio sobre todo el histórico
  (aunque cruce meses): oculta Mes anterior/Siguiente y el título
  muestra el rango (p. ej. 01/09/2026 - 10/10/2026)
- "Volver al mes en curso" desactiva el filtrado y devuelve el mes actual

## v2.3.2 — CSS con versión (fin de la caché rancia)
- La hoja de estilos lleva la versión en la URL: cada release invalida
  la caché del Service Worker y los cambios visuales aparecen a la primera
- Corregía el caso real de la 2.3.1 (HTML nuevo + CSS viejo: botones
  apilados, grises y enlace sin estilo)

## v2.3.1 — Navegación de mes pulida
- Anterior a la izquierda, mes centrado, Siguiente a la derecha (rejilla real)
- Botones deshabilitados en gris para que se entienda el límite
- Enlace "Volver al mes en curso" bajo el mes cuando no es el actual

## v2.3.0 — Diario paginado por meses
- Los asientos se ven mes a mes, con "Mes anterior / Mes siguiente" encima
  de la lista (anterior se deshabilita sin historial; siguiente, en el mes actual)
- Desde/Hasta quedan como refinamiento por día dentro del mes visible
- Crear, importar o generar salta al mes del asiento; la búsqueda convive igual

## v2.2.2 — El Finder muestra la versión nueva
- El actualizador de macOS re-registra la app en Launch Services tras
  instalarla: el Finder ya no se queda mostrando la versión vieja
  (el contenido sí se actualizaba; eran los metadatos cacheados)

## v2.2.1 — Mensaje sin conexión + pidfile rancio
- Sin servidor, la app de escritorio ahora dice "vuelve a abrir NeverRed"
  en vez de mandar ejecutar `python3 backend/server.py` (era texto de desarrollo)
- El lanzador (macOS y Linux) elimina el `server.pid` rancio tras el
  autoapagado por inactividad, sin arrastrar estado muerto
- Causa del reporte: al cerrar la última pestaña todo se apaga solo en
  ~20 s (diseño); volver por el navegador sin reabrir la app dejaba la
  cáscara en caché sin servidor detrás
- La demo fallaba los días 1–5 de cada mes (`randint` con rango vacío):
  los días aleatorios ahora parten del día 1 (afectaba a `/api/demo` y
  a `seed_demo.py`)

## v2.2.0 — Emparejamiento asimétrico
- La app genera un par Ed25519 en el primer arranque y se enrola sola
- Ingesta firmada; el coordinador aprueba/veta desde el dashboard
- Sin aprobar no se almacena nada (la app retiene todo sin pérdidas)
- Releases con `telemetry.conf` por defecto hacia el receptor
- Guía de primera apertura en macOS (Gatekeeper) con capturas

## v2.1.3 — Destino por defecto en build
- El destino de telemetría se inyecta al construir el paquete
  (prioridad: entorno > telemetry.conf > defecto del build)

## v2.1.2 — Arranque 2.1.1
- Los lanzadores usan `${VAR:-}` (el `set -u` tumbaba la app sin variables)

## v2.1.1 — Arranque 2.1.0
- Los instaladores incluyen los nuevos módulos de telemetría (la 2.1.0 no arrancaba)

## v2.1.0 — Separación App / Monitor
- Nuevo `telemetry_common.py`: contrato compartido (catálogo + validadores)
- Nuevo `telemetry_forward.py`: forward y relay fuera de `server.py`
- El monitor se despliega con dos ficheros (ya no importa la app)
- Nuevo `telemetry.conf`: destino de telemetría externo, sin nada horneado
- El botón "Enviar ahora" informa el éxito real del envío

## v2.0.1 — Documentación y panel simple
- README y web: telemetría y firmado solo a nivel usuario (detalles de coordinador fuera)
- Panel de telemetría simplificado a interruptor sí/no + "Enviar ahora" discreto

## v2.0.0 — Telemetría beta
- Registro de uso con opt-in (catálogo cerrado, solo conteos, purga 90 días)
- Forward store-and-forward con backoff, relay público e idempotencia
- Dashboard del coordinador: totales, picos, tartas y medias de reintentos
- Diálogo de primer arranque; receptor y token beta por defecto en lanzadores

## v1.8.1 — Segunda ronda de endurecimiento
- Al salir no queda copia local de la contabilidad; PBKDF2 a 600k con re-hash
- Sesiones con caducidad por inactividad (7 días); auditoría con purga (90 días)
- Contraseñas de 8–256 caracteres; CSP estricta; `?reset=` fuera del historial
- Lanzadores que no señalizan PIDs ajenos; aviso de demo pública
- Supply-chain: Actions pinneados por SHA e imagen Docker por digest

## v1.8.0 — Endurecimiento de seguridad
- Backups consistentes en caliente (API SQLite) con permisos 600
- Auto-update con firma Ed25519 obligatoria + sin inyección en el comparador
- Datos en reposo solo-legibles (umask 077 + chmod)
- El token de reset ya no se imprime en logs
- Login con tiempo constante (anti-enumeración)
- Borrar cuenta exige la contraseña actual
- Estáticos: bloqueados `.pem/.key/.env`, ocultos y volcados WAL

## v1.7.5 — Carcasa siempre fresca
- El SW ya no cachea errores y fuerza actualización en cada arranque
- Guardián de versión frontal/servidor con autocorrección

## v1.7.4 — Caché bajo control
- Al salir se anula el service worker y se borran cachés
- Recarga automática ante versión nueva del frontal

## v1.7.3 — Seis bugfixes
- Icono propio en el AppImage de Linux (PNG vía rsvg)
- Auto-update en Linux también al reabrir; Python con Tk garantizado
- Diálogo macOS siempre con changelog desplazable
- Versión visible en el pie; avatares incluidos en los paquetes
- Login sin recorte superior en pantallas bajas

## v1.7.2 — Pulido del acceso
- Avatares en imagen por letra, correos enmascarados y scroll propio del acceso
- El servidor decodifica rutas con caracteres especiales (p. ej. ñ)

## v1.7.1 — Acceso y actualizaciones
- Login estilo macOS: usuarios conocidos con avatar, solo-contraseña y Recuérdame
- Demo siempre última en la lista, con entrada directa e idempotente
- Diálogo de actualización unificado (macOS y Linux) con changelog desplazable
- AppImage de Linux sin dependencias ni instalación

## v1.7.0 — Acceso renovado
- Login primero estilo macOS: usuarios conocidos con avatar y solo-contraseña
- Casilla Recuérdame (sesión corta o 30 días) y botón Probar sin registrarse
- Salir de la app detiene el servidor; autoapagado al cerrar la última pestaña

## v1.6.0 — Actualización automática
- La app macOS comprueba versiones al abrir: diálogo nativo con changelog
  e Instalar (descarga, sustituye y reabre) / Omitir / Más tarde
- Demo documentada: `backend/seed_demo.py` → demo@neverred.local

## v1.5.0 — Robustez y producto
- SQLite en WAL + busy_timeout, índices y tope de 10 sesiones
- Sincronización con ETag: aviso y resolución de conflictos, insignia de estado
- CSV sin duplicados; presupuestos con semáforo en Inicio
- Tablas con scroll en móvil, foco en modales, gráfico con tabla de datos
- Demo dinámica (últimos 6 meses + presupuestos + recurrente), DMG universal

## v1.4.0 — Cierre limpio
- Salir de la app detiene el servidor; autoapagado al cerrar la última pestaña

## v1.3.0 — macOS de doble clic
- `.app` + `.dmg` sin dependencias, datos en Application Support

## v1.2.0 — Seguridad y cuenta
- Rate-limit, cambio y recuperación de contraseña, CORS restringido, TLS,
  sesiones HttpOnly con rotación, auditoría, borrado de cuenta

## v1.1.0 — Usuarios y base de datos
- Registro/login con SQLite, contabilidad aislada por usuario

## v1.0.0 — Primera versión
- Doble partida, diario, mayor, cuentas, informes y panel
