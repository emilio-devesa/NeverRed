---
layout: page
title: Guía de uso
permalink: /guia/
eyebrow: Documentación
description: Instalación en macOS, Windows y Linux, primeros pasos y recorrido por las pantallas de NeverRed.
---

<div class="doc-grid">
  <a class="doc-card" href="#instalar-en-macos-primera-vez">
    <h3>macOS</h3>
    <p>Primera apertura, Gatekeeper y atajo por Terminal.</p>
    <span aria-hidden="true">Ir al apartado →</span>
  </a>
  <a class="doc-card" href="#instalar-en-windows-primera-vez">
    <h3>Windows</h3>
    <p>Instalador sin permisos de administrador, SmartScreen y ZIP portable.</p>
    <span aria-hidden="true">Ir al apartado →</span>
  </a>
  <a class="doc-card" href="#entrar">
    <h3>Primeros pasos</h3>
    <p>Entrar, registrarse, probar la demo y entender la partida doble.</p>
    <span aria-hidden="true">Ir al apartado →</span>
  </a>
  <a class="doc-card" href="#diario">
    <h3>Diario y mayor</h3>
    <p>Asientos, filtros, recurrentes, importación CSV y saldos por cuenta.</p>
    <span aria-hidden="true">Ir al apartado →</span>
  </a>
  <a class="doc-card" href="#informes">
    <h3>Informes y herramientas</h3>
    <p>Balance, PyG, presupuestos, mercado y simuladores.</p>
    <span aria-hidden="true">Ir al apartado →</span>
  </a>
  <a class="doc-card" href="#sincronizacion-entre-dispositivos">
    <h3>Sincronización</h3>
    <p>Estado entre dispositivos, conflictos y trabajo sin conexión.</p>
    <span aria-hidden="true">Ir al apartado →</span>
  </a>
  <a class="doc-card" href="#telemetria">
    <h3>Telemetría</h3>
    <p>Qué se envía si la aceptas, a quién y cómo desactivarla.</p>
    <span aria-hidden="true">Ir al apartado →</span>
  </a>
</div>

## Instalar en macOS (primera vez) {#instalar-en-macos-primera-vez}

1. Descarga el `.dmg` de [Releases](https://github.com/emilio-devesa/NeverRed/releases) (vale para Intel y Apple Silicon), ábrelo y arrastra **NeverRed** a **Aplicaciones**.
2. Haz doble clic en NeverRed. Como la app aún no lleva firma de pago de Apple, macOS la bloquea con el aviso **"No se ha abierto NeverRed.app"**. No es un virus: pulsa **Aceptar**.

   ![Aviso de Gatekeeper]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Alerta.png' | relative_url }})
3. Abre **Ajustes → Privacidad y seguridad**, baja hasta el apartado de seguridad y verás el aviso del bloqueo con el botón **Abrir igualmente**. Púlsalo y confirma una vez más.

   ![Abrir igualmente en Privacidad y seguridad]({{ '/assets/screenshots/NeverRed-MacOS-Ajustes-Privacidad-y-seguridad.png' | relative_url }})

   ![Confirmación]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Confirmación.png' | relative_url }})
4. La app arranca su servidor y se abre en tu navegador. Solo pasa la primera vez.

Necesita **Python 3**. Si la app no llega a abrirse, instálalo desde [python.org](https://www.python.org/downloads/) o escribe `xcode-select --install` en el Terminal, y vuelve a abrirla.

A partir de ahí la app abre con normalidad. Las siguientes actualizaciones llegan solas desde la propia app y no necesitan repetir este paso.

> **Atajo por Terminal**: si prefieres saltarte los pasos 2 y 3, ejecuta una sola vez `xattr -cr /Applications/NeverRed.app` antes del primer doble clic (elimina la marca de descarga de internet).

## Instalar en Windows (primera vez) {#instalar-en-windows-primera-vez}

1. Descarga `NeverRed-setup-*.exe` de [Releases](https://github.com/emilio-devesa/NeverRed/releases) y haz doble clic. El asistente sale en el idioma de Windows (o te lo pregunta, si no lo tiene) e **instala sin permisos de administrador** (se instala para tu usuario), con accesos directos en el menú inicio y —si los marcas— en el escritorio.
2. Abre NeverRed desde el menú inicio: arranca su servidor y se abre en tu navegador. No hace falta instalar Python ni nada más.
3. La primera ejecución puede mostrar el aviso de SmartScreen (**"Windows protegió tu PC"**). No es un virus: pulsa **Más información → Ejecutar de todas formas**. Solo pasa la primera vez — el programa va sin certificado Authenticode a propósito, igual que no firmamos con certificado Apple; la integridad la garantiza la firma Ed25519 que acompaña a cada release.

Tus datos se guardan en `%APPDATA%\NeverRed` y **se conservan** si algún día desinstalas (Apps y características → NeverRed quita el programa, no los datos). Las actualizaciones llegan solas desde la propia app.

También hay un **ZIP portable** (`NeverRed-windows-*-portable.zip`) para llevarla en una carpeta sin instalar nada; requiere Python 3.12 en el equipo (arranque con `NeverRed.bat`, parada con `NeverRed-stop.bat`).

## Entrar {#entrar}

Lo primero es el inicio de sesión, con casilla **Recuérdame**. Encima verás
quién ha usado la app en ese navegador, con avatar, nombre y correo
enmascarado (`dem***@...`): un clic y solo pide la contraseña.
¿Nuevo? Pestaña **Registrarse**. ¿Curioso? **Probar la demo**, siempre la
última de la lista: entra directo con 6 meses de datos de prueba, sin pedir
contraseña. Cada visitante tiene su propia demo, que se borra en unas horas.

En un equipo compartido, desmarca **Recuérdame**. Desde la 2.17.0, así el
navegador no guarda tu nombre, tu correo ni una copia de tu libro (solo los
cambios que aún no se han subido), y la sesión termina al cerrarlo.

Si el servidor no responde, **Trabajar sin conexión** abre la copia de tu libro
sin pedir la contraseña. Desde la 2.18.0 funciona si entraste con **Recuérdame**
en ese navegador, no has cerrado la sesión y la has usado con conexión en los
últimos 30 días. Lo que cambies se sube al volver la conexión.

El botón del sol o la luna, en el acceso y en la cabecera, cambia entre el
tema claro y el oscuro. Por defecto se usa el del sistema; si eliges el otro,
ese navegador lo recuerda.

Desde la 2.15.0 la app está en diez idiomas: español, galego, English,
português, Deutsch, français, italiano, 日本語, 中文 y русский. Por defecto usa
el de tu navegador; lo cambias en el acceso o en el menú de tu cuenta →
**Idioma**, y tu cuenta lo recuerda en todos tus dispositivos y para los
correos. Los números, las fechas y los meses siguen el idioma elegido. Tus
cuentas y asientos no se traducen: son tus datos.

## Primeros pasos {#primeros-pasos}

Desde la 2.21.0, la primera vez que entras con una cuenta nueva, un recorrido de nueve pasos te enseña a usar NeverRed con tu propio libro. Una ficha dice qué hacer, señala dónde y oscurece el resto:

1. Tus cuentas y sus saldos iniciales.
2. Tus categorías de gasto.
3. Un asiento entre dos cuentas o más.
4. El libro diario.
5. El libro mayor.
6. Los informes.
7. Los presupuestos.
8. El mercado y los simuladores.
9. Las demás opciones, en el menú de tu cuenta.

Lo que añadas se guarda en tu libro, y al guardarlo el recorrido pasa al paso siguiente. Puedes **Saltar paso** o **Dejar el recorrido**, también con Escape. Si se corta, la próxima vez sigue donde iba, también en otro dispositivo; si lo dejas, no vuelve a salir solo. Para repetirlo, o si ya usabas NeverRed, elige **Primeros pasos** en el [menú de tu cuenta](#tu-cuenta).

## La idea en 30 segundos {#la-idea-en-30-segundos}

Cada movimiento se registra **dos veces** por el mismo importe: un **debe** y un **haber**. Ejemplo: cobras 1.500 € → `Debe: Banco 1.500` / `Haber: Sueldos 1.500`. Si algo no cuadra, NeverRed no te deja guardarlo. Cada importe admite dos decimales y un máximo de 9.999.999.999.999,99. Escríbelo sin separar los miles, como 1234,56.

## Pestañas {#pestanas}

Arriba hay cuatro pestañas: **Inicio**, **Contabilidad**, **Presupuestos** y **Herramientas**. Contabilidad agrupa Diario, Mayor, Cuentas e Informes y, al volver, abre la última que usaste. Las flechas del teclado mueven entre pestañas. A la derecha, las píldoras de sincronización y de cuadre, el botón de tema y el menú con tu nombre (ver [Tu cuenta](#tu-cuenta)).

## Inicio {#inicio}

Vista general: accesos rápidos (nuevo asiento, sueldo, gasto, transferencia) y, debajo, los avisos de copia y de presupuesto. Después, los indicadores (patrimonio neto, activo, pasivo y resultado del mes) con su cambio frente al mes anterior; el resultado se compara con el mes anterior hasta el mismo día. Debajo, el gráfico de ingresos vs gastos (6 meses) con la tasa de ahorro del mes, **¿En qué se va el dinero?** (el gasto del mes por categoría, con una raya en la media de los tres meses anteriores hasta el mismo día), y, al final, los últimos asientos, con su debe y su haber y un botón **Editar** en cada uno, junto a la ecuación fundamental en vivo con la explicación de la doble partida. Si llevas más de 30 días sin exportar copia, verás un recordatorio con botón directo (Exportar cuenta como hecha). Desde la 2.22.0, los accesos rápidos proponen las cuentas de número más pequeño (570 y 700, 600 y 570…) y recuerdan en ese navegador las que uses al guardar (sin **Recuérdame**, hasta que cierres la página).

## Diario {#diario}

El libro de todos tus asientos: crear (con N líneas), editar, **duplicar**, marcar como **↻ mensual**, borrar y buscar. Se ven mes a mes con **‹ Mes anterior / Mes siguiente ›** encima de la lista (50 por tanda, con botón **Mostrar más** si hay más). Si eliges un rango de **fechas Desde/Hasta** (aunque cruce meses), la navegación por mes se oculta y el título muestra el rango; **Volver al mes en curso** desactiva el filtro. Botón **Importar CSV** para traer movimientos del banco (`fecha;descripción;importe`): reconoce el separador, la codificación, las fechas y las columnas, y antes de guardar enseña los totales, las filas que no entiende y los posibles duplicados.

Debajo vive **Asientos recurrentes**: plantillas mensuales (nómina, alquiler) y el botón **Generar pendientes del mes**, que crea lo que falte sin duplicar.

Si has instalado NeverRed desde el navegador, mantén pulsado su icono (en un ordenador, clic con el botón derecho) y elige **Nuevo asiento** (desde la 2.23.0; el iPhone y el iPad no lo permiten).

## Mayor {#mayor}

Movimientos y saldo acumulado de cada cuenta, con su naturaleza (**deudora**: Activo/Gasto; **acreedora**: Pasivo/Patrimonio/Ingreso) y filtro por texto. Al entrar se abre la cuenta con más movimientos. En activos y pasivos, una gráfica muestra la evolución del saldo; tócala o señálala para ver el saldo de cada día. El enlace **Vista mensual** muestra un mes con su navegación (‹ Mes anterior / Mes siguiente ›) y fila de **saldo inicial**; **Vista global** devuelve la lista completa.

## Cuentas {#cuentas}

Tu plan de cuentas en 5 familias. Crea, edita o archiva cuentas: archivar oculta la cuenta de los desplegables, pero su saldo sigue contando en todos los informes. Si editas o duplicas un asiento que usa una cuenta archivada, la conserva y aparece marcada como «archivada». Desde la 2.21.0, al crear una cuenta de activo o de pasivo puedes poner su **saldo inicial**: cuánto hay o cuánto debes hoy. Se guarda como un asiento con fecha de hoy contra «Capital inicial». Si la cuenta aún no tiene movimientos, también puedes ponerlo al editarla.

## Informes {#informes}

Balance general y PyG lado a lado arriba. Debajo, **Del ingreso al ahorro** (cada gasto del mes restado a los ingresos hasta lo que queda, con su propio selector de mes), la **tasa de ahorro** de los últimos 12 meses y el **gasto de cada día** de las últimas 26 semanas (toca un día para ver su importe; también en tabla, por días y por semanas). Después, **Evolución de los activos** y **Evolución de los pasivos** (saldo diario en ~180 días más su total, con valor al pasar el puntero y tabla de fines de mes) y el **Balance de comprobación** (descargable en CSV): las tres tarjetas van plegables para una página más recogida. El enlace **Vista mensual** del resultado muestra un mes con su navegación (‹ Mes anterior / Mes siguiente ›); **Volver a la vista acumulada** devuelve el total.

## Presupuestos {#presupuestos}

Pestaña propia con los **presupuestos del mes**: pon un límite a cada cuenta de gasto y te avisamos al 80 % y al superarlo. Una raya en cada barra marca la parte del mes que ya ha pasado: si la barra la supera vas por delante del ritmo, suponiendo un gasto repartido por igual (un alquiler a principio de mes la adelanta). Los avisos aparecen también en Inicio, con las palabras «Cerca del límite» o «Superado»; la barra de un presupuesto superado lleva rayas.

## Herramientas {#herramientas}

Tres utilidades que no tocan tu contabilidad.

**Mercado**: añade tickers de valores cotizados (AAPL, GOOG, AIR.MC…) y ve su gráfica de los últimos meses en verde (al alza), rojo (a la baja) o blanco (plana), con máximos, mínimos y variación del periodo; el nombre de cada ticker enlaza a su ficha de Yahoo Finanzas. Necesita tu **clave gratuita de Alpha Vantage** (25 consultas/día): la pides en un minuto en [alphavantage.co/support](https://www.alphavantage.co/support/) y la pegas al final de la pestaña. Cada usuario guarda la suya propia; la app te muestra cuánta cuota diaria te queda y guarda cada serie en caché 24 h para no gastarla. Los tickers se reordenan arrastrándolos (o con ↑/↓) y el orden se conserva. Si algo falla, el mensaje te dice si es la conexión, el ritmo de peticiones o la cuota diaria.

**Simulador de préstamos**: importe, TIN anual, años, capitalización (diaria, mensual, trimestral, semestral o anual) y periodicidad de la cuota → cuota francesa, total, intereses y TAE, con gráfica anual apilada (capital/intereses) y tabla año por año. En **Carencia, comisiones y amortizaciones anticipadas**: meses de carencia, comisiones de apertura y de amortización anticipada, amortizaciones parciales (reduciendo la cuota o el plazo) y cancelación total en un mes dado.

**Simulador de rendimientos**: capital inicial, aportación (con su frecuencia y su momento), rentabilidad anual, capitalización y años → aportado, valor final y ganancia con interés compuesto, con gráfica anual apilada y tabla año por año. En **Subida de aportaciones, retiradas, comisiones, impuestos e inflación**: subida anual, retiradas, comisión de gestión, impuesto sobre la ganancia e inflación.

Los dos se recalculan solos al cambiar cualquier dato (también con Intro o el botón **Calcular**). Son estimaciones.

Todo se calcula en tu navegador: nada se guarda ni se envía.

## Tu cuenta {#tu-cuenta}

El botón con tu nombre, arriba a la derecha, abre el menú de tu cuenta. Arriba del todo, **Primeros pasos** repite el [recorrido](#primeros-pasos). En **Cuenta**: cambiar tu nombre, tu correo o tu contraseña, la [verificación en dos pasos](#dos-pasos), el idioma, ver las sesiones activas, con el navegador y el sistema de cada una (y cerrar las demás), la telemetría y, en la app de escritorio, **Buscar actualizaciones al abrir**. Si tu cuenta es administradora, también [**Administrar cuentas**](#administrar-cuentas). En **Datos**: exportar, importar, el historial, las [copias automáticas](#copias-automaticas) de la app de escritorio y la moneda. Aparte y en rojo, **Acciones que borran datos**: borrar todo o eliminar tu cuenta con todos sus datos. **Salir** cierra la sesión. El menú se cierra con Escape o tocando fuera. ¿Olvidaste la clave? El enlace de recuperación del acceso llega por correo, y solo si el servidor tiene SMTP configurado (`NEVERRED_SMTP_*`, ver [Despliegue]({{ '/despliegue/' | relative_url }}#variables)). La app de escritorio no puede enviarlo: sigue los pasos del [apartado siguiente](#recuperar-sin-correo).

Desde la 2.23.0, para **Cambiar correo** escribes el nuevo y tu contraseña (y tu código, si usas la verificación). Si el servidor envía correos, llega un código a la dirección nueva y nada cambia hasta que lo escribes; a la anterior se le avisa.

También desde la 2.23.0, si el servidor envía correos, te llega un aviso cuando cambian tu contraseña, tu correo, tu verificación en dos pasos o tus códigos de recuperación, cuando se elimina tu cuenta y cuando se entra en ella desde un navegador nuevo. Si no has sido tú, cambia la contraseña: las demás sesiones se cierran.

Una contraseña lleva 8 caracteres o más. Desde la 2.23.0 no puedes elegir una de las que se prueban primero: las más comunes, una fila del teclado, algo repetido, o tu nombre o tu correo. Tres o cuatro palabras seguidas son una buena.

## Recuperar la contraseña sin correo {#recuperar-sin-correo}

Si otra cuenta de esa instalación es administradora, puede crearte el enlace en [Administrar cuentas](#administrar-cuentas) (desde la 2.22.0). Si no, sigue estos pasos.

La app de escritorio no puede enviar correos, pero desde la 2.18.0 puede escribir el enlace en un fichero de tu equipo:

1. Cierra NeverRed, espera medio minuto a que se apague y ábrela con `NEVERRED_DEBUG=1`:
   - macOS, en el Terminal: `NEVERRED_DEBUG=1 /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_DEBUG=1 ./NeverRed-X.Y.Z.AppImage`
   - Windows, en el **Símbolo del sistema**: primero `set NEVERRED_DEBUG=1` y después `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. En la pantalla de acceso, pulsa **¿Olvidaste tu contraseña?**, escribe el correo de tu cuenta y pulsa **Enviar enlace**.
3. Abre `server.log` y copia en el navegador el enlace que contiene `#reset=`. Vale una hora y una sola vez. Está en `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) o `%APPDATA%\NeverRed` (Windows).
4. Escribe la contraseña nueva, cierra NeverRed y ábrela como siempre.

## Verificación en dos pasos {#dos-pasos}

Desde la 2.20.0 puedes pedir, además de la contraseña, un código de 6 cifras que sale en tu móvil y cambia cada 30 segundos: así nadie entra solo con tu contraseña. Se ofrece al crear la cuenta y, si ya tenías una, la próxima vez que entres. **Ahora no** la deja para luego; la activas cuando quieras en el menú de tu cuenta → **Verificación en dos pasos**. En un servidor público es obligatoria.

1. Instala en el móvil una aplicación de códigos: Google Authenticator, Microsoft Authenticator, Aegis…
2. Escanea con ella el código QR. Si NeverRed está abierta en ese mismo móvil, usa **¿No puedes escanearlo?**.
3. Escribe las 6 cifras y pulsa **Activar**. Las demás sesiones se cierran.
4. Guarda los diez **códigos de recuperación** fuera del móvil. Cada uno sirve para entrar una vez sin la aplicación, y no se vuelven a mostrar.

También se pide un código para borrar todo, eliminar la cuenta, cambiar la contraseña o restaurar una versión. Cada código vale una sola vez: para dos cosas seguidas, espera al siguiente. Si no acepta un código correcto, comprueba que el móvil y el equipo están en hora.

En el mismo sitio puedes **Cambiar de móvil**, crear **Códigos de recuperación nuevos** o **Quitar la verificación**.

## Entrar sin el móvil ni los códigos {#sin-movil}

Sin el móvil, entra con un código de recuperación: cuando se te pida el código, pulsa **Usar un código de recuperación**. Si tampoco los tienes y NeverRed está en tu equipo:

1. Cierra NeverRed, espera medio minuto a que se apague y ábrela con `NEVERRED_2FA_OFF` y el correo de tu cuenta:
   - macOS, en el Terminal: `NEVERRED_2FA_OFF=tu@correo.com /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_2FA_OFF=tu@correo.com ./NeverRed-X.Y.Z.AppImage`
   - Windows, en el **Símbolo del sistema**: primero `set NEVERRED_2FA_OFF=tu@correo.com` y después `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Entra con tu contraseña, que no cambia.
3. Cierra NeverRed y ábrela como siempre. Puedes activarla otra vez en el menú de tu cuenta.

Si NeverRed está en un servidor, pídeselo a quien lo administra: desde la 2.22.0 la quita en [Administrar cuentas](#administrar-cuentas). **¿Olvidaste tu contraseña?** no la quita.

## Administrar cuentas {#administrar-cuentas}

Desde la 2.22.0, la primera cuenta de cada instalación es **administradora** (si ya había varias, la más antigua). En el menú de su cuenta tiene **Administrar cuentas**: la lista de todas, con su nombre, su correo, el espacio que ocupan y si usan la verificación en dos pasos. Desde la 2.23.0 se puede buscar por nombre o por correo. De la contabilidad de los demás no ve nada más. En cada cuenta puede:

- **Hacer administradora** o **Hacer normal**. A la primera no se le puede quitar el rol.
- **Restablecer contraseña**: crea un enlace para elegir otra, que vale una hora y una sola vez. Si el servidor envía correos, le llega a esa persona; si no, como en la app de escritorio, se enseña para que se lo des tú.
- **Quitar la verificación** en dos pasos a quien se ha quedado sin el móvil y sin los códigos.
- **Suspender** (desde la 2.23.0): cierra sus sesiones y no la deja entrar. Sus datos no se tocan, y **Reactivar** lo deshace.
- **Eliminar** (desde la 2.23.0): borra la cuenta y toda su contabilidad, por ejemplo si lo pide alguien que ya no puede entrar. No se puede deshacer.

Cada cambio pide la contraseña de quien lo hace, y su código si usa la verificación. Si hay correo, se avisa a la otra persona. La única cuenta administradora no se puede eliminar mientras haya otras. A las administradoras no se las puede suspender ni eliminar: antes hay que hacerlas normales.

Si tienes un servidor, mira en Despliegue [qué hacer con la primera cuenta]({{ '/despliegue/' | relative_url }}#primera-cuenta).

## Sincronización entre dispositivos {#sincronizacion-entre-dispositivos}

La píldora de sincronización, en la cabecera, indica el estado: ✓ sincronizado, ● subiendo, ⚠ revisa. Si editas en dos sitios a la vez, la app te avisa y eliges: recargar esos datos o mantener los tuyos. El aviso dice cuántos asientos cambian en cada copia, y la que descartes pasa antes al [historial](#historial). Y si desde otro dispositivo se ha borrado todo, la app te pregunta antes de volver a subir tu copia. Desde la 2.23.0, al volver a la app se ve lo que hayas cambiado en otro dispositivo.

Si el servidor no responde al entrar, la pantalla de acceso ofrece **Reintentar conexión** y **Trabajar sin conexión** ([cuándo se puede](#entrar)). Si la conexión se cae mientras trabajas, un aviso lo dice, los cambios quedan en ese navegador y la app, que busca el servidor cada 20 segundos, los sube cuando vuelve. Si el libro también ha cambiado en otro sitio, te pregunta antes: tus datos nunca se sustituyen solos. Si cierras sesión con cambios sin sincronizar, te avisa.

## Historial y copias {#historial}

El grupo **Datos** del menú de tu cuenta reúne Exportar, Importar e **Historial**, que muestra las versiones guardadas en el servidor: una automática por hora como máximo, otra al importar, otra de la copia que descartas en un conflicto y otra antes de restaurar. Puedes descargarlas o restaurarlas. Se conservan las 20 últimas (5 MB por usuario), o menos si el servidor se queda sin sitio para el historial. **Borrar todo** pide tu contraseña y las elimina todas salvo una copia de lo que borras, por si te arrepientes. Aun así no sustituyen a una copia: exporta tu JSON de vez en cuando.

Si tus datos guardados se dañan, la app lo explica y te ofrece restaurar la última versión válida. Si importas un archivo que no es válido, tus datos no cambian. Si trae números de asiento repetidos, la app los vuelve a numerar y el resumen dice cuántos.

## Copias automáticas (app de escritorio) {#copias-automaticas}

Desde la 2.23.0, cada día que se usa, la app de escritorio guarda una copia de todas las cuentas en la carpeta `backups` de tus datos y conserva las 14 últimas. En el menú de tu cuenta → **Copias automáticas**, una cuenta administradora puede elegir otra carpeta, mejor en otro disco o en la de tu nube, o apagarlas. Allí cada equipo tiene la suya. Si la carpeta no aparece, la app lo avisa en Inicio. Van sin cifrar: quien pueda abrir la carpeta puede leerlas.

## Recuperar una copia automática {#recuperar-copia}

La copia lleva todas las cuentas tal como estaban ese día; lo apuntado después no está. Si solo quieres deshacer algo tuyo, mira antes el **Historial**.

1. Cierra NeverRed y espera medio minuto a que se apague.
2. En la carpeta de tus datos, cambia el nombre de `neverred.db` a `neverred-antes.db` y haz lo mismo con `neverred.db-wal` y `neverred.db-shm`, si están. Es `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) o `%APPDATA%\NeverRed` (Windows).
3. Copia ahí la que quieras, por ejemplo `backups/neverred-20261230-101500.db` (año, mes, día y hora), y llámala `neverred.db`.
4. Abre NeverRed y entra con el correo y la contraseña que tenías ese día. Si avisa de que hay dos versiones, elige **Recargar esos datos**.

En otro equipo, la verificación en dos pasos pide un código de recuperación y hay que volver a escribir la clave de Alpha Vantage.

## Telemetría (opcional) {#telemetria}

Está **apagada** hasta que la aceptas. Si lo haces, se registra cuántas veces usas cada función y a qué hora, la versión de la app, el sistema operativo y el recuento de envíos. Desde la 2.13.0 también se cuentan los guardados e importaciones fallidos (solo el tipo de error), los tiempos de carga y de guardado por tramos, tus primeros pasos (bienvenida, primera cuenta, primer asiento, primera copia), los asientos de la demo aparte, la forma de instalación (escritorio, Docker o servidor), la versión principal del sistema, las cuentas activas al día y el tamaño del libro por tramos. Desde la 2.15.0, además, el idioma de la interfaz y el país aproximado, que el receptor deduce de la dirección IP de cada envío sin guardar la dirección. Nunca importes, textos, nombres, correos ni mensajes de error.

En los paquetes oficiales esos datos se envían a quien mantiene NeverRed con un identificador aleatorio y fijo de tu instalación: son seudónimos, no anónimos. Se guardan sin plazo, para comparar cómo se usa NeverRed de un año a otro. Desde el código o con Docker no hay receptor y no sale nada de tu servidor.

Puedes cambiarlo en el menú de tu cuenta → **Telemetría**. Al desactivarla se borra lo guardado en tu equipo, pero lo ya enviado permanece en el receptor. Desde la 2.9.2 se vuelve a preguntar a quien la había aceptado, porque ahora se explica mejor qué se envía, y otra vez en la 2.13.0 y en la 2.15.0, porque se envían más datos. Hasta que respondas no se registra nada.

## Cerrar la app (macOS y Windows) {#cerrar-la-app}

En macOS NeverRed vive en el Dock mientras está abierta. Al salir de ella (cmd+Q o clic derecho → Salir) se detiene el servidor sin dejar actividad en segundo plano. En Windows, cierra la ventana del navegador: no queda otra cosa corriendo en tu cuenta de usuario. En ambos sistemas, si cierras la **última pestaña** de NeverRed en el navegador, todo se apaga solo en unos 20 segundos. Tus otras pestañas no se ven afectadas.

## Si el puerto 8000 está ocupado {#puerto}

Desde la 2.18.0, si otro programa usa el puerto 8000, la app de escritorio abre en el primero libre hasta el 8009. El navegador guarda por separado lo de cada puerto (el tema elegido y la copia para trabajar sin conexión); tus datos son siempre los mismos.

## Actualizaciones (todas las plataformas) {#actualizaciones}

Al abrir la app se comprueba si hay versión nueva: verás el diálogo del sistema con los cambios y tres opciones — **Instalar** (descarga, sustituye y reabre sola), **Omitir versión** o **Más tarde**.

Para saberlo, la app pregunta a GitHub, que ve tu dirección IP pero ningún dato tuyo; con mala conexión espera 6 segundos como mucho. Desde la 2.18.0 puedes apagarlo en el menú de tu cuenta → **Buscar actualizaciones al abrir**: vale para todos los que usan esa instalación y, desde la 2.23.0, solo lo cambia una cuenta administradora.
