---
layout: page
title: API
lang: pt
ref: /api/
permalink: /pt/api/
eyebrow: Documentação
description: Endpoints HTTP, autenticação por sessão, mercado, telemetria e códigos de resposta.
---

Sessão em cookie `HttpOnly`; para scripts também se aceita `Authorization: Bearer`. CORS limitado à mesma origem. Desde a 2.17.0, com HTTPS o cookie chama-se `__Host-nr_session`, e a app de computador responde `421` se o `Host` não for `127.0.0.1`, `localhost` ou `::1`. Desde a 2.18.0, a app envia `X-NeverRed-User` com o `id` da conta cujos dados tem: se a sessão for de outra, a resposta é `401`. É opcional.

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>Autenticação e conta</h3>
    <p>Registo, início de sessão, recuperação da palavra-passe, demo e eliminação da conta.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>Sessões</h3>
    <p>Consultar as próprias sessões e rodá-las para terminar as outras.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>Administração</h3>
    <p>Contas da instalação: lista, função, palavra-passe e verificação em dois passos.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>Contabilidade</h3>
    <p>Leitura e gravação de contas, lançamentos, orçamentos e recorrentes.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>Mercado</h3>
    <p>Chave da Alpha Vantage, tickers, ordem personalizada e histórico.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>Sistema e telemetria</h3>
    <p>Saúde do serviço, sinal do separador e consentimento de telemetria.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
</div>

## Autenticação e conta {#autenticacion}

| Método | Caminho | Descrição |
|---|---|---|
| POST | `/api/register` | `{name, email, password}` (e, desde a 2.15.0, `lang` opcional) → `201 {token, user}` (409 se existir). Com `NEVERRED_VERIFY_EMAIL=1` só contam `{email, lang}` e a resposta é sempre `202 {pending: true}`, sem sessão: a ligação chega por email |
| POST | `/api/verify` | `{token}` da ligação de confirmação → `200 {pending: true, email}`, sem alterar nada. Com `{token, name, password, terms}` (e `lang` opcional) cria a conta com esses dados → `200 {token, user}` e abre sessão. `terms` é a versão de `/api/health`. 400 com `code: "link"` se a ligação não for válida e com `code: "terms"` se faltarem as condições |
| POST | `/api/terms` | `{version}` aceita as condições em vigor; são pedidas quando `user.terms_required` traz a sua versão (409 se já não estiver em vigor) |
| POST | `/api/login` | `{email, password}` → `200 {token, user}` (401 se falhar, 429 com o limite; 403 com `code: "unverified"` numa conta por confirmar anterior à 2.16.0, e a ligação é reenviada). Com a verificação em dois passos (2.20.0), `401` com `code: "second_factor"` e um `ticket` de 5 minutos: falta o código. Desde a 2.23.0, `403` com `code: "suspended"` se a conta está suspensa. Se o servidor envia emails, entrar define o cookie `nr_device`: um programa que não o guarde é de cada vez um navegador novo, e a conta recebe um aviso (no máximo 5 por dia) |
| POST | `/api/login/code` | `{ticket, code}` (2.20.0) → `200 {token, user}`. `code` é o da aplicação ou um de recuperação; com este, `recovery_left` diz quantos restam. `403` com `code: "ticket"` se a autorização expirou |
| POST | `/api/logout` | Termina a sessão atual |
| POST | `/api/password` | `{current, new, code}` muda a palavra-passe e termina as outras sessões; desde a 2.23.0, anula também os links de recuperação pendentes |
| POST | `/api/email` | `{current, code, email}` muda o email da conta (2.23.0). Se o servidor envia emails, `202 {ticket}`: ainda nada muda e chega um código de 6 algarismos ao endereço novo (`429` após 5 num dia). Se não, `200 {user}` (`409` se é de outra conta) |
| POST | `/api/email/confirm` | `{ticket, code}` termina a alteração → `200 {user}`. `403` com `code: "mail_code"` se não é o código e com `code: "ticket"` se passou mais de uma hora |
| GET | `/api/second-factor` | Estado da verificação em dois passos (2.20.0) → `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}`, e `code` se já estiver ativada → `200 {secret, ticket}`: uma chave nova para a aplicação. Nada muda até ao passo seguinte |
| POST | `/api/second-factor/enable` | `{ticket, code}` ativa-a, ou muda a chave, com um código da aplicação → `200 {user, recovery_codes}`, e termina as outras sessões |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`: dez códigos novos; os anteriores deixam de servir |
| POST | `/api/second-factor/disable` | `{current, code}` desativa-a (403 num servidor público) |
| POST | `/api/second-factor/later` | Deixa de a propor ao entrar |
| POST | `/api/reset-request` | `{email}` envia uma ligação de recuperação (1 h); a uma conta por confirmar, a ligação para a criar |
| POST | `/api/reset-confirm` | `{token, new}` conclui a recuperação |
| POST | `/api/demo` | Cria uma demo própria e temporária (`user.demo: true`) e abre sessão, sem registo; é apagada ao fim de 4 h. `503` se houver demasiadas ao mesmo tempo. `{lang}`, opcional (2.18.0), é o idioma dos seus dados |
| DELETE | `/api/account` | `{current, code}`: elimina o utilizador e todos os seus dados (também sem rasto no registo interno de eventos). `409` se é a única administradora e há mais contas (2.22.0) |
| GET | `/api/me` | Utilizador atual + `last_export` (última cópia manual). `user.remember` (2.17.0) é `false` se se entrou sem «Lembrar-me». `user.tour` (2.21.0) é o passo da visita «Primeiros passos»: `0` por começar, `-1` terminada ou abandonada. `user.admin` (2.22.0) é `true` se a conta é administradora; se não é, não aparece |
| PUT | `/api/me` | `{name}` muda o nome da conta (de 1 a 40 caracteres); `{lang}` (2.15.0), o idioma da interface e dos emails: `es`, `gl`, `en`, `pt`, `de`, `fr`, `it`, `ja`, `zh` ou `ru` (400 com outro); `{tour}` (2.21.0), o passo da visita, um inteiro de -1 a 99 |

`code` só é preciso se a conta usa a verificação em dois passos (2.20.0): é um código da aplicação ou um de recuperação, e só serve uma vez. Se faltar ou não servir, a resposta é `403` com `code: "second_factor"` (`429` após demasiadas falhas); se o que falha é a palavra-passe, `403` sem `code`. Num servidor público, até ser ativada, quase tudo responde `403` com `code: "second_factor_required"`.

## Sessões {#sesiones}

| Método | Caminho | Descrição |
|---|---|---|
| GET | `/api/sessions` | As próprias sessões. `device` (2.18.0) é o seu navegador e o seu sistema, como `Firefox · Windows`, ou `""` se não se souber |
| POST | `/api/sessions/rotate` | Termina as outras sessões |

## Administração {#administracion}

Desde a 2.22.0 e só para contas administradoras: às outras respondem `403` com `code: "admin"`. `current` e `code` são os de quem administra.

| Método | Caminho | Descrição |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | Contas da instalação, da mais antiga à mais recente e de 20 em 20 → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`. `next` é o `after` da página seguinte, ou `null`; `book_max`, a quota (`0` = sem quota). Não aparecem as demos nem os registos por confirmar. `suspended` (2.23.0) é desde quando está suspensa (`0` = não está) |
| POST | `/api/admin/accounts` | `{q, after}` (2.23.0): o mesmo, só as que têm `q` no nome ou no email |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` dá (`true`) ou retira (`false`) a função. `409` se é a primeira conta ou a única administradora |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` cria uma ligação de uso único para escolher a palavra-passe → `200 {sent: true}` se foi enviada por email (`502` se falhar) ou `200 {link, expires_at}` se o servidor não tem email |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` desativa a verificação em dois passos dessa conta (`409` se não a usa) |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}` (2.23.0) suspende a conta (`true`) ou reativa-a (`false`). `409` se é administradora |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}` (2.23.0) elimina a conta e todos os seus dados. `409` se é administradora |

## Contabilidade {#contabilidad}

| Método | Caminho | Descrição |
|---|---|---|
| GET | `/api/data` | A contabilidade do utilizador, com montantes decimais e `ETag`. Se os dados guardados estiverem danificados, `500` com `code: "data_unreadable"`. Desde a 2.17.0 responde `{data, etag}`, comprimido se o aceitares, e `304` com `If-None-Match`. Usa o `etag` do corpo: um proxy que comprime altera o cabeçalho |
| PUT | `/api/data` | Guarda `{accounts, entries, seq, currency, budgets, recurring}` inteiro ou nada (400 se algo for inválido). Com `If-Match`, 409 se outro dispositivo guardou antes ou, desde a 2.16.1, se apagou os dados. `413` com `code: "quota"` se ultrapassar `NEVERRED_USER_MAX_BYTES` e fizer crescer o livro |
| DELETE | `/api/data` | `{current, code}`: com a tua palavra-passe, apaga os teus dados contabilísticos e o teu histórico; fica uma versão “Antes de apagar tudo” que podes restaurar (403 se a palavra-passe estiver errada) |
| GET | `/api/data/snapshots` | Histórico de versões: data, motivo e tamanho |
| POST | `/api/data/snapshots` | `{reason: "import"}` guarda uma cópia antes de importar; desde a 2.16.1, `{reason: "conflict"}`, antes de resolver um conflito. Com `data` (2.17.0) guarda esses dados em vez dos do servidor. Se o corpo não se puder ler ou passar de 10 MB, `400` (2.23.0) |
| POST | `/api/data/snapshots/<id>/restore` | `{code}`: restaura essa versão; exige `If-Match` e guarda antes a atual |
| GET | `/api/data/snapshots/<id>/download` | Descarrega essa versão em JSON |
| GET | `/api/diagnose` | Diagnóstico dos teus dados, só de leitura |
| POST | `/api/export-log` | Regista uma exportação manual (para o lembrete de cópia) |

Os montantes escrevem-se com algarismos e ponto decimal, com no máximo duas casas decimais e até `9999999999999.99`. Expoentes (`1e3`), separadores de milhares e montantes maiores recebem um 400.

Desde a 2.23.0, se o servidor estiver ocupado com outros livros grandes, responde `503` com `Retry-After`: repete o pedido passados esses segundos.

## Mercado {#mercado}

| Método | Caminho | Descrição |
|---|---|---|
| GET | `/api/market/status` | Há chave pessoal? + número de tickers + quota diária restante |
| POST | `/api/market/key` | `{key}` guarda a tua chave pessoal da Alpha Vantage (só vive no servidor) |
| DELETE | `/api/market/key` | Esquece a tua chave da Alpha Vantage |
| GET | `/api/market/tickers` | Os teus tickers com último fecho e tendência (da cache, sem gastar quota) |
| POST | `/api/market/tickers` | `{symbol}` adiciona um ticker (valida-o e descarrega a sua série; se a Alpha Vantage não responder, 429 “não responde”, sem gastar quota) |
| PUT | `/api/market/order` | `{order}` guarda a tua ordem personalizada dos tickers (lista dos teus símbolos) |
| DELETE | `/api/market/tickers?symbol=X` | Remove um ticker |
| GET | `/api/market/history?symbol=X` | Série diária de fecho (~100 sessões; não ajustada, a ajustada é premium) + mín/máx/variação + dividendos/desdobramentos (`&refresh=1` força a descarga) |

## Sistema e telemetria {#sistema}

| Método | Caminho | Descrição |
|---|---|---|
| POST | `/api/ping` | `{tab}` sinal do separador para o encerramento automático (sem autenticação). Desde a 2.16.1, também `hidden` e `closing` (opcionais): `true` se o separador estiver oculto ou a fechar. Responde `quit_when_idle` (2.17.0): com `false` não são precisos mais sinais |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`. `disk` é `"low"` com menos de 500 MB livres; o serviço público responde então `503` com `ok: false`. Com `NEVERRED_BACKUP_DIR`, `backup` (2.17.0) diz como correu a última cópia: `ok`, `failed` ou `pending`. Desde a 2.18.0, `mail` diz se pode enviar emails e, na app de computador, `updates` se procura atualizações ao abrir. Desde a 2.23.0, na app de computador também aparece `backup`, com `off` se as cópias automáticas estão desligadas, e `copies: true` se podem ser configuradas |
| POST | `/api/telemetry` | Regista o uso das funções (403 sem consentimento; 400 com um evento fora do catálogo ou reservado ao servidor, como `modo_*`, `so_*`, `libro_*` ou `cuenta_activa_dia`; 429 com mais de 2000 eventos por conta e dia, desde a 2.17.0) |
| GET | `/api/telemetry-consent` | Estado da opção de telemetria |
| PUT | `/api/telemetry-consent` | `{enabled}` ativa-a ou desativa-a. Desativá-la apaga o que estiver guardado no teu servidor, não o que já foi enviado |
| GET | `/api/telemetry-summary` | Os teus eventos dos últimos 30 dias guardados neste servidor → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | Estado dos envios ao recetor: se há destino, o último correto, as falhas e a próxima tentativa |
| POST | `/api/telemetry-forward` | Envia já o que está pendente → `200 {configured, pending, sent}` (403 na demo; 429 se se enviou há menos de um minuto) |
| PUT | `/api/updates` | `{enabled}` (2.18.0): se a app de computador procura atualizações ao abrir. Vale para toda a instalação. `404` fora da app de computador. Desde a 2.23.0, só para administradoras (`403` com `code: "admin"`) |
| GET | `/api/backups` | Cópias automáticas da app de computador (2.23.0), só para administradoras → `200 {enabled, folder, path, last, problem}`: a pasta escolhida (`""` = a dos teus dados), onde se guardam, a data da última (`0` = nenhuma) e o que falha (`""`, `missing` se a pasta não aparece ou `failed`). `404` fora da app de computador ou com `NEVERRED_BACKUP_DIR` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` guarda a definição e responde o mesmo. Antes faz a cópia que for devida: se não puder, `400` com `code: "folder"` e nada muda |
