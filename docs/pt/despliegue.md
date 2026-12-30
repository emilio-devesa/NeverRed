---
layout: page
title: Implementação
lang: pt
ref: /despliegue/
permalink: /pt/despliegue/
eyebrow: Documentação
description: Docker, VPS com Python, variáveis de ambiente e cópias de segurança.
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">Copiar</button>
    </header>
    <p>A imagem publica-se no GHCR com cada release. A base de dados persiste no volume <code>neverred-data</code>.</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Servidor próprio</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Copiar</button>
    </header>
    <p>Arranca o servidor com Python e publica-o apenas por HTTPS, atrás do Caddy ou com TLS direto.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

A imagem é construída e publicada pelo workflow de Release a cada tag (`ghcr.io/emilio-devesa/neverred:2.23.0`). `:2.23` e `:latest` passam a ser essa imagem quando a Release é publicada. Também podes usar o `compose.yaml` incluído: `docker compose up -d --build`. A base de dados persiste no volume.

Desde a 2.19.0, a imagem também funciona em `arm64` (Raspberry Pi e servidores ARM, com um sistema de 64 bits). Além disso, com `compose.yaml` o contentor só pode escrever em `/data` e em `/tmp` e ocupa no máximo 512 MB de memória (`mem_limit`): se guardas as cópias ou a chave noutra pasta, monta-a como volume. Num serviço público, onde se podem guardar muitos livros grandes ao mesmo tempo, sobe esse limite para 1 GB.

O exemplo só escuta no teu computador. Para lhe aceder a partir de outro, põe à frente um proxy com TLS: não exponhas a porta em texto simples. Deixa a porta em `127.0.0.1` também atrás do Caddy: publicada em toda a rede, seria possível entrar sem cifra e sem passar por ele (nem pelo `ufw`).

## VPS clássico {#vps}

Serve sempre por **HTTPS**: atrás do Caddy com TLS automático (exemplo em `Caddyfile`) ou com TLS direto através de `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## A primeira conta {#primera-cuenta}

Desde a 2.22.0, a primeira conta criada é a administradora e não se lhe pode retirar a função: cria-a tu antes de dar o endereço a alguém. Se num servidor que já tinhas a mais antiga não é a tua, arranca-o uma vez com `NEVERRED_ADMIN` e o email da tua conta; a primeira também continuará a sê-lo. [O que pode fazer]({{ '/pt/guia/' | relative_url }}#administrar-cuentas).

## Variáveis de ambiente {#variables}

| Variável | Por omissão | Para que serve |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Escuta |
| `NEVERRED_DB` | `backend/neverred.db` | Caminho da base de dados (`/data/neverred.db` em Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | HTTPS direto |
| `NEVERRED_SESSION_DAYS` | `30` | Validade das sessões |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Expiração por inatividade |
| `NEVERRED_TRUST_PROXY` | — | `1` só se o teu proxy (Caddy, nginx) for de confiança e ninguém puder chegar ao servidor sem passar por ele: então o limite aplica-se ao IP real, o último valor de `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = métricas de latência por pedido (JSON na consola); `NEVERRED_LOG_FILE` escreve-as num ficheiro. Sem corpos e sem `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Chave do servidor para Ferramentas → Mercado (cada utilizador também pode guardar a sua) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = para o servidor ao fechar o último separador (modo `.app` de macOS) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Segundos entre fechar o último separador e parar o servidor |
| `NEVERRED_NO_UPDATE` | — | `1` = a app de computador não procura atualizações e oculta essa opção |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Proteção contra força bruta, por IP e por ação (entrar, registar-se, recuperar a palavra-passe…). Uma rede IPv6 /64 conta como um só cliente |
| `NEVERRED_BACKUP_DIR` | — | Pasta onde o servidor faz uma cópia diária da base de dados (guarda 14). De preferência fora do volume ou do disco da base de dados. Desde a 2.17.0 verifica cada cópia antes de a dar como boa. Na app de computador prevalece sobre a definição **Cópias automáticas** (2.23.0) |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | Emails da conta: recuperação, confirmação e, desde a 2.23.0, avisos de segurança. Sem SMTP não se envia nenhum. Porta 587 (STARTTLS) ou, desde a 2.23.0, 465 (cifrada desde o início) |
| `NEVERRED_DEBUG` | — | `1` = sem SMTP, mostra a ligação de recuperação na consola. Só para uso local |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Ligações nos emails |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = serviço público: confirmar o email antes de criar a conta, aceitar as condições, verificação em dois passos obrigatória (2.20.0) e quota por livro. Exige SMTP e `NEVERRED_APP_URL` para arrancar |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | Desde a 2.23.0, os dados de quem presta o serviço para a política de privacidade e as condições: nome, NIF, morada, contacto, fornecedor e país do alojamento e do email, e dias durante os quais se guardam o registo de visitas e as cópias. Com `NEVERRED_VERIFY_EMAIL=1`, o arranque avisa dos que faltarem |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | Contas novas por IP e dia com `NEVERRED_VERIFY_EMAIL=1` (`0` = sem limite). Aumenta-o se muitos utilizadores saírem pelo mesmo IP |
| `NEVERRED_USER_MAX_BYTES` | `0` (5 MB com `NEVERRED_VERIFY_EMAIL=1`) | Tamanho máximo do livro de cada utilizador. Uma gravação que o ultrapasse só é recusada se fizer crescer o livro |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | Desde a 2.17.0, MB que o histórico de versões de todo o servidor pode ocupar (`0` = sem limite). Acima disso, removem-se as versões mais antigas de quem mais ocupa, nunca a última de ninguém |
| `NEVERRED_INACTIVE_DAYS` | `0` (nunca) | Dias sem entrar após os quais se avisa por email; a conta é eliminada 30 dias depois se ninguém entrar. Não se aplica às administradoras (2.22.0) nem às suspensas (2.23.0) |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | `secret.key` junto à base de dados | Chave que cifra na base de dados as chaves da Alpha Vantage e, desde a 2.20.0, as da verificação em dois passos. Guarda-a fora do volume das cópias e faz uma cópia à parte: sem ela só se entra com um código de recuperação |
| `NEVERRED_2FA_OFF` | — | Desde a 2.20.0, email da conta cuja verificação em dois passos é desativada ao arrancar. Retira a variável depois. [Quando usá-la]({{ '/pt/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | Desde a 2.22.0, email da conta que passa a administradora ao arrancar, se a primeira não é a tua. Retira a variável depois. [A primeira conta](#primera-cuenta) |
| `NEVERRED_VERSION` | (de `backend/config.py`) | Substitui a versão que `/api/health` indica; melhor não mexer |

Desde a 2.15.0 os emails da conta saem no idioma de cada utilizador (em espanhol se não tiver escolhido nenhum).

## Telemetria {#telemetria}

Um servidor arrancado a partir do código ou com Docker não tem recetor de telemetria: não envia nada. Os pacotes oficiais de computador trazem um, mas não o contactam até alguém da instalação o aceitar. Mais detalhes no [guia de utilização]({{ '/pt/guia/' | relative_url }}#telemetria).

## Cópias de segurança {#copias}

```bash
python3 backend/backup.py   # backend/backups/, guarda as últimas 14
```

Automatiza-o com cron todas as noites (ver o cabeçalho do script) ou deixa que o servidor o faça com `NEVERRED_BACKUP_DIR`. Em Docker, aponta essa pasta para um segundo volume ou para uma pasta do anfitrião: dentro do volume da base de dados perder-se-ia com ela. A app também exporta JSON à mão.

O histórico de versões da app não substitui estas cópias: vive na mesma base de dados.

Até à 2.22.0, o que se apagava podia continuar dentro da base de dados e das cópias feitas depois (com Docker, não). Desde a 2.23.0 é sobrescrito, e o primeiro arranque limpa o que restava: precisa de ter livre no disco o dobro do que a base de dados ocupa. As cópias antigas não mudam: apaga as de que já não precisas.
