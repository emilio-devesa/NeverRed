# NeverRed — Historial de cambios

El historial hasta la 2.9.1 está en la
[rama `legacy`](https://github.com/emilio-devesa/NeverRed/blob/legacy/CHANGELOG.md).

## v3.0.0 — app nativa para iPhone y Mac
Sin publicar. Versión preliminar. Reescribe NeverRed como app nativa de Apple. Ya no
hay servidor, navegador ni cuentas de usuario: la contabilidad está solo en el
dispositivo. Importa los datos de la 2.9.1 y exporta en su mismo formato.

**Requisitos:** iOS 27.3 o macOS 27.3. Windows, Linux y Docker siguen en la 2.9.1.

**Novedades**

- Historial de copias más largo: las 20 últimas, una por día de los últimos 30 días y una
  por mes de los últimos 12, hasta 50 MB. La 2.9.1 guarda 20 y 5 MB.
- Si los datos se dañan, se abre la última copia válida y se conserva el archivo
  dañado.
- Cuentas archivadas visibles, que se pueden recuperar.
- Bloqueo opcional con Face ID, Touch ID, código o contraseña.
- Gráficas que se pueden leer y escuchar con VoiceOver, letra del tamaño elegido en
  el sistema, «Aumentar contraste» y atajos de teclado en el Mac.

**Diferencias contables con la 2.9.1**

- **Balance de un mes:** saldos acumulados a fin de mes, no solo los movimientos del
  mes.
- **Orden dentro de un día:** por número de asiento, para que los saldos intermedios
  no cambien de orden.
- **Importes:** se rechaza el tercer decimal y lo ambiguo, como `1.234`.
- **Asiento de apertura con más deudas que dinero:** la diferencia va al debe de
  Capital inicial. Antes el asiento no cuadraba.
- **Asientos recurrentes:** el mes del asiento de origen cuenta como generado y
  retrasar el reloj no los repite.
- **Cuenta usada por un recurrente:** al eliminarla, se archiva.
- **Aviso de presupuesto:** desde el 80 % exacto en todas las pantallas.

**Ya no está**

- La importación de movimientos del banco en CSV.
- Los usuarios con contraseña, la sincronización entre dispositivos y la entrada de
  demostración.
- Las actualizaciones automáticas: cada versión se descarga a mano.

**Telemetría:** sigue siendo opcional y está desactivada hasta que se acepta. Sin
aceptarla no se crea ni se envía nada. En el receptor, cada instalación es nueva.
