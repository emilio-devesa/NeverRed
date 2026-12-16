# NeverRed 🟢

Contabilidad personal con el sistema de **doble partida**, para iPhone y Mac.
Simple para empezar, rigurosa para mantener.

> Cada euro tiene dos caras: de dónde viene y a dónde va. Si **debe = haber**,
> nunca estarás en rojo sin saberlo.

Esta es la versión 3, una app nativa. Tus datos están solo en tu dispositivo: no
hay servidor, ni cuentas de usuario, ni sincronización.

- [Qué incluye](#qué-incluye) · [Instalar en el Mac](#instalar-en-el-mac) ·
  [Instalar en el iPhone](#instalar-en-el-iphone) ·
  [Venir de NeverRed 2](#venir-de-neverred-2) · [Tus datos](#tus-datos) ·
  [Privacidad](#privacidad) · [Desarrollo](#desarrollo)

| | Versión 3 | Versión 2.9.1 |
|---|---|---|
| Plataformas | iPhone con iOS 27.3 y Mac con macOS 27.3 | macOS, Windows, Linux y Docker |
| Estado | Versión preliminar | Última versión estable, sin funciones nuevas |
| Código | Rama `swift` | Rama `legacy` |
| Documentación | Este archivo | [Web de NeverRed](https://emilio-devesa.github.io/NeverRed/) |

## Qué incluye

- **Diario** con alta rápida de gastos, ingresos y transferencias, o asientos
  completos, además de búsqueda y asientos recurrentes.
- **Cuentas** con su libro mayor, cuentas archivadas y presupuestos con avisos.
- **Informes:** resultados, balance general, evolución diaria y balance de
  comprobación.
- **Herramientas:** simuladores de préstamos y de rendimientos, y cotizaciones de
  mercado con tu propia clave gratuita de Alpha Vantage.
- **Copias:** historial automático en el dispositivo, exportación a JSON y CSV, e
  importación de los datos de NeverRed 2.
- **Bloqueo opcional** con Face ID, Touch ID, código o contraseña.
- **Accesibilidad:** VoiceOver, también en las gráficas, letra grande y contraste
  aumentado.

## Instalar en el Mac

Necesitas macOS 27.3 o posterior.

1. Descarga `NeverRed-3.0.0-macOS.dmg` de la
   [página de la versión 3.0.0](https://github.com/emilio-devesa/NeverRed/releases/tag/native-v3.0.0).
2. Ábrelo y arrastra **NeverRed** a **Aplicaciones**. Si tienes NeverRed 2, lee
   antes [Venir de NeverRed 2](#venir-de-neverred-2): las dos apps se llaman igual.
3. Abre NeverRed desde Aplicaciones. macOS avisará de que no puede comprobar la
   app: cierra el aviso, sin enviarla a la papelera.
4. Ve a **Ajustes del Sistema → Privacidad y seguridad**, baja hasta el mensaje
   sobre NeverRed y pulsa **Abrir igualmente**. Te pedirá tu contraseña.

La app no está notarizada, es decir, Apple no la ha revisado: hace falta una cuenta
de pago de Apple Developer. Por eso hay que autorizarla una vez por cada versión
que descargues. No desactives Gatekeeper ni ninguna otra protección del Mac.

Antes de abrirlo puedes comprobar que el archivo es el publicado. En el Terminal,
el resultado debe coincidir con el que aparece en la página de la versión:

```bash
shasum -a 256 ~/Downloads/NeverRed-3.0.0-macOS.dmg
```

**Para actualizar,** sal de NeverRed, arrastra la versión nueva a Aplicaciones y
acepta sustituirla. Tus datos se conservan. La app no se actualiza sola ni avisa de
versiones nuevas.

## Instalar en el iPhone

No está en la App Store. Se instala desde un Mac con Xcode 27.3 y un Apple ID
gratuito.

1. Descarga el código y abre el proyecto:

   ```bash
   git clone --branch swift https://github.com/emilio-devesa/NeverRed.git
   ```

   ```bash
   open NeverRed/NeverRed.xcodeproj
   ```

2. En Xcode, entra en **Settings → Accounts**, añade tu Apple ID y, en **Manage
   Certificates**, crea uno de tipo **Apple Development**.
3. Averigua el identificador de tu equipo. Son los diez caracteres que siguen a
   `OU=`:

   ```bash
   security find-certificate -c "Apple Development" -p | openssl x509 -noout -subject
   ```

4. Crea el archivo `Config/Signing.local.xcconfig` con ese identificador y otro
   propio para la app. Git ignora este archivo:

   ```
   DEVELOPMENT_TEAM = XXXXXXXXXX
   PRODUCT_BUNDLE_IDENTIFIER = com.example.tunombre.neverred
   ```

   No cambies después el identificador de la app: el iPhone la trataría como otra
   distinta, sin tus datos.
5. Conecta el iPhone y activa en él **Ajustes → Privacidad y seguridad → Modo de
   desarrollador**.
6. En Xcode, elige el esquema **NeverRed-iOS** y tu iPhone, y pulsa **Run**.
7. Si el iPhone no deja abrirla, confía en tu Apple ID en **Ajustes → General → VPN
   y gestión de dispositivos**.

**A los 7 días deja de abrirse.** Es el límite de un Apple ID gratuito. Vuelve a
instalarla desde Xcode, encima de la que tienes, y tus datos seguirán ahí.
**No borres la app del iPhone:** se borraría también tu contabilidad.

## Venir de NeverRed 2

Las dos versiones guardan los datos en sitios distintos y no se pisan.

1. En NeverRed 2, pulsa **Exportar**.
2. En el Mac, cambia de nombre la app antigua, por ejemplo a «NeverRed 2», antes de
   arrastrar la nueva a Aplicaciones. Si no, la sustituirías.
3. En la app nueva, elige **Importar desde otro NeverRed** en la bienvenida, o
   **Ajustes → Importar un archivo**.
4. Comprueba que los saldos coinciden antes de dejar de usar la antigua.

También puedes volver: lo que exporta la versión 3 se puede importar en la 2.9.1.
Las diferencias entre las dos están en el [historial de cambios](CHANGELOG.md).

## Tus datos

- **Dónde están:** en el contenedor de la app. En el Mac es
  `~/Library/Containers/io.github.emilio-devesa.neverred`.
- **Copias automáticas:** la app guarda un historial en el mismo dispositivo. No
  sirve si lo pierdes o se estropea.
- **Exporta de vez en cuando** desde **Ajustes → Exportar mis datos** y guarda el
  archivo en otro sitio. Lleva toda tu contabilidad y no va cifrado.
- **Copia de seguridad del sistema:** la del iPhone y Time Machine incluyen tu
  contabilidad. Si haces la copia del iPhone en iCloud, va con ella.
- **Borrar la app:** en el iPhone borra los datos. En el Mac no: para eso usa
  **Borrar todos los datos**.

## Privacidad

- La app funciona sin conexión. Solo usa internet para las cotizaciones y para la
  telemetría, y las dos son opcionales.
- **Cotizaciones:** Alpha Vantage recibe el símbolo que consultas y tu clave. En el
  iPhone la clave está en el llavero; en el Mac, sin cifrar en un archivo que solo
  puede leer tu usuario.
- **Telemetría:** desactivada hasta que la aceptes. Envía cuántas veces por hora se
  usa cada función, la versión de la app, el sistema y un identificador inventado.
  Nunca importes, textos ni nombres. Se puede desactivar en Ajustes. Si compilas la
  app sin configurar un receptor, ni siquiera se pregunta.
- **Bloqueo:** tapa lo que se ve, pero no cifra los datos.

## Desarrollo

Swift 6 y SwiftUI, sin dependencias externas. Hace falta Xcode 27.3 y el simulador
de iOS 27.3.

- `Apps/`: la app de cada plataforma. `Config/`: versión y ajustes de compilación.
- `NeverRedKit/`: contabilidad, almacenamiento, mercado, telemetría e interfaz, con
  sus pruebas.

Pruebas rápidas, solo en el Mac:

```bash
swift test --package-path NeverRedKit
```

Comprobación completa antes de cada commit:

```bash
scripts/check.sh
```

Las normas y decisiones del proyecto están en [AGENTS.md](AGENTS.md), y los pasos
para publicar, en [docs/ops/releases.md](docs/ops/releases.md).
