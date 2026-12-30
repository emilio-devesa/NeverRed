# Navegadores, dispositivos y accesibilidad — comprobación (U-27, U-13)

> Lista para validar NeverRed como PWA antes de abrir el servicio público y
> después de cada cambio visible. Se hace con un servidor local y una cuenta de
> prueba o la demo: nunca con datos reales.

## 1. Preparación

- Servidor local en modo público con datos de prueba. Ese modo no arranca sin
  SMTP ni dirección pública, así que se le da un SMTP que no existe: ningún
  correo sale del equipo.

  ```sh
  D=$(mktemp -d)
  NEVERRED_DB=$D/neverred.db NEVERRED_SECRET_KEY_FILE=$D/secret.key \
  NEVERRED_VERIFY_EMAIL=1 NEVERRED_APP_URL=http://127.0.0.1:8000 \
  NEVERRED_SMTP_HOST=127.0.0.1 NEVERRED_SMTP_PORT=1 \
  python3 backend/server.py
  ```

- El enlace para confirmar una cuenta no llega a ningún sitio (`NEVERRED_DEBUG=1`
  solo lo enseña sin SMTP configurado). Tras pedir el registro, se pone uno
  conocido en esa BD de prueba, y se abre `http://127.0.0.1:8000/#verify=prueba`:

  ```sh
  sqlite3 "$D/neverred.db" "UPDATE email_verifications SET token_hash =
    '655e786674d9d3e77bc05ed1de37b4b6bc89f788829f9f3c679e7687b410c89b'"
  ```

- En ese modo, la verificación en dos pasos es obligatoria. Vale la aplicación de
  códigos de un móvil o, sin él, esta orden desde la raíz del repositorio con la clave
  de «¿No puedes escanearlo?», sin espacios:

  ```sh
  python3 -c "import sys, time; sys.path.insert(0, 'backend'); import twofactor
  print(twofactor.totp(sys.argv[1], int(time.time()) // 30))" <clave>
  ```

- Para un móvil real hace falta HTTPS (sin él no hay instalación ni service
  worker): un dominio de pruebas detrás de Caddy, nunca el servicio en uso.

## 2. Recorrido común (en cada plataforma)

Con una cuenta nueva salen antes los primeros pasos (punto 14); «Dejar el recorrido»
los cierra.

1. Pantalla de acceso: se ven los enlaces «Condiciones de uso · Privacidad».
2. Registro: solo pide el correo y avisa de que ha mandado el enlace. Al
   abrirlo pide nombre y contraseña; sin marcar la casilla no crea la cuenta.
3. Cuenta anterior a las condiciones: las pide antes de entrar; «Ahora no»
   vuelve al acceso.
4. Demo: entra sin registro.
5. Las cuatro pestañas (Inicio, Contabilidad, Presupuestos, Herramientas) y
   las subpestañas de Contabilidad (Diario, Mayor, Cuentas, Informes); al
   volver a Contabilidad se abre la última usada.
6. Nuevo asiento: se lee la cuenta de cada línea; guarda y aparece en el diario. Al
   cerrar un diálogo, la página sigue donde estaba.
7. Sin conexión (modo avión): la app abre y avisa; al volver, sincroniza.
8. Páginas `privacidad.html` y `condiciones.html`: legibles, sin desplazamiento
   horizontal, en tema claro y oscuro.
9. Botón de tema (sol o luna): cambia al otro tema en la cabecera, el acceso y
   las páginas legales; se mantiene al recargar y en las páginas legales; si se
   vuelve al del sistema, deja de fijarse. Con un texto escrito en el buscador del
   diario, si cambia el tema del sistema o el ancho de la ventana, el primer clic en
   «Editar» abre el asiento.
10. Mayor en el móvil: cada movimiento se lee como una tarjeta (fecha y asiento;
    descripción; debe, haber y saldo) sin desplazar la tabla. Con VoiceOver o
    TalkBack, cada importe se anuncia con su columna.
11. Menú con tu nombre (cabecera): se abre con el dedo, el ratón o Intro y se
    cierra con Escape o tocando fuera. Agrupa Cuenta y Datos; «Borrar todo» y
    «Eliminar mi cuenta» van aparte y en rojo, y Salir al final. Las píldoras
    de sincronización y cuadre siguen a la vista. En el móvil el menú cabe en
    la pantalla.
12. Pie: la versión y el aviso de dónde viven los datos; debajo, los enlaces
    legales si el servicio los tiene.
13. Verificación en dos pasos: tras crear la cuenta enseña el código QR y no deja
    seguir sin activarla («Salir» vuelve al acceso); después, diez códigos de
    recuperación, que Escape no cierra. Se pide un código al volver a entrar, al
    borrar los datos, restaurar una versión, cambiar la contraseña y eliminar la
    cuenta. «Usar un código de recuperación» deja entrar sin el móvil. Sin
    `NEVERRED_VERIFY_EMAIL` se ofrece una vez y «Ahora no» la deja para luego.
14. Primeros pasos: en una cuenta nueva empiezan solos, tras la bienvenida y la pregunta
    de la telemetría. Solo responde lo señalado; la ficha no lo tapa y sus botones se ven
    siempre, también al girar el móvil. Al guardar una cuenta, una categoría de gasto y un
    asiento, pasan solos al paso siguiente. Al recargar siguen en el mismo; dejados, no
    vuelven a salir. El menú con tu nombre los repite, también en la demo.
15. Solo con el teclado (ordenador): con Tab y Mayús+Tab, el recuadro que señala cada
    botón se ve siempre y entero en los dos temas, nunca debajo de la cabecera.
16. Simuladores, en una ventana de más de 1000 px: al bajar por un formulario largo, los
    resultados siguen a la vista.

## 3. Por plataforma

### iPhone (Safari)

- [ ] «Compartir → Añadir a pantalla de inicio»: icono y nombre «NeverRed».
- [ ] Abre a pantalla completa, sin barra de Safari; la barra de estado no tapa
      la cabecera.
- [ ] Recorrido común.
- [ ] Persistencia: tras 7 días sin abrir la app instalada, los cambios sin
      conexión y la sesión siguen ahí (Safari puede borrar el almacenamiento de
      webs no instaladas).
- [ ] Teclado: al escribir importes sale el teclado numérico, la página no se amplía
      y el diálogo de asiento no queda tapado.
- [ ] Al girar el móvil, la letra no cambia de tamaño. Con «aA» sí se agranda, y los
      importes de Inicio siguen enteros.
- [ ] Verificación en dos pasos en el propio móvil: «Abrir la aplicación de códigos
      de este dispositivo» la abre con la cuenta puesta. Al volver a NeverRed, el QR
      sigue ahí y el código la activa.
- [ ] El código QR de la pantalla de un ordenador se lee con la cámara del móvil.
- [ ] Primeros pasos: al escribir el límite de un presupuesto, el teclado no tapa la
      casilla; al cerrarlo, la ficha sigue abajo. Con el móvil apaisado, la ficha dice
      qué hacer sin deslizarla.

### Android (Chrome)

- [ ] Aparece «Instalar aplicación»; la ficha muestra nombre, descripción y
      capturas.
- [ ] Icono adaptable sin recortes en el lanzador.
- [ ] Recorrido común.
- [ ] Aviso de versión nueva tras publicar una (botón «Recargar»).
- [ ] Verificación en dos pasos en el propio móvil y código QR con la cámara, como en
      el iPhone.

### Escritorio

- [x] Firefox: recorrido común (no instala PWA; basta el uso web).
- [ ] Chrome o Edge: instalar desde la barra de direcciones y recorrido común.

### Lectores de pantalla y teclado

- [x] VoiceOver en macOS (`U-13`): el acceso, el diálogo de asiento y los
      avisos se anuncian; con un diálogo abierto no se lee lo de detrás.
- [ ] VoiceOver en iPhone y TalkBack en Android: el mismo recorrido con gestos.
- [x] Solo teclado: Tab no sale de un diálogo abierto, Escape lo cierra y el foco
      vuelve al botón que lo abrió.
- [ ] Windows con un tema de contraste (Configuración → Accesibilidad), claro y oscuro: la
      sección y la subsección elegidas son las únicas con borde, y las casillas se delimitan
      bien. En Inicio, Presupuestos, Informes y los simuladores se ven las barras, las líneas y las
      muestras de color, y se leen los rótulos; también con el tema contrario en NeverRed y al
      activar el contraste con la app abierta.

## 4. Resultados

| Plataforma | Fecha | Resultado | Notas |
|---|---|---|---|
| Safari 27.3, macOS (WebDriver) | 2026-12-18 | Correcto | Recorrido común salvo sin conexión. Corregido: Tab salía del diálogo (Safari salta botones) |
| Safari 27.3, simulador de iPhone (WebDriver) | 2026-12-18 | Correcto | Recorrido común salvo sin conexión e instalación. Corregido: cuenta ilegible en el asiento y enlaces legales de 16 px |
| Safari 27.3, macOS: botón de tema (WebDriver) | 2026-12-22 | Correcto | Ratón y teclado; persiste y las páginas legales lo respetan |
| Brave (Chromium), revisión visual de 100 capturas | 2026-12-22 | Correcto tras corregir | Ver el informe de la fase 5 |
| Brave (Chromium), 320–1280 px, claro y oscuro | 2026-12-18 | Correcto | Auditoría automática de 88 pantallas: nombres accesibles, contraste AA, sin desbordes, zonas táctiles ≥ 24 px (salvo casillas dentro de su etiqueta y enlaces dentro de una frase) |
| Brave (Chromium): verificación en dos pasos, 320 y 375 px, claro y oscuro, diez idiomas | 2026-12-25 | Correcto | Automático: sin desbordes, contraste AA, zonas táctiles ≥ 24 px, teclado, puntero táctil y sin conexión. Corregido: un botón se salía a 320 px |
| Brave (Chromium): primeros pasos, 320–1280 px, vertical y apaisado, claro y oscuro, diez idiomas | 2026-12-26 | Correcto tras corregir | Automático: contraste mínimo 8:1, sin desbordes, zonas táctiles ≥ 24 px, teclado, zoom al 400 %, texto más espaciado y colores forzados. Corregido: al girar el móvil, la ficha podía tapar lo señalado |
| WebKit en macOS, sin ventana: primeros pasos, 320–1280 px | 2026-12-26 | Correcto | Automático, con teclado simulado |
| Safari 27.3, simuladores de iPhone 18 Pro, iPhone 17e y iPad mini: primeros pasos (WebDriver) | 2026-12-26 | Correcto tras corregir | En vertical. Corregido: un diálogo alto se salía de la ventana y cortaba el botón de guardar (`U-54`) |
| Brave (Chromium), WebKit en macOS y simulador de iPhone 17e: diálogos del asiento y de importar CSV, y cierre de diálogos | 2026-12-26 | Correcto tras corregir | Automático, 320–1280 px, diez idiomas, con importes, conceptos y nombres de cuenta largos. Corregido: los dos obligaban a deslizar de lado (`U-55`, `U-57`) y, al cerrar un diálogo, la página se movía sola (`U-56`) |
| Brave (Chromium) y WebKit en macOS: textos y nombres largos, importes grandes y tablas anchas, 320–1280 px | 2026-12-26 | Correcto tras corregir | Automático, en diez idiomas, también con el texto ampliado o más espaciado. Corregido: la página se deslizaba de lado, y se partían nombres, fechas e importes (`U-58` a `U-63`); el aviso de versión nueva tapaba el pie y botones de los diálogos (`U-67`), y los resultados de los simuladores no se quedaban a la vista (`U-69`). Con once cifras o más, alguna tabla se desliza dentro de su tarjeta |
| Brave (Chromium) y WebKit en macOS: foco del teclado en todas las vistas y diálogos, 320–1280 px | 2026-12-26 | Correcto tras corregir | Automático, con Tab y Mayús+Tab de verdad. Corregido: el foco quedaba debajo de la cabecera o del aviso de versión nueva (`U-68`), las pestañas cortaban su recuadro (`U-70`) y en el tema claro apenas se distinguía del fondo (`U-71`): contrastaba entre 1,7:1 y 2,1:1, y ahora 3,2:1 como mínimo |
| WebKit de iOS 27.3 en una app de pruebas, simuladores de iPhone (320, 375 y 390 px) y iPad mini, vertical y apaisado | 2026-12-26 | Correcto tras corregir | Automático y con fotos, con el teclado en pantalla: primeros pasos, formularios y los mismos libros. Corregido: al girar el móvil el texto cambiaba de tamaño (`U-64`), al escribir se ampliaba la página (`U-65`) y la ficha del recorrido tapaba la casilla (`U-66`) |
| Brave (Chromium) y WebKit en macOS: borde de las casillas y marca de lo elegido, 320–1280 px, claro y oscuro | 2026-12-26 | Correcto tras corregir | Automático, en todas las vistas y diálogos: 3:1 o más. En un simulador de iPhone 17e, con fotos del acceso, el asiento y un simulador de préstamos. Corregido: contrastaban entre 1,2:1 y 2,3:1, y con el contraste alto de Windows, simulado en Chromium, todas las secciones se veían iguales (`U-72`) |
| Brave (Chromium) y WebKit en macOS: texto de ejemplo de las casillas, claro y oscuro | 2026-12-29 | Correcto tras corregir | Automático y con fotos: 4,6:1 o más. Corregido: 2,1:1 en WebKit con el tema claro, y 4,1:1 y 3,3:1 en Chromium (`U-73`) |
| Brave (Chromium): contraste alto de Windows simulado, paletas clara y oscura con los dos temas | 2026-12-29 | Correcto tras corregir | Automático y con fotos, en todas las vistas y diálogos: 3:1 o más, y 4,5:1 en los rótulos. También con fotos abriendo el navegador con `--force-high-contrast`. Corregido: desaparecían las barras, las muestras de color, las marcas de error y de arrastre y lo que oscurece los primeros pasos, y con el tema contrario al de Windows los rótulos de los gráficos no se leían (`U-74`) |
| Brave (Chromium) y WebKit en macOS: el tema o el ancho cambian con una vista abierta | 2026-12-29 | Correcto tras corregir | Automático, en las siete vistas: se repintan los gráficos y no se rehace ningún botón ni campo. Corregido: en Chromium, si se estaba escribiendo en un campo, se perdía el primer clic en un botón de una lista (`D-141`) |
| Safari de iOS 27.3, simulador de iPhone SE de 3.ª generación (WebDriver): administrar cuentas, condiciones nuevas y descargas | 2026-12-30 | Correcto tras corregir | Con fotos. Corregido: la lista de cuentas podía cortarse justo entre dos y parecer que solo había una (`U-91`) |
| Firefox 162, Linux (WebDriver BiDi, en el CI) | 2026-12-30 | Correcto tras corregir | Automático, 320–1280 px, claro y oscuro, diez idiomas: acceso con verificación en dos pasos, vistas, diálogos con el teclado, asiento con decimales, exportar e importar, CSV, sin servidor y páginas legales. Contraste mínimo 8:1. Corregido: en los simuladores, «120.000» se tomaba por 120 y, en un asiento, «1.234,56» se rechazaba sin decir por qué (`U-92`) |
| Safari en macOS 15, 26 y 27, en el CI: app de escritorio con su pestaña oculta y al cerrarla | 2026-12-30 | Correcto tras corregir | Automático: oculta hasta 11 minutos, la app sigue en marcha. Corregido: al cerrarla no se apagaba en dos minutos, o en una hora si estaba oculta (`D-113`), y un cambio hecho justo antes esperaba siempre hasta la siguiente visita |
| App de macOS en 15, 26 y 27, en el CI: icono del Dock, ventana de una versión nueva y avisos | 2026-12-30 | Correcto tras corregir | Automático y con fotos, con el teclado y con lo que el sistema da a VoiceOver. Corregido: el icono saltaba y no tenía «Salir» (`U-94`), y la ventana no existía para VoiceOver ni hacía caso a Intro y Escape (`U-95`) |
| App de Windows, en el CI: ventana de actualización, pantalla al 100 y al 150 % | 2026-12-30 | Correcto tras corregir | Con fotos. Corregido: salía borrosa y partía las palabras (`U-93`) |
| Código QR de la verificación | 2026-12-25 | Correcto en el equipo | Leído por los dos lectores de macOS (Core Image y Vision). Falta la cámara de un móvil |
| iPhone real (Safari) | — | Sin probar | Solo en el simulador |
| Android real (Chrome) | — | Sin probar | |
| VoiceOver macOS (`U-13`) | 2026-12-24 | Correcto | Revisión manual, sin problemas |
| VoiceOver iPhone / TalkBack | — | Sin probar | |

El simulador no prueba la instalación, la persistencia real ni el teclado
físico; tampoco sustituye a un dispositivo.
