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

- Para un móvil real hace falta HTTPS (sin él no hay instalación ni service
  worker): un dominio de pruebas detrás de Caddy, nunca el servicio en uso.

## 2. Recorrido común (en cada plataforma)

1. Pantalla de acceso: se ven los enlaces «Condiciones de uso · Privacidad».
2. Registro: solo pide el correo y avisa de que ha mandado el enlace. Al
   abrirlo pide nombre y contraseña; sin marcar la casilla no crea la cuenta.
3. Cuenta anterior a las condiciones: las pide antes de entrar; «Ahora no»
   vuelve al acceso.
4. Demo: entra sin registro.
5. Las cuatro pestañas (Inicio, Contabilidad, Presupuestos, Herramientas) y
   las subpestañas de Contabilidad (Diario, Mayor, Cuentas, Informes); al
   volver a Contabilidad se abre la última usada.
6. Nuevo asiento: se lee la cuenta de cada línea; guarda y aparece en el diario.
7. Sin conexión (modo avión): la app abre y avisa; al volver, sincroniza.
8. Páginas `privacidad.html` y `condiciones.html`: legibles, sin desplazamiento
   horizontal, en tema claro y oscuro.
9. Botón de tema (sol o luna): cambia al otro tema en la cabecera, el acceso y
   las páginas legales; se mantiene al recargar y en las páginas legales; si se
   vuelve al del sistema, deja de fijarse.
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

## 3. Por plataforma

### iPhone (Safari)

- [ ] «Compartir → Añadir a pantalla de inicio»: icono y nombre «NeverRed».
- [ ] Abre a pantalla completa, sin barra de Safari; la barra de estado no tapa
      la cabecera.
- [ ] Recorrido común.
- [ ] Persistencia: tras 7 días sin abrir la app instalada, los cambios sin
      conexión y la sesión siguen ahí (Safari puede borrar el almacenamiento de
      webs no instaladas).
- [ ] Teclado: al escribir importes sale el teclado numérico y el diálogo de
      asiento no queda tapado.

### Android (Chrome)

- [ ] Aparece «Instalar aplicación»; la ficha muestra nombre, descripción y
      capturas.
- [ ] Icono adaptable sin recortes en el lanzador.
- [ ] Recorrido común.
- [ ] Aviso de versión nueva tras publicar una (botón «Recargar»).

### Escritorio

- [ ] Firefox: recorrido común (no instala PWA; basta el uso web).
- [ ] Chrome o Edge: instalar desde la barra de direcciones y recorrido común.

### Lectores de pantalla y teclado

- [x] VoiceOver en macOS (`U-13`): el acceso, el diálogo de asiento y los
      avisos se anuncian; con un diálogo abierto no se lee lo de detrás.
- [ ] VoiceOver en iPhone y TalkBack en Android: el mismo recorrido con gestos.
- [ ] Solo teclado: Tab no sale de un diálogo abierto, Escape lo cierra y el foco
      vuelve al botón que lo abrió.

## 4. Resultados

| Plataforma | Fecha | Resultado | Notas |
|---|---|---|---|
| Safari 27.3, macOS (WebDriver) | 2026-12-18 | Correcto | Recorrido común salvo sin conexión. Corregido: Tab salía del diálogo (Safari salta botones) |
| Safari 27.3, simulador de iPhone (WebDriver) | 2026-12-18 | Correcto | Recorrido común salvo sin conexión e instalación. Corregido: cuenta ilegible en el asiento y enlaces legales de 16 px |
| Safari 27.3, macOS: botón de tema (WebDriver) | 2026-12-22 | Correcto | Ratón y teclado; persiste y las páginas legales lo respetan |
| Brave (Chromium), revisión visual de 100 capturas | 2026-12-22 | Correcto tras corregir | Ver el informe de la fase 5 |
| Brave (Chromium), 320–1280 px, claro y oscuro | 2026-12-18 | Correcto | Auditoría automática de 88 pantallas: nombres accesibles, contraste AA, sin desbordes, zonas táctiles ≥ 24 px (salvo casillas dentro de su etiqueta y enlaces dentro de una frase) |
| iPhone real (Safari) | — | Pendiente | |
| Android real (Chrome) | — | Pendiente | |
| Firefox de escritorio | — | Pendiente | |
| VoiceOver macOS (`U-13`) | 2026-12-24 | Correcto | Revisión manual, sin problemas |
| VoiceOver iPhone / TalkBack | — | Pendiente | |

El simulador no prueba la instalación, la persistencia real ni el teclado
físico; tampoco sustituye a un dispositivo.
