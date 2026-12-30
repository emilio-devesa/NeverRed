---
layout: page
title: Desenvolvimento
lang: pt
ref: /desarrollo/
permalink: /pt/desarrollo/
eyebrow: Documentação
description: Estrutura do código, testes e processo de release do NeverRed.
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>Backend stdlib</h3>
    <p>Python sem dependências de terceiros: servidor HTTP, autenticação, SQLite, mercado e telemetria.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>Frontend vanilla</h3>
    <p>HTML, CSS e JavaScript nativos, sem framework nem build. A lógica contabilística pura é partilhada com os testes de Node.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>Persistência em SQLite com WAL, chaves estrangeiras e migrações. A base de dados cria-se sozinha e os dados sobrevivem às atualizações.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 testes</h3>
    <p>617 testes de backend, 555 de frontend e 55 no selftest de Windows. CI em cada push para <code>main</code> e para os ramos de desenvolvimento, e nos pull requests.</p>
  </article>
</div>

## Estrutura {#estructura}

Sem dependências de terceiros: stdlib de Python no backend e JS vanilla no frontend.

- `app.js` (composição e arranque) + `js/` (módulos ES: `core`, `views`, `data`, `ui` e `i18n`) + `lib/contabilidad.js` (lógica pura partilhada com os testes)
- `js/i18n/` — traduções (desde a 2.15.0): a chave é o texto em espanhol e cada idioma é uma tabela JSON (`en.json`, `de.json`…); o que faltar aparece em espanhol
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — servidor HTTP (Handler, tabela de rotas, sessões) e arranque
  - `routes_auth.py`, `routes_twofactor.py`, `routes_admin.py`, `routes_data.py`, `routes_market.py`, `routes_telemetry.py` — rotas de conta, verificação em dois passos, administração de contas, dados, mercado e telemetria
  - `ratelimit.py`, `auditlog.py`, `mail.py`, `mail_i18n.py` — limites de tentativas, registo de auditoria e emails da conta no idioma de cada utilizador
  - `config.py` — caminhos, pastas e a **versão única** (agora `2.23.0`)
  - `schema.py` — ligação SQLite (WAL, FKs), esquema e migrações
  - `auth.py` — palavras-passe (PBKDF2) e utilizadores
  - `twofactor.py` — verificação em dois passos: códigos TOTP e de recuperação (desde a 2.20.0)
  - `validation.py` — validação e reparação dos dados contabilísticos (as mesmas regras que o frontend)
  - `static.py` — lista de permitidos, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — montantes exatos em cêntimos e diagnóstico dos dados
  - `diagnose_data.py`, `migrate_data.py` — utilitários de revisão e migração
  - `market.py` — proxy da Alpha Vantage e cache por símbolo
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_common.py` — telemetria opt-in (armazém, envio assinado e contrato com o recetor). O recetor (monitor e relay) desenvolve-se no ramo [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor)
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — testes de Node da lógica, da sincronização, da telemetria, do service worker e da acessibilidade
- `e2e/` — um percurso num navegador Chromium real (não faz parte da app; a CI executa-o)
- `packaging/macos/` (`.app` + `.dmg` universal), `packaging/linux/` (AppImage), `packaging/windows/` (instalador e ZIP) e `packaging/update-common.sh` (assinatura Ed25519, verificação e atualização partilhadas)
- `packaging/i18n/` — textos dos lançadores e das janelas de atualização nos dez idiomas (desde a 2.18.0)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI e workflows de release em `.github/workflows/`
- `docs/ops/` — operações redigidas de telemetria e releases (sem segredos)

## Testes {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # backend
node --test frontend/tests/*.test.mjs                              # frontend
python3 packaging/windows/selftest.py                              # pacote Windows
```

O glob `*.test.mjs` é necessário: `node --test frontend/tests/` falha com Node ≥ 22. A CI (`.github/workflows/ci.yml`) usa Python 3.9, 3.12 e 3.15, e Node 24.

## Releases {#releases}

Cada tag `v*` dispara os workflows de Release (suites completas, imagem Docker no GHCR e notas do `CHANGELOG.md`), DMG de macOS, AppImage de Linux e Windows:

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Os pacotes saem sem destino de telemetria, a não ser que se indique `NEVERRED_BUILD_SINK` ao compilar; compilar o projeto por conta própria não envia nada a ninguém.

Depois de publicar, assina os assets (`ssh-keygen -Y sign`, Ed25519) e carrega os seus `.sig` na Release: sem assinatura a app não instala atualizações (falha de forma segura). O procedimento completo está em `docs/ops/releases.md` do repositório.

Código em [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).

## Licença {#licencia}

O NeverRed é software livre: podes usá-lo, estudá-lo, alterá-lo e partilhá-lo com a [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE), versão 3 ou qualquer posterior. Não tem garantia. O que inclui de outros autores está em [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md) (em espanhol).
