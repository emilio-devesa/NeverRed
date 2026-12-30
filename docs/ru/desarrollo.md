---
layout: page
title: Разработка
lang: ru
ref: /desarrollo/
permalink: /ru/desarrollo/
eyebrow: Документация
description: Структура кода, тесты и процесс выпуска NeverRed.
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>Бэкенд на stdlib</h3>
    <p>Python без сторонних зависимостей: HTTP-сервер, аутентификация, SQLite, рынок и телеметрия.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>Фронтенд без фреймворков</h3>
    <p>Нативные HTML, CSS и JavaScript, без фреймворка и сборки. Чистая бухгалтерская логика общая с тестами Node.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>Хранение в SQLite с WAL, внешними ключами и миграциями. База создаётся сама, а данные переживают обновления.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 тестов</h3>
    <p>617 тестов бэкенда, 555 — фронтенда и 55 в самопроверке Windows. CI при каждом push в <code>main</code> и ветки разработки, а также в pull request.</p>
  </article>
</div>

## Структура {#estructura}

Без сторонних зависимостей: stdlib Python на бэкенде и чистый JS на фронтенде.

- `app.js` (сборка и запуск) + `js/` (ES-модули: `core`, `views`, `data`, `ui` и `i18n`) + `lib/contabilidad.js` (чистая логика, общая с тестами)
- `js/i18n/` — переводы (с версии 2.15.0): ключ — испанский текст, каждый язык — таблица JSON (`en.json`, `de.json`…); всё, чего нет, показывается по-испански
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — HTTP-сервер (Handler, таблица маршрутов, сеансы) и запуск
  - `routes_auth.py`, `routes_twofactor.py`, `routes_admin.py`, `routes_data.py`, `routes_market.py`, `routes_telemetry.py` — маршруты учётной записи, двухэтапной проверки, управления аккаунтами, данных, рынка и телеметрии
  - `ratelimit.py`, `auditlog.py`, `mail.py`, `mail_i18n.py` — ограничение попыток, журнал аудита и письма учётной записи на языке каждого пользователя
  - `config.py` — пути, каталоги и **единая версия** (сейчас `2.23.0`)
  - `schema.py` — подключение к SQLite (WAL, FK), схема и миграции
  - `auth.py` — пароли (PBKDF2) и пользователи
  - `twofactor.py` — двухэтапная проверка: коды TOTP и коды восстановления (с версии 2.20.0)
  - `validation.py` — проверка и исправление бухгалтерских данных (те же правила, что во фронтенде)
  - `static.py` — белый список, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — точные суммы в центах и диагностика данных
  - `diagnose_data.py`, `migrate_data.py` — утилиты проверки и миграции
  - `market.py` — прокси Alpha Vantage и кеш по символам
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_common.py` — телеметрия по согласию (хранилище, подписанная отправка и контракт с получателем). Получатель (монитор и relay) разрабатывается в ветке [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor)
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — тесты Node для логики, синхронизации, телеметрии, service worker и доступности
- `e2e/` — проход в настоящем браузере Chromium (не входит в приложение; его запускает CI)
- `packaging/macos/` (`.app` + универсальный `.dmg`), `packaging/linux/` (AppImage), `packaging/windows/` (установщик и ZIP) и `packaging/update-common.sh` (общие подпись Ed25519, проверка и обновление)
- `packaging/i18n/` — тексты программ запуска и окон обновления на десяти языках (с версии 2.18.0)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI и workflow релизов в `.github/workflows/`
- `docs/ops/` — отредактированные процедуры эксплуатации телеметрии и релизов (без секретов)

## Тесты {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # бэкенд
node --test frontend/tests/*.test.mjs                              # фронтенд
python3 packaging/windows/selftest.py                              # пакет Windows
```

Glob `*.test.mjs` обязателен: `node --test frontend/tests/` не работает в Node ≥ 22. CI (`.github/workflows/ci.yml`) использует Python 3.9, 3.12 и 3.15, а также Node 24.

## Релизы {#releases}

Каждый тег `v*` запускает workflow Release (полные наборы тестов, образ Docker в GHCR и заметки из `CHANGELOG.md`), DMG для macOS, AppImage для Linux и Windows:

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Пакеты выходят без адреса телеметрии, если при сборке не указан `NEVERRED_BUILD_SINK`; если собираешь проект сам, ничего никому не отправляется.

После публикации подпиши ассеты (`ssh-keygen -Y sign`, Ed25519) и загрузи их `.sig` в Release: без подписи приложение не ставит обновления (отказывает безопасно). Полная процедура — в `docs/ops/releases.md` в репозитории.

Код на [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).

## Лицензия {#licencia}

NeverRed — свободное программное обеспечение: его можно использовать, изучать, изменять и распространять на условиях [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE) версии 3 или любой более поздней. Гарантий нет. То, что включено от других авторов, перечислено в [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md) (на испанском).
