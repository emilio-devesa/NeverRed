---
layout: page
title: Guía de uso
lang: gl
ref: /guia/
permalink: /gl/guia/
eyebrow: Documentación
description: Instalación en macOS, Windows e Linux, primeiros pasos e percorrido polas vistas de NeverRed.
---

<div class="doc-grid">
  <a class="doc-card" href="#instalar-en-macos-primera-vez">
    <h3>macOS</h3>
    <p>Primeira apertura, Gatekeeper e atallo polo Terminal.</p>
    <span aria-hidden="true">Ir á sección →</span>
  </a>
  <a class="doc-card" href="#instalar-en-windows-primera-vez">
    <h3>Windows</h3>
    <p>Instalador sen permisos de administrador, SmartScreen e ZIP portátil.</p>
    <span aria-hidden="true">Ir á sección →</span>
  </a>
  <a class="doc-card" href="#entrar">
    <h3>Primeiros pasos</h3>
    <p>Entrar, rexistrarse, probar a demo e entender a partida dobre.</p>
    <span aria-hidden="true">Ir á sección →</span>
  </a>
  <a class="doc-card" href="#diario">
    <h3>Diario e maior</h3>
    <p>Asentos, filtros, recorrentes, importación CSV e saldos por conta.</p>
    <span aria-hidden="true">Ir á sección →</span>
  </a>
  <a class="doc-card" href="#informes">
    <h3>Informes e ferramentas</h3>
    <p>Balance, conta de resultados, orzamentos, mercado e simuladores.</p>
    <span aria-hidden="true">Ir á sección →</span>
  </a>
  <a class="doc-card" href="#sincronizacion-entre-dispositivos">
    <h3>Sincronización</h3>
    <p>Estado entre dispositivos, conflitos e traballo sen conexión.</p>
    <span aria-hidden="true">Ir á sección →</span>
  </a>
  <a class="doc-card" href="#telemetria">
    <h3>Telemetría</h3>
    <p>Que se envía se a aceptas, a quen e como desactivala.</p>
    <span aria-hidden="true">Ir á sección →</span>
  </a>
</div>

## Instalar en macOS (primeira vez) {#instalar-en-macos-primera-vez}

1. Descarga o `.dmg` das [Releases](https://github.com/emilio-devesa/NeverRed/releases) (funciona en Intel e Apple Silicon), ábreo e arrastra **NeverRed** a **Aplicacións**.
2. Fai dobre clic en NeverRed. Como a app aínda non ten sinatura de pago de Apple, macOS bloquéaa coa mensaxe **Non se abriu “NeverRed.app”**. Non é un virus: preme **Feito**.

   ![Alerta de Gatekeeper]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Alerta.png' | relative_url }})
3. Abre **Axustes do Sistema → Privacidade e seguranza**, baixa ata a sección de seguranza e verás o aviso do bloqueo co botón **Abrir igualmente**. Prémeo e confirma unha vez máis.

   ![Abrir igualmente en Privacidade e seguranza]({{ '/assets/screenshots/NeverRed-MacOS-Ajustes-Privacidad-y-seguridad.png' | relative_url }})

   ![Confirmación]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Confirmación.png' | relative_url }})
4. A app arrinca o seu servidor e ábrese no teu navegador. Isto só pasa a primeira vez.

Necesita **Python 3**. Se a app non se abre, instálao desde [python.org](https://www.python.org/downloads/) ou escribe `xcode-select --install` no Terminal e volve abrila.

Desde aí ábrese con normalidade. As actualizacións seguintes chegan soas desde a app e non requiren repetir este paso.

> **Atallo polo Terminal**: se prefires saltar os pasos 2 e 3, executa unha soa vez `xattr -cr /Applications/NeverRed.app` antes do primeiro dobre clic (quita a marca de descarga desde Internet).

## Instalar en Windows (primeira vez) {#instalar-en-windows-primera-vez}

1. Descarga `NeverRed-setup-*.exe` das [Releases](https://github.com/emilio-devesa/NeverRed/releases) e fai dobre clic. O asistente está en español e **instala sen permisos de administrador** (para o teu usuario), con atallos no menú Inicio e, se os marcas, no escritorio.
2. Abre NeverRed desde o menú Inicio: arrinca o seu servidor e ábrese no teu navegador. Non tes que instalar Python nin nada máis.
3. O primeiro arranque pode amosar o aviso de SmartScreen (**“Windows protexeu o teu PC”**). Non é un virus: preme **Máis información → Executar igualmente**. Só pasa a primeira vez. O programa non ten, a propósito, certificado Authenticode, igual que non asinamos con certificado de Apple; a integridade garántea a sinatura Ed25519 que acompaña cada release.

Os teus datos quedan en `%APPDATA%\NeverRed` e **consérvanse** se algún día desinstalas (Aplicacións e características → NeverRed quita o programa, non os datos). As actualizacións chegan soas desde a app.

Tamén hai un **ZIP portátil** (`NeverRed-windows-*-portable.zip`) para levala nun cartafol sen instalar; precisa Python 3.12 no equipo (arrinca con `NeverRed.bat` e detense con `NeverRed-stop.bat`).

## Entrar {#entrar}

Empézase polo inicio de sesión, coa caixa **Lémbrame a próxima vez**.
Enriba ves quen usou a app neste navegador, con avatar, nome e correo
enmascarado (`dem***@...`): un clic e só pide o contrasinal.
Es novo? Lapela **Rexistrarse**. Curioso? **Probar a demo**, sempre a última
da lista: entras directamente con 6 meses de datos de exemplo, sen contrasinal.
Cada visitante ten a súa propia demo, que se borra ao cabo dunhas horas.

Nun equipo compartido, desmarca **Lémbrame a próxima vez**. Desde a 2.17.0, así
o navegador non garda o teu nome, o teu correo nin unha copia do teu libro (só
os cambios que aínda non se subiron), e a sesión remata ao pechalo.

Se o servidor non responde, **Traballar sen conexión** abre a copia do teu libro
sen pedir o contrasinal. Desde a 2.18.0 funciona se entraches con **Lémbrame a
próxima vez** neste navegador, non pechaches a sesión e a usaches con conexión
nos últimos 30 días. O que cambies súbese ao volver a conexión.

O botón do sol ou da lúa, na pantalla de entrada e na cabeceira, cambia entre o
tema claro e o escuro. De inicio usa o do sistema; se escolles o outro, este
navegador lémbrao.

Desde a 2.15.0 a app está dispoñible en dez idiomas: español, galego, inglés,
portugués, alemán, francés, italiano, xaponés, chinés e ruso. De inicio usa o
do teu navegador; cámbialo na pantalla de entrada ou no menú da túa conta →
**Idioma**, e a túa conta lémbrao en todos os teus dispositivos e para os
correos. Os números, as datas e os meses seguen o idioma escollido. As túas
contas e os teus asentos non se traducen: son os teus datos.

## Primeiros pasos {#primeros-pasos}

Desde a 2.21.0, a primeira vez que entras cunha conta nova, un percorrido de nove pasos ensínache a usar NeverRed co teu propio libro. Unha ficha di que facer, sinala onde e escurece o resto:

1. As túas contas e os seus saldos iniciais.
2. As túas categorías de gasto.
3. Un asento entre dúas contas ou máis.
4. O libro diario.
5. O libro maior.
6. Os informes.
7. Os orzamentos.
8. O mercado e os simuladores.
9. As demais opcións, no menú da túa conta.

O que engadas gárdase no teu libro, e ao gardalo o percorrido pasa ao paso seguinte. Podes **Saltar paso** ou **Deixar o percorrido**, tamén con Escape. Se se corta, a próxima vez segue onde ía, tamén noutro dispositivo; se o deixas, non volve saír só. Para repetilo, ou se xa usabas NeverRed, escolle **Primeiros pasos** no [menú da túa conta](#tu-cuenta).

## A idea en 30 segundos {#la-idea-en-30-segundos}

Cada movemento anótase **dúas veces** polo mesmo importe: unha no **debe** e outra no **haber**. Exemplo: cobras 1.500 € → `Debe: Banco 1.500` / `Haber: Soldos 1.500`. Se algo non cadra, NeverRed non te deixa gardar. Cada importe admite dous decimais e como máximo 9.999.999.999.999,99. Escríbeo sen separar os milleiros, como 1234,56.

## Lapelas {#pestanas}

Arriba hai catro lapelas: **Inicio**, **Contabilidade**, **Orzamentos** e **Ferramentas**. Contabilidade agrupa Diario, Maior, Contas e Informes e, ao volver, abre o último que usaches. As frechas do teclado pasan dunha lapela a outra. Á dereita: os indicadores de sincronización e de cadre, o botón de tema e o menú co teu nome (ver [A túa conta](#tu-cuenta)).

## Inicio {#inicio}

Vista xeral: atallos (novo asento, soldo, gasto, transferencia) e, debaixo, os avisos de copia e de orzamento. Despois, os indicadores (patrimonio neto, activo, pasivo e resultado do mes) coa súa variación fronte ao mes anterior; o resultado compárase co mes anterior ata o mesmo día. Debaixo, a gráfica de ingresos vs gastos (6 meses) coa taxa de aforro do mes, **En que se vai o diñeiro?** (o gasto do mes por categoría, cun trazo na media dos tres meses anteriores ata o mesmo día), e, ao final, os últimos asentos, co seu debe e o seu haber e un botón **Editar** en cada un, xunto á ecuación fundamental en directo coa explicación da partida dobre. Se levas máis de 30 días sen exportar unha copia, verás un recordatorio cun botón directo (exportar conta como feito). Desde a 2.22.0, os atallos propoñen as contas de número máis pequeno (570 e 700, 600 e 570…) e lembran neste navegador as que uses ao gardar (sen **Lémbrame a próxima vez**, ata que peches a páxina).

## Diario {#diario}

O libro de todos os teus asentos: créaos (con N liñas), edítaos, **duplícaos**, márcaos como **↻ Mensual**, bórraos e búscaos. Amósanse mes a mes con **‹ Mes anterior / Mes seguinte ›** enriba da lista (50 de cada vez, co botón **Amosar máis** se hai máis). Se escolles un rango de **datas Desde/Ata** (mesmo abranguendo varios meses), a navegación por mes ocúltase e o título amosa o rango; **Volver ao mes en curso** quita o filtro. O botón **Importar CSV** serve para traer movementos do banco (`data;descrición;importe`): recoñece o separador, a codificación, as datas e as columnas, e antes de gardar amosa os totais, as filas que non entende e os posibles duplicados.

Debaixo están os **Asentos recorrentes**: modelos mensuais (soldo, aluguer) e o botón **Xerar pendentes**, que crea o que falte sen duplicados.

Se instalaches NeverRed desde o navegador, mantén premida a súa icona (nun ordenador, clic co botón dereito) e escolle **Novo asento** (desde a 2.23.0; o iPhone e o iPad non o permiten).

## Maior {#mayor}

Movementos e saldo acumulado de cada conta, coa súa natureza (**debedora**: Activo/Gasto; **acredora**: Pasivo/Patrimonio/Ingreso) e un filtro de texto. Ao entrar ábrese a conta con máis movementos. No activo e no pasivo, unha gráfica amosa a evolución do saldo; tócaa ou sinálaa para ver o saldo de cada día. A ligazón **Vista mensual** amosa un mes coa súa navegación (‹ Mes anterior / Mes seguinte ›) e unha liña de **saldo inicial**; **Vista global** volve á lista completa.

## Contas {#cuentas}

O teu plan de contas en 5 tipos. Crea, edita ou arquiva contas: arquivar oculta a conta dos despregables, pero o seu saldo segue contando en todos os informes. Se editas ou duplicas un asento que usa unha conta arquivada, consérvaa e aparece marcada como “arquivada”. Desde a 2.21.0, ao crear unha conta de activo ou de pasivo podes poñer o seu **saldo inicial**: canto hai ou canto debes hoxe. Gárdase como un asento con data de hoxe contra “Capital inicial”. Se a conta aínda non ten movementos, tamén podes poñelo ao editala.

## Informes {#informes}

Balance e conta de resultados lado a lado arriba. Debaixo, **Do ingreso ao aforro** (cada gasto do mes restado dos ingresos ata o que queda, co seu propio selector de mes), a **taxa de aforro** dos últimos 12 meses e o **gasto de cada día** das últimas 26 semanas (toca un día para ver o seu importe; tamén en táboa, por días e por semanas). Despois, **Evolución dos activos** e **Evolución dos pasivos** (saldo diario de ~180 días máis o seu total, co valor baixo o punteiro e unha táboa de peches de mes) e o **Balance de comprobación** (descargable en CSV): as tres fichas préganse para unha páxina máis compacta. A ligazón **Vista mensual** do resultado amosa un mes coa súa navegación (‹ Mes anterior / Mes seguinte ›); **Volver á vista acumulada** recupera o total.

## Orzamentos {#presupuestos}

Unha lapela propia cos **orzamentos do mes**: pon un límite a cada conta de gasto e avísase ao 80 % e ao superalo. Un trazo en cada barra marca canto do mes xa pasou: se a barra o supera, vas por riba do ritmo, supoñendo un gasto repartido por igual (un aluguer a principio de mes adiántaa). Os avisos aparecen tamén en Inicio, coas palabras “Preto do límite” ou “Superado”; a barra dun orzamento superado vese raiada.

## Ferramentas {#herramientas}

Tres utilidades que non tocan a túa contabilidade.

**Mercado**: engade tickers de valores cotizados (AAPL, GOOG, AIR.MC…) e ve a súa gráfica dos últimos meses en verde (á alza), vermello (á baixa) ou branco (lateral), con máximos, mínimos e variación do período; o nome de cada ticker liga coa súa ficha en Yahoo Finance. Necesitas a túa **clave gratuíta de Alpha Vantage** (25 consultas/día): pídela nun minuto en [alphavantage.co/support](https://www.alphavantage.co/support/) e pégala ao pé da lapela. Cada usuario garda a súa; a app ensínache canta cota diaria che queda e garda cada serie en caché 24 h para non gastala. Os tickers reordénanse arrastrándoos (ou con ↑/↓) e a orde consérvase. Se algo falla, a mensaxe dite se é a conexión, o ritmo de consultas ou a cota diaria.

**Simulador de préstamos**: importe, TIN anual, anos, capitalización (diaria, mensual, trimestral, semestral ou anual) e periodicidade da cota → cota francesa, total, xuros e TAE, con gráfica anual apilada (capital/xuros) e táboa ano por ano. En **Carencia, comisións e amortizacións anticipadas**: meses de carencia, comisións de apertura e de amortización anticipada, amortizacións parciais (reducindo a cota ou o prazo) e cancelación total nun mes dado.

**Simulador de rendementos**: capital inicial, achega (coa súa frecuencia e o seu momento), rendibilidade anual, capitalización e anos → achegado, valor final e ganancia con xuro composto, con gráfica anual apilada e táboa ano por ano. En **Suba de achegas, retiradas, comisións, impostos e inflación**: suba anual, retiradas, comisión de xestión, imposto sobre a ganancia e inflación.

Os dous recalculan sós ao cambiar calquera dato (tamén con Intro ou co botón **Calcular**). Son estimacións.

Todo se calcula no teu navegador: non se garda nin se envía nada.

## A túa conta {#tu-cuenta}

O botón co teu nome, arriba á dereita, abre o menú da túa conta. Arriba de todo, **Primeiros pasos** repite o [percorrido](#primeros-pasos). En **Conta**: cambiar o nome, o correo ou o contrasinal, a [verificación en dous pasos](#dos-pasos), o idioma, ver as sesións activas, co navegador e o sistema de cada unha (e pechar as outras), a telemetría e, na app de escritorio, **Buscar actualizacións ao abrir**. Se a túa conta é administradora, tamén [**Administrar contas**](#administrar-cuentas). En **Datos**: exportar, importar, o historial, as [copias automáticas](#copias-automaticas) da app de escritorio e a moeda. Á parte e en vermello, as **Accións que borran datos**: borrar todo ou eliminar a túa conta con todos os seus datos. **Saír** pecha a sesión. O menú péchase con Escape ou tocando fóra. Esqueciches o contrasinal? A ligazón de recuperación da pantalla de entrada chega por correo, e só se o servidor ten SMTP configurado (`NEVERRED_SMTP_*`, ver [Despregamento]({{ '/gl/despliegue/' | relative_url }}#variables)). A app de escritorio non pode enviala: sigue os pasos do [apartado seguinte](#recuperar-sin-correo).

Desde a 2.23.0, para **Cambiar correo** escribes o novo e o teu contrasinal (e o teu código, se usas a verificación). Se o servidor envía correos, chega un código ao enderezo novo e nada cambia ata que o escribes; ao anterior avísaselle.

Tamén desde a 2.23.0, se o servidor envía correos, chégache un aviso cando cambian o teu contrasinal, o teu correo, a túa verificación en dous pasos ou os teus códigos de recuperación, cando se elimina a túa conta e cando se entra nela desde un navegador novo. Se non fuches ti, cambia o contrasinal: as demais sesións péchanse.

Un contrasinal leva 8 caracteres ou máis. Desde a 2.23.0 non podes escoller un dos que se proban primeiro: os máis comúns, unha fila do teclado, algo repetido, ou o teu nome ou o teu correo. Tres ou catro palabras seguidas son un bo contrasinal.

## Recuperar o contrasinal sen correo {#recuperar-sin-correo}

Se outra conta desa instalación é administradora, pode crearche a ligazón en [Administrar contas](#administrar-cuentas) (desde a 2.22.0). Se non, sigue estes pasos.

A app de escritorio non pode enviar correos, pero desde a 2.18.0 pode escribir a ligazón nun ficheiro do teu equipo:

1. Pecha NeverRed, agarda medio minuto a que se apague e ábrea con `NEVERRED_DEBUG=1`:
   - macOS, no Terminal: `NEVERRED_DEBUG=1 /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_DEBUG=1 ./NeverRed-X.Y.Z.AppImage`
   - Windows, no **Símbolo do sistema**: primeiro `set NEVERRED_DEBUG=1` e despois `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Na pantalla de entrada, preme **Esqueciches o contrasinal?**, escribe o correo da túa conta e preme **Enviar ligazón**.
3. Abre `server.log` e copia no navegador a ligazón que contén `#reset=`. Vale unha hora e unha soa vez. O ficheiro está en `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) ou `%APPDATA%\NeverRed` (Windows).
4. Escribe o contrasinal novo, pecha NeverRed e ábrea como sempre.

## Verificación en dous pasos {#dos-pasos}

Desde a 2.20.0 podes pedir, ademais do contrasinal, un código de 6 cifras que sae no teu móbil e cambia cada 30 segundos: así ninguén entra só co teu contrasinal. Ofrécese ao crear a conta e, se xa tiñas unha, a próxima vez que entres. **Agora non** déixaa para despois; actívala cando queiras no menú da túa conta → **Verificación en dous pasos**. Nun servidor público é obrigatoria.

1. Instala no móbil unha aplicación de códigos: Google Authenticator, Microsoft Authenticator, Aegis…
2. Escanea con ela o código QR. Se NeverRed está aberta nese mesmo móbil, usa **Non podes escanealo?**.
3. Escribe as 6 cifras e preme **Activar**. As demais sesións péchanse.
4. Garda os dez **códigos de recuperación** fóra do móbil. Cada un serve para entrar unha vez sen a aplicación, e non se volven amosar.

Tamén se pide un código para borrar todo, eliminar a conta, cambiar o contrasinal ou restaurar unha versión. Cada código vale unha soa vez: para dúas cousas seguidas, agarda polo seguinte. Se non acepta un código correcto, comproba que o móbil e o equipo están en hora.

No mesmo sitio podes **Cambiar de móbil**, crear **Códigos de recuperación novos** ou **Quitar a verificación**.

## Entrar sen o móbil nin os códigos {#sin-movil}

Sen o móbil, entra cun código de recuperación: cando se che pida o código, preme **Usar un código de recuperación**. Se tampouco os tes e NeverRed está no teu equipo:

1. Pecha NeverRed, agarda medio minuto a que se apague e ábrea con `NEVERRED_2FA_OFF` e o correo da túa conta:
   - macOS, no Terminal: `NEVERRED_2FA_OFF=ti@correo.com /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_2FA_OFF=ti@correo.com ./NeverRed-X.Y.Z.AppImage`
   - Windows, no **Símbolo do sistema**: primeiro `set NEVERRED_2FA_OFF=ti@correo.com` e despois `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Entra co teu contrasinal, que non cambia.
3. Pecha NeverRed e ábrea coma sempre. Podes activala outra vez no menú da túa conta.

Se NeverRed está nun servidor, pídello a quen o administra: desde a 2.22.0 quítaa en [Administrar contas](#administrar-cuentas). **Esqueciches o contrasinal?** non a quita.

## Administrar contas {#administrar-cuentas}

Desde a 2.22.0, a primeira conta de cada instalación é **administradora** (se xa había varias, a máis antiga). No menú da súa conta ten **Administrar contas**: a lista de todas, co seu nome, o seu correo, o espazo que ocupan e se usan a verificación en dous pasos. Desde a 2.23.0 pódese buscar por nome ou por correo. Da contabilidade dos demais non ve nada máis. En cada conta pode:

- **Facer administradora** ou **Facer normal**. Á primeira non se lle pode quitar o rol.
- **Restablecer contrasinal**: crea unha ligazón para escoller outro, que vale unha hora e unha soa vez. Se o servidor envía correos, chégalle a esa persoa; se non, como na app de escritorio, amósase para que lla deas ti.
- **Quitar a verificación** en dous pasos a quen quedou sen o móbil e sen os códigos.
- **Suspender** (desde a 2.23.0): pecha as súas sesións e non a deixa entrar. Os seus datos non se tocan, e **Reactivar** desfaino.
- **Eliminar** (desde a 2.23.0): borra a conta e toda a súa contabilidade, por exemplo se o pide alguén que xa non pode entrar. Non se pode desfacer.

Cada cambio pide o contrasinal de quen o fai, e o seu código se usa a verificación. Se hai correo, avísase á outra persoa. A única conta administradora non se pode eliminar mentres haxa outras. As administradoras non se poden suspender nin eliminar: antes hai que facelas normais.

Se tes un servidor, mira en Despregamento [que facer coa primeira conta]({{ '/gl/despliegue/' | relative_url }}#primera-cuenta).

## Sincronización entre dispositivos {#sincronizacion-entre-dispositivos}

O indicador de sincronización, na cabeceira, amosa o estado: ✓ sincronizado, ● subindo, ⚠ revisar. Se editas en dous sitios á vez, a app avísate e escolles: recargar eses datos ou manter os teus. O aviso di cantos asentos cambian en cada copia, e a que descartes pasa antes ao [historial](#historial). E se desde outro dispositivo se borrou todo, a app pregúntache antes de volver subir a túa copia. Desde a 2.23.0, ao volver á app vese o que cambiases noutro dispositivo.

Se o servidor non responde ao entrar, a pantalla de entrada ofrece **Reintentar conexión** e **Traballar sen conexión** ([cando se pode](#entrar)). Se a conexión cae mentres traballas, un aviso dío, os cambios quedan nese navegador e a app, que busca o servidor cada 20 segundos, súbeos cando volve. Se o libro tamén cambiou noutro sitio, pregúntache antes: os teus datos nunca se substitúen sós. Se saes con cambios sen sincronizar, avísate.

## Historial e copias {#historial}

O grupo **Datos** do menú da túa conta reúne Exportar, Importar e **Historial**, que amosa as versións gardadas no servidor: como moito unha automática por hora, outra ao importar, outra da copia que descartas nun conflito e outra antes de restaurar. Podes descargalas ou restauralas. Gárdanse as últimas 20 (5 MB por usuario), ou menos se o servidor queda sen sitio para o historial. **Borrar todo** pide o teu contrasinal e elimínaas todas agás unha copia do que borras, por se cambias de idea. Aínda así non substitúen unha copia de seguridade: exporta o teu JSON de cando en vez.

Se os teus datos gardados se danan, a app explícao e ofrece restaurar a última versión válida. Se importas un ficheiro non válido, os teus datos non cambian. Se trae números de asento repetidos, a app vólveos numerar e o resumo di cantos.

## Copias automáticas (app de escritorio) {#copias-automaticas}

Desde a 2.23.0, cada día que se usa, a app de escritorio garda unha copia de todas as contas no cartafol `backups` dos teus datos e conserva as 14 últimas. No menú da túa conta → **Copias automáticas**, unha conta administradora pode escoller outro cartafol, mellor noutro disco ou no da túa nube, ou apagalas. Alí cada equipo ten o seu. Se o cartafol non aparece, a app avísao en Inicio. Van sen cifrar: quen poida abrir o cartafol pode lelas.

## Recuperar unha copia automática {#recuperar-copia}

A copia leva todas as contas tal como estaban ese día; o anotado despois non está. Se só queres desfacer algo teu, mira antes o **Historial**.

1. Pecha NeverRed e agarda medio minuto a que se apague.
2. No cartafol dos teus datos, cambia o nome de `neverred.db` a `neverred-antes.db` e fai o mesmo con `neverred.db-wal` e `neverred.db-shm`, se están. É `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) ou `%APPDATA%\NeverRed` (Windows).
3. Copia alí a que queiras, por exemplo `backups/neverred-20261230-101500.db` (ano, mes, día e hora), e chámalle `neverred.db`.
4. Abre NeverRed e entra co correo e o contrasinal que tiñas ese día. Se avisa de que hai dúas versións, escolle **Recargar eses datos**.

Noutro equipo, a verificación en dous pasos pide un código de recuperación e hai que volver escribir a clave de Alpha Vantage.

## Telemetría (opcional) {#telemetria}

Está **desactivada** ata que a aceptes. Se a aceptas, rexístrase cantas veces usas cada función e a que hora, a versión da app, o sistema operativo e o número de envíos. Desde a 2.13.0 cóntanse tamén os gardados e importacións fallidos (só o tipo de erro), os tempos de carga e de gardado por tramos, os teus primeiros pasos (benvida, primeira conta, primeiro asento, primeira copia), os asentos da demo á parte, o modo de instalación (escritorio, Docker ou servidor), a versión principal do sistema, as contas activas por día e o tamaño do libro por tramos. Desde a 2.15.0, tamén o idioma da interface e o país aproximado, que o receptor deduce do enderezo IP de cada envío sen gardar o enderezo. Nunca importes, textos, nomes, correos nin mensaxes de erro.

Nos paquetes oficiais estes datos envíanse a quen mantén NeverRed cun identificador aleatorio e fixo da túa instalación: son seudónimos, non anónimos. Gárdanse sen prazo, para comparar como se usa NeverRed dun ano a outro. Desde o código ou con Docker non hai receptor e nada sae do teu servidor.

Podes cambiala no menú da túa conta → **Telemetría**. Ao desactivala bórrase o gardado no teu equipo, pero o xa enviado queda no receptor. Desde a 2.9.2 volve preguntarse a quen a tiña aceptada, porque agora se explica mellor que se envía, e outra vez na 2.13.0 e na 2.15.0, porque se envían máis datos. Mentres non respondas, non se rexistra nada.

## Pechar a app (macOS e Windows) {#cerrar-la-app}

En macOS NeverRed vive no Dock mentres está aberta. Ao saír (cmd+Q ou clic dereito → Saír) o servidor detense sen deixar actividade en segundo plano. En Windows pecha a xanela do navegador: non queda nada executándose no teu usuario. Nos dous sistemas, se pechas a **última lapela** de NeverRed no navegador, todo se apaga só nuns 20 segundos. As túas outras lapelas non se ven afectadas.

## Se o porto 8000 está ocupado {#puerto}

Desde a 2.18.0, se outro programa usa o porto 8000, a app de escritorio abre no primeiro libre ata o 8009. O navegador garda por separado o de cada porto (o tema escollido e a copia para traballar sen conexión); os teus datos son sempre os mesmos.

## Actualizacións (todas as plataformas) {#actualizaciones}

Ao abrir a app compróbase se hai versión nova: verás o diálogo do sistema cos cambios e tres opcións: **Instalar** (descarga, substitúe e reabre soa), **Omitir esta versión** ou **Máis tarde**.

Para sabelo, a app pregunta a GitHub, que ve o teu enderezo IP pero ningún dato teu; con mala conexión agarda 6 segundos como moito. Desde a 2.18.0 podes apagalo no menú da túa conta → **Buscar actualizacións ao abrir**: vale para todos os que usan esa instalación e, desde a 2.23.0, só o cambia unha conta administradora.
