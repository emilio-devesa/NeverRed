---
layout: page
title: Guia de utilização
lang: pt
ref: /guia/
permalink: /pt/guia/
eyebrow: Documentação
description: Instalação em macOS, Windows e Linux, primeiros passos e percurso pelos ecrãs do NeverRed.
---

<div class="doc-grid">
  <a class="doc-card" href="#instalar-en-macos-primera-vez">
    <h3>macOS</h3>
    <p>Primeira abertura, Gatekeeper e atalho pelo Terminal.</p>
    <span aria-hidden="true">Ir para a secção →</span>
  </a>
  <a class="doc-card" href="#instalar-en-windows-primera-vez">
    <h3>Windows</h3>
    <p>Instalador sem permissões de administrador, SmartScreen e ZIP portátil.</p>
    <span aria-hidden="true">Ir para a secção →</span>
  </a>
  <a class="doc-card" href="#entrar">
    <h3>Primeiros passos</h3>
    <p>Entrar, registar-se, experimentar a demo e perceber as partidas dobradas.</p>
    <span aria-hidden="true">Ir para a secção →</span>
  </a>
  <a class="doc-card" href="#diario">
    <h3>Diário e razão</h3>
    <p>Lançamentos, filtros, recorrentes, importação CSV e saldos por conta.</p>
    <span aria-hidden="true">Ir para a secção →</span>
  </a>
  <a class="doc-card" href="#informes">
    <h3>Relatórios e ferramentas</h3>
    <p>Balanço, demonstração de resultados, orçamentos, mercado e simuladores.</p>
    <span aria-hidden="true">Ir para a secção →</span>
  </a>
  <a class="doc-card" href="#sincronizacion-entre-dispositivos">
    <h3>Sincronização</h3>
    <p>Estado entre dispositivos, conflitos e trabalho sem ligação.</p>
    <span aria-hidden="true">Ir para a secção →</span>
  </a>
  <a class="doc-card" href="#telemetria">
    <h3>Telemetria</h3>
    <p>O que se envia se a aceitares, a quem e como a desativar.</p>
    <span aria-hidden="true">Ir para a secção →</span>
  </a>
</div>

## Instalar em macOS (primeira vez) {#instalar-en-macos-primera-vez}

1. Descarrega o `.dmg` das [Releases](https://github.com/emilio-devesa/NeverRed/releases) (funciona em Intel e Apple Silicon), abre-o e arrasta o **NeverRed** para **Aplicações**.
2. Faz duplo clique no NeverRed. Como a app ainda não tem assinatura paga da Apple, o macOS bloqueia-a com a mensagem **Não foi possível abrir “NeverRed.app”**. Não é um vírus: clica em **OK**.

   ![Alerta do Gatekeeper]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Alerta.png' | relative_url }})
3. Abre **Definições do Sistema → Privacidade e segurança**, desce até à secção de segurança e verás o aviso do bloqueio com o botão **Abrir mesmo assim**. Clica nele e confirma mais uma vez.

   ![Abrir mesmo assim em Privacidade e segurança]({{ '/assets/screenshots/NeverRed-MacOS-Ajustes-Privacidad-y-seguridad.png' | relative_url }})

   ![Confirmação]({{ '/assets/screenshots/NeverRed-MacOS-GateKeeper-Confirmación.png' | relative_url }})
4. A app arranca o seu servidor e abre-se no teu navegador. Isto só acontece da primeira vez.

Precisa de **Python 3**. Se a app não abrir, instala-o a partir de [python.org](https://www.python.org/downloads/) ou escreve `xcode-select --install` no Terminal e volta a abri-la.

A partir daí abre-se normalmente. As atualizações seguintes chegam sozinhas pela app e não exigem repetir este passo.

> **Atalho pelo Terminal**: se preferires saltar os passos 2 e 3, executa uma única vez `xattr -cr /Applications/NeverRed.app` antes do primeiro duplo clique (retira a marca de descarga da Internet).

## Instalar em Windows (primeira vez) {#instalar-en-windows-primera-vez}

1. Descarrega `NeverRed-setup-*.exe` das [Releases](https://github.com/emilio-devesa/NeverRed/releases) e faz duplo clique. O assistente usa o idioma do teu Windows (ou pergunta-te, se não o tiver) e **instala sem permissões de administrador** (para o teu utilizador), com atalhos no menu Iniciar e, se os assinalares, no ambiente de trabalho.
2. Abre o NeverRed a partir do menu Iniciar: arranca o seu servidor e abre-se no teu navegador. Não precisas de instalar Python nem mais nada.
3. No primeiro arranque pode aparecer o aviso do SmartScreen (**“O Windows protegeu o computador”**). Não é um vírus: clica em **Mais informações → Executar mesmo assim**. Só acontece da primeira vez. O programa não tem, de propósito, certificado Authenticode, tal como não assinamos com certificado da Apple; a integridade é garantida pela assinatura Ed25519 que acompanha cada release.

Os teus dados ficam em `%APPDATA%\NeverRed` e **conservam-se** se um dia desinstalares (Aplicações e funcionalidades → NeverRed remove o programa, não os dados). As atualizações chegam sozinhas pela app.

Também há um **ZIP portátil** (`NeverRed-windows-*-portable.zip`) para o levar numa pasta sem instalar; precisa de Python 3.12 no computador (arranca com `NeverRed.bat` e para com `NeverRed-stop.bat`).

## Entrar {#entrar}

Começa-se pelo início de sessão, com a caixa **Lembrar-me da próxima vez**.
Por cima vês quem usou a app neste navegador, com avatar, nome e email
mascarado (`dem***@...`): um clique e só pede a palavra-passe.
És novo? Separador **Registar**. Curioso? **Experimentar a demo**, sempre a
última da lista: entras diretamente com 6 meses de dados de exemplo, sem
palavra-passe. Cada visitante tem a sua própria demo, que é apagada ao fim de algumas horas.

Num computador partilhado, desmarca **Lembrar-me da próxima vez**. Desde a
2.17.0, assim o navegador não guarda o teu nome, o teu email nem uma cópia do
teu livro (só as alterações ainda por enviar), e a sessão termina ao fechá-lo.

Se o servidor não responder, **Trabalhar sem ligação** abre a cópia do teu livro
sem pedir a palavra-passe. Desde a 2.18.0 funciona se entraste com **Lembrar-me
da próxima vez** neste navegador, não terminaste a sessão e a usaste com ligação
nos últimos 30 dias. O que mudares é enviado quando a ligação voltar.

O botão do sol ou da lua, no ecrã de entrada e no cabeçalho, alterna entre o
tema claro e o escuro. Por omissão usa o do sistema; se escolheres o outro,
este navegador lembra-se.

Desde a 2.15.0 a app está disponível em dez idiomas: espanhol, galego, inglês,
português, alemão, francês, italiano, japonês, chinês e russo. Por omissão usa
o do teu navegador; muda-lo no ecrã de entrada ou no menu da tua conta →
**Idioma**, e a tua conta lembra-o em todos os teus dispositivos e para os
emails. Os números, as datas e os meses seguem o idioma escolhido. As tuas
contas e os teus lançamentos não se traduzem: são os teus dados.

## Primeiros passos {#primeros-pasos}

Desde a 2.21.0, da primeira vez que entras com uma conta nova, uma visita de nove passos ensina-te a usar o NeverRed com o teu próprio livro. Uma ficha diz o que fazer, indica onde e escurece o resto:

1. As tuas contas e os seus saldos iniciais.
2. As tuas categorias de gasto.
3. Um lançamento entre duas ou mais contas.
4. O diário.
5. O razão geral.
6. Os relatórios.
7. Os orçamentos.
8. O mercado e os simuladores.
9. As outras opções, no menu da tua conta.

O que adicionares fica guardado no teu livro e, ao guardá-lo, a visita avança para o passo seguinte. Podes **Saltar passo** ou **Sair da visita**, também com Escape. Se for interrompida, da próxima vez continua onde ia, também noutro dispositivo; se saíres, não volta a abrir sozinha. Para a repetir, ou se já usavas o NeverRed, escolhe **Primeiros passos** no [menu da tua conta](#tu-cuenta).

## A ideia em 30 segundos {#la-idea-en-30-segundos}

Cada movimento regista-se **duas vezes** pelo mesmo montante: uma a **débito** e outra a **crédito**. Exemplo: recebes 1500 € → `Débito: Banco 1500` / `Crédito: Ordenados 1500`. Se algo não bater certo, o NeverRed não te deixa guardar. Cada montante admite duas casas decimais e no máximo 9 999 999 999 999,99. Escreve-o sem separar os milhares, como 1234,56.

## Separadores {#pestanas}

Em cima há quatro separadores: **Início**, **Contabilidade**, **Orçamentos** e **Ferramentas**. Contabilidade agrupa Diário, Razão, Contas e Relatórios e, ao voltares, abre o último que usaste. As setas do teclado passam de um separador para outro. À direita: os indicadores de sincronização e de equilíbrio, o botão de tema e o menu com o teu nome (ver [A tua conta](#tu-cuenta)).

## Início {#inicio}

Vista geral: atalhos (novo lançamento, ordenado, gasto, transferência) e, por baixo, os avisos de cópia de segurança e de orçamento. Depois, os indicadores (património líquido, ativo, passivo e resultado do mês) com a variação face ao mês anterior; o resultado compara-se com o mês anterior até ao mesmo dia. Por baixo, o gráfico de rendimentos vs gastos (6 meses) com a taxa de poupança do mês, **Para onde vai o dinheiro?** (o gasto do mês por categoria, com um traço na média dos três meses anteriores até ao mesmo dia), e, no fim, os últimos lançamentos, cada um com o seu débito e crédito e um botão **Editar**, ao lado da equação fundamental ao vivo com a explicação das partidas dobradas. Se não exportares uma cópia há mais de 30 dias, verás um lembrete com um botão direto (exportar conta como feito). Desde a 2.22.0, os atalhos propõem as contas de número mais pequeno (570 e 700, 600 e 570…) e lembram neste navegador as que usares ao guardar (sem **Lembrar-me da próxima vez**, até fechares a página).

## Diário {#diario}

O livro de todos os teus lançamentos: cria-os (com N linhas), edita-os, **duplica-os**, marca-os como **↻ Mensal**, apaga-os e procura-os. Mostram-se mês a mês com **‹ Mês anterior / Mês seguinte ›** por cima da lista (50 de cada vez, com o botão **Mostrar mais** se houver mais). Se escolheres um intervalo de **datas Desde/Até** (mesmo abrangendo vários meses), a navegação por mês esconde-se e o título mostra o intervalo; **Voltar ao mês atual** retira o filtro. O botão **Importar CSV** serve para trazer movimentos do banco (`data;descrição;montante`): reconhece o separador, a codificação, as datas e as colunas, e antes de guardar mostra os totais, as linhas que não entende e os possíveis duplicados.

Por baixo ficam os **Lançamentos recorrentes**: modelos mensais (ordenado, renda) e o botão **Gerar pendentes**, que cria o que faltar sem duplicados.

Se instalaste o NeverRed a partir do navegador, mantém premido o seu ícone (num computador, clica com o botão direito) e escolhe **Novo lançamento** (desde a 2.23.0; o iPhone e o iPad não o permitem).

## Razão {#mayor}

Movimentos e saldo acumulado de cada conta, com a sua natureza (**devedora**: Ativo/Gasto; **credora**: Passivo/Capital próprio/Rendimento) e um filtro de texto. Ao entrar abre-se a conta com mais movimentos. No ativo e no passivo, um gráfico mostra a evolução do saldo; toca-lhe ou aponta para ele para ver o saldo de cada dia. A ligação **Vista mensal** mostra um mês com a sua navegação (‹ Mês anterior / Mês seguinte ›) e uma linha de **saldo inicial**; **Vista global** volta à lista completa.

## Contas {#cuentas}

O teu plano de contas em 5 tipos. Cria, edita ou arquiva contas: arquivar esconde a conta das listas pendentes, mas o seu saldo continua a contar em todos os relatórios. Se editares ou duplicares um lançamento que usa uma conta arquivada, ela mantém-se e aparece marcada como “arquivada”. Desde a 2.21.0, ao criar uma conta de ativo ou de passivo podes indicar o seu **saldo inicial**: quanto há ou quanto deves hoje. Guarda-se como um lançamento com a data de hoje contra “Capital inicial”. Se a conta ainda não tiver movimentos, também o podes indicar ao editá-la.

## Relatórios {#informes}

Balanço e demonstração de resultados lado a lado em cima. Por baixo, **Do rendimento à poupança** (cada gasto do mês subtraído aos rendimentos até ao que sobra, com o seu próprio seletor de mês), a **taxa de poupança** dos últimos 12 meses e o **gasto de cada dia** das últimas 26 semanas (toca num dia para ver o seu montante; também em tabela, por dias e por semanas). Depois, **Evolução dos ativos** e **Evolução dos passivos** (saldo diário de ~180 dias mais o seu total, com o valor sob o ponteiro e uma tabela de fins de mês) e o **Balancete** (descarregável em CSV): os três cartões recolhem-se para uma página mais compacta. A ligação **Vista mensal** do resultado mostra um mês com a sua navegação (‹ Mês anterior / Mês seguinte ›); **Voltar à vista acumulada** repõe o total.

## Orçamentos {#presupuestos}

Um separador próprio com os **orçamentos do mês**: fixa um limite a cada conta de gasto e recebes um aviso aos 80 % e quando o ultrapassas. Um traço em cada barra marca quanto do mês já passou: se a barra o ultrapassa, vais acima do ritmo, supondo um gasto repartido por igual (uma renda no início do mês adianta-a). Os avisos aparecem também em Início, com as palavras “Perto do limite” ou “Ultrapassado”; a barra de um orçamento ultrapassado aparece riscada.

## Ferramentas {#herramientas}

Três utilitários que não mexem na tua contabilidade.

**Mercado**: adiciona tickers de valores cotados (AAPL, GOOG, AIR.MC…) e vê o seu gráfico dos últimos meses a verde (a subir), vermelho (a descer) ou branco (estável), com máximos, mínimos e variação do período; o nome de cada ticker liga à sua ficha no Yahoo Finance. Precisas da tua **chave gratuita da Alpha Vantage** (25 pedidos/dia): pedes-la num minuto em [alphavantage.co/support](https://www.alphavantage.co/support/) e colas-la no fundo do separador. Cada utilizador guarda a sua; a app mostra-te quanto te resta da quota diária e guarda cada série em cache 24 h para não a gastar. Os tickers reordenam-se arrastando-os (ou com ↑/↓) e a ordem mantém-se. Se algo falhar, a mensagem diz-te se é a ligação, o ritmo de pedidos ou a quota diária.

**Simulador de empréstimos**: montante, TAN anual, anos, capitalização (diária, mensal, trimestral, semestral ou anual) e periodicidade da prestação → prestação constante, total, juros e TAEG, com gráfico anual empilhado (capital/juros) e tabela ano a ano. Em **Carência, comissões e amortizações antecipadas**: meses de carência, comissões de abertura e de amortização antecipada, amortizações parciais (reduzindo a prestação ou o prazo) e liquidação total num mês dado.

**Simulador de investimento**: capital inicial, entrega (com a sua frequência e o seu momento), rentabilidade anual, capitalização e anos → entregue, valor final e ganho com juro composto, com gráfico anual empilhado e tabela ano a ano. Em **Aumento das entregas, levantamentos, comissões, impostos e inflação**: aumento anual, levantamentos, comissão de gestão, imposto sobre o ganho e inflação.

Ambos recalculam sozinhos quando mudas um dado (também com Enter ou com o botão **Calcular**). São estimativas.

Tudo se calcula no teu navegador: nada se guarda nem se envia.

## A tua conta {#tu-cuenta}

O botão com o teu nome, em cima à direita, abre o menu da tua conta. No topo, **Primeiros passos** repete a [visita](#primeros-pasos). Em **Conta**: mudar o nome, o email ou a palavra-passe, a [verificação em dois passos](#dos-pasos), o idioma, ver as sessões ativas, com o navegador e o sistema de cada uma (e terminar as outras), a telemetria e, na app de computador, **Procurar atualizações ao abrir**. Se a tua conta é administradora, também [**Gerir contas de utilizador**](#administrar-cuentas). Em **Dados**: exportar, importar, o histórico, as [cópias automáticas](#copias-automaticas) da app de computador e a moeda. À parte e a vermelho, as **Ações que apagam dados**: apagar tudo ou eliminar a tua conta com todos os seus dados. **Sair** termina a sessão. O menu fecha-se com Escape ou tocando fora. Esqueceste a palavra-passe? A ligação de recuperação do ecrã de entrada chega por email, e só se o servidor tiver SMTP configurado (`NEVERRED_SMTP_*`, ver [Implementação]({{ '/pt/despliegue/' | relative_url }}#variables)). A app de computador não a pode enviar: segue os passos da [secção seguinte](#recuperar-sin-correo).

Desde a 2.23.0, para **Alterar email** escreves o novo e a tua palavra-passe (e o teu código, se usas a verificação). Se o servidor envia emails, chega um código ao endereço novo e nada muda até o escreveres; o anterior é avisado.

Também desde a 2.23.0, se o servidor envia emails, recebes um aviso quando mudam a tua palavra-passe, o teu email, a tua verificação em dois passos ou os teus códigos de recuperação, quando a tua conta é eliminada e quando se entra nela a partir de um navegador novo. Se não foste tu, muda a palavra-passe: as outras sessões terminam.

Uma palavra-passe tem 8 caracteres ou mais. Desde a 2.23.0 não podes escolher uma das que se experimentam primeiro: as mais comuns, uma fila do teclado, algo repetido, ou o teu nome ou o teu email. Três ou quatro palavras seguidas são uma boa palavra-passe.

## Recuperar a palavra-passe sem e-mail {#recuperar-sin-correo}

Se outra conta dessa instalação é administradora, pode criar-te a ligação em [Gerir contas de utilizador](#administrar-cuentas) (desde a 2.22.0). Se não, segue estes passos.

A app de computador não pode enviar emails, mas desde a 2.18.0 pode escrever a ligação num ficheiro do teu computador:

1. Fecha o NeverRed, espera meio minuto até se desligar e abre-o com `NEVERRED_DEBUG=1`:
   - macOS, no Terminal: `NEVERRED_DEBUG=1 /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_DEBUG=1 ./NeverRed-X.Y.Z.AppImage`
   - Windows, na **Linha de comandos**: primeiro `set NEVERRED_DEBUG=1` e depois `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. No ecrã de entrada, carrega em **Esqueceste-te da palavra-passe?**, escreve o email da tua conta e carrega em **Enviar ligação**.
3. Abre `server.log` e copia para o navegador a ligação que contém `#reset=`. Vale uma hora e uma só vez. O ficheiro está em `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) ou `%APPDATA%\NeverRed` (Windows).
4. Escreve a palavra-passe nova, fecha o NeverRed e abre-o como sempre.

## Verificação em dois passos {#dos-pasos}

Desde a 2.20.0 podes pedir, além da palavra-passe, um código de 6 algarismos que aparece no teu telemóvel e muda a cada 30 segundos: assim ninguém entra só com a tua palavra-passe. É proposta ao criar a conta e, se já tinhas uma, na próxima vez que entrares. **Agora não** deixa-a para depois; ativa-la quando quiseres no menu da tua conta → **Verificação em dois passos**. Num servidor público é obrigatória.

1. Instala no telemóvel uma aplicação de autenticação: Google Authenticator, Microsoft Authenticator, Aegis…
2. Lê com ela o código QR. Se o NeverRed estiver aberto nesse mesmo telemóvel, usa **Não o consegues ler?**.
3. Escreve os 6 algarismos e carrega em **Ativar**. As outras sessões são terminadas.
4. Guarda os dez **códigos de recuperação** fora do telemóvel. Cada um permite entrar uma vez sem a aplicação, e não voltam a ser mostrados.

Também é pedido um código para apagar tudo, eliminar a conta, mudar a palavra-passe ou restaurar uma versão. Cada código só serve uma vez: para duas coisas seguidas, espera pelo próximo. Se um código certo não for aceite, verifica se o telemóvel e o computador têm a hora certa.

No mesmo sítio podes **Mudar de telemóvel**, criar **Novos códigos de recuperação** ou **Desativar a verificação**.

## Entrar sem o telemóvel nem os códigos {#sin-movil}

Sem o telemóvel, entra com um código de recuperação: quando te for pedido o código, carrega em **Usar um código de recuperação**. Se também não os tens e o NeverRed está no teu computador:

1. Fecha o NeverRed, espera meio minuto até se desligar e abre-o com `NEVERRED_2FA_OFF` e o email da tua conta:
   - macOS, no Terminal: `NEVERRED_2FA_OFF=tu@exemplo.com /Applications/NeverRed.app/Contents/MacOS/NeverRed`
   - Linux: `NEVERRED_2FA_OFF=tu@exemplo.com ./NeverRed-X.Y.Z.AppImage`
   - Windows, na **Linha de comandos**: primeiro `set NEVERRED_2FA_OFF=tu@exemplo.com` e depois `"%LOCALAPPDATA%\NeverRed\NeverRed.exe"`
2. Entra com a tua palavra-passe, que não muda.
3. Fecha o NeverRed e abre-o como sempre. Podes ativá-la outra vez no menu da tua conta.

Se o NeverRed está num servidor, pede a quem o administra: desde a 2.22.0 desativa-a em [Gerir contas de utilizador](#administrar-cuentas). **Esqueceste-te da palavra-passe?** não a desativa.

## Gerir contas de utilizador {#administrar-cuentas}

Desde a 2.22.0, a primeira conta de cada instalação é **administradora** (se já havia várias, a mais antiga). No menu da sua conta tem **Gerir contas de utilizador**: a lista de todas, com o nome, o email, o espaço que ocupam e se usam a verificação em dois passos. Desde a 2.23.0 pode-se procurar por nome ou por email. Da contabilidade dos outros não vê mais nada. Em cada conta pode:

- **Tornar administradora** ou **Tornar normal**. À primeira não se pode retirar a função.
- **Repor palavra-passe**: cria uma ligação para escolher outra, que vale uma hora e uma só vez. Se o servidor envia emails, chega a essa pessoa; se não, como na app de computador, é mostrada para que lha dês tu.
- **Desativar a verificação** em dois passos a quem ficou sem o telemóvel e sem os códigos.
- **Suspender** (desde a 2.23.0): termina as suas sessões e não a deixa entrar. Os seus dados não são tocados, e **Reativar** desfá-lo.
- **Eliminar** (desde a 2.23.0): apaga a conta e toda a sua contabilidade, por exemplo se o pedir alguém que já não consegue entrar. Não se pode desfazer.

Cada alteração pede a palavra-passe de quem a faz, e o seu código se usa a verificação. Se houver email, a outra pessoa é avisada. A única conta administradora não pode ser eliminada enquanto houver outras. As administradoras não podem ser suspensas nem eliminadas: primeiro é preciso torná-las normais.

Se tens um servidor, vê em Implementação [o que fazer com a primeira conta]({{ '/pt/despliegue/' | relative_url }}#primera-cuenta).

## Sincronização entre dispositivos {#sincronizacion-entre-dispositivos}

O indicador de sincronização, no cabeçalho, mostra o estado: ✓ sincronizado, ● a enviar, ⚠ rever. Se editares em dois sítios ao mesmo tempo, a app avisa-te e escolhes: recarregar esses dados ou manter os teus. O aviso diz quantos lançamentos mudam em cada cópia, e a que descartares passa primeiro para o [histórico](#historial). E se tudo foi apagado noutro dispositivo, a app pergunta-te antes de voltar a enviar a tua cópia. Desde a 2.23.0, ao voltar à app vês o que mudaste noutro dispositivo.

Se o servidor não responder ao entrar, o ecrã de entrada oferece **Tentar ligar de novo** e **Trabalhar sem ligação** ([quando é possível](#entrar)). Se a ligação cair enquanto trabalhas, um aviso di-lo, as alterações ficam nesse navegador e a app, que procura o servidor a cada 20 segundos, envia-as quando voltar. Se o livro também tiver mudado noutro sítio, pergunta-te antes: os teus dados nunca são substituídos sozinhos. Se saíres com alterações por sincronizar, avisa-te.

## Histórico e cópias {#historial}

O grupo **Dados** do menu da tua conta reúne Exportar, Importar e **Histórico**, que mostra as versões guardadas no servidor: no máximo uma automática por hora, outra ao importar, outra da cópia que descartas num conflito e outra antes de restaurar. Podes descarregá-las ou restaurá-las. Guardam-se as últimas 20 (5 MB por utilizador), ou menos se o servidor ficar sem espaço para o histórico. **Apagar tudo** pede a tua palavra-passe e elimina-as todas menos uma cópia do que apagas, caso mudes de ideias. Mesmo assim não substituem uma cópia de segurança: exporta o teu JSON de vez em quando.

Se os teus dados guardados se danificarem, a app explica-o e propõe restaurar a última versão válida. Se importares um ficheiro inválido, os teus dados não mudam. Se tiver números de lançamento repetidos, a app renumera-os e o resumo diz quantos.

## Cópias automáticas (app de computador) {#copias-automaticas}

Desde a 2.23.0, em cada dia em que é usada, a app de computador guarda uma cópia de todas as contas na pasta `backups` dos teus dados e conserva as 14 últimas. No menu da tua conta → **Cópias automáticas**, uma conta administradora pode escolher outra pasta, de preferência noutro disco ou na da tua nuvem, ou desligá-las. Aí cada computador tem a sua. Se a pasta não aparecer, a app avisa em Início. Não são cifradas: quem puder abrir a pasta pode lê-las.

## Recuperar uma cópia automática {#recuperar-copia}

A cópia leva todas as contas tal como estavam nesse dia; o que foi registado depois não está lá. Se só queres desfazer algo teu, vê primeiro o **Histórico**.

1. Fecha o NeverRed e espera meio minuto até que se desligue.
2. Na pasta dos teus dados, muda o nome de `neverred.db` para `neverred-antes.db` e faz o mesmo com `neverred.db-wal` e `neverred.db-shm`, se existirem. É `~/Library/Application Support/NeverRed` (macOS), `~/.local/share/NeverRed` (Linux) ou `%APPDATA%\NeverRed` (Windows).
3. Copia para lá a que quiseres, por exemplo `backups/neverred-20261230-101500.db` (ano, mês, dia e hora), e chama-lhe `neverred.db`.
4. Abre o NeverRed e entra com o email e a palavra-passe que tinhas nesse dia. Se avisar que há duas versões, escolhe **Recarregar esses dados**.

Noutro computador, a verificação em dois passos pede um código de recuperação e é preciso voltar a escrever a chave da Alpha Vantage.

## Telemetria (opcional) {#telemetria}

Está **desativada** até a aceitares. Se a aceitares, regista-se quantas vezes usas cada função e a que hora, a versão da app, o sistema operativo e o número de envios. Desde a 2.13.0 contam-se também os guardados e importações falhados (só o tipo de erro), os tempos de carregamento e de gravação por escalões, os teus primeiros passos (boas-vindas, primeira conta, primeiro lançamento, primeira cópia), os lançamentos da demo à parte, o modo de instalação (computador, Docker ou servidor), a versão principal do sistema, as contas ativas por dia e o tamanho do livro por escalões. Desde a 2.15.0, também o idioma da interface e o país aproximado, que o recetor deduz do endereço IP de cada envio sem guardar o endereço. Nunca montantes, textos, nomes, emails nem mensagens de erro.

Nos pacotes oficiais estes dados enviam-se a quem mantém o NeverRed com um identificador aleatório e fixo da tua instalação: são pseudónimos, não anónimos. Guardam-se sem prazo, para comparar como se usa o NeverRed de um ano para o outro. A partir do código ou com Docker não há recetor e nada sai do teu servidor.

Podes alterá-la no menu da tua conta → **Telemetria**. Ao desativá-la apaga-se o que estiver guardado no teu computador, mas o que já foi enviado fica no recetor. Desde a 2.9.2 volta a perguntar-se a quem a tinha aceitado, porque agora se explica melhor o que se envia, e outra vez na 2.13.0 e na 2.15.0, porque se enviam mais dados. Enquanto não responderes, não se regista nada.

## Fechar a app (macOS e Windows) {#cerrar-la-app}

Em macOS o NeverRed vive na Dock enquanto está aberto. Ao saíres (cmd+Q ou botão direito → Sair) o servidor para sem deixar atividade em segundo plano. Em Windows fecha a janela do navegador: nada fica a correr no teu utilizador. Em ambos os sistemas, se fechares o **último separador** do NeverRed no navegador, tudo se desliga sozinho em cerca de 20 segundos. Os teus outros separadores não são afetados.

## Se a porta 8000 estiver ocupada {#puerto}

Desde a 2.18.0, se outro programa usar a porta 8000, a app de computador abre na primeira livre até à 8009. O navegador guarda em separado o que é de cada porta (o tema escolhido e a cópia para trabalhar sem ligação); os teus dados são sempre os mesmos.

## Atualizações (todas as plataformas) {#actualizaciones}

Ao abrir, a app verifica se há uma versão nova: verás o diálogo do sistema com as alterações e três opções: **Instalar** (descarrega, substitui e reabre sozinha), **Ignorar esta versão** ou **Mais tarde**.

Para o saber, a app pergunta ao GitHub, que vê o teu endereço IP mas nenhum dado teu; com uma ligação lenta espera no máximo 6 segundos. Desde a 2.18.0 podes desligá-lo no menu da tua conta → **Procurar atualizações ao abrir**: vale para todos os que usam essa instalação e, desde a 2.23.0, só uma conta administradora o pode mudar.
