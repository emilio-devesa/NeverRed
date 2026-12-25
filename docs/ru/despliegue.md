---
layout: page
title: Развёртывание
lang: ru
ref: /despliegue/
permalink: /ru/despliegue/
eyebrow: Документация
description: Docker, VPS с Python, переменные окружения и резервные копии.
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">Копировать</button>
    </header>
    <p>Образ публикуется в GHCR с каждым релизом. База данных хранится в томе <code>neverred-data</code>.</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Свой сервер</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Копировать</button>
    </header>
    <p>Запусти сервер с Python и публикуй его только по HTTPS, за Caddy или с прямым TLS.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

Образ собирает и публикует workflow Release для каждого тега (`ghcr.io/emilio-devesa/neverred:2.18.0`, а также `:2.18` и `:latest`). Можно использовать и входящий в комплект `compose.yaml`: `docker compose up -d --build`. База данных хранится в томе.

Пример слушает только на твоём компьютере. Чтобы заходить с другого, поставь перед ним прокси с TLS: не открывай порт без шифрования. Оставь порт на `127.0.0.1` и за Caddy: если открыть его всей сети, можно будет зайти без шифрования и в обход Caddy (и `ufw`).

## Обычный VPS {#vps}

Всегда работай по **HTTPS**: за Caddy с автоматическим TLS (пример в `Caddyfile`) или с прямым TLS через `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## Переменные окружения {#variables}

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Адрес и порт |
| `NEVERRED_DB` | `backend/neverred.db` | Путь к БД (`/data/neverred.db` в Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | Прямой HTTPS |
| `NEVERRED_SESSION_DAYS` | `30` | Срок действия сеансов |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Истечение при бездействии |
| `NEVERRED_TRUST_PROXY` | — | `1` только если твоему прокси (Caddy, nginx) можно доверять и к серверу нельзя попасть в обход него: тогда ограничение применяется к реальному IP, последнему значению `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = метрики задержки по запросам (JSON в консоль); `NEVERRED_LOG_FILE` пишет их в файл. Без тел запросов и без `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Ключ сервера для Инструменты → Рынок (каждый пользователь может сохранить и свой) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = останавливает сервер при закрытии последней вкладки (режим `.app` на macOS) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Секунд между закрытием последней вкладки и остановкой сервера |
| `NEVERRED_NO_UPDATE` | — | `1` = настольное приложение не проверяет обновления и скрывает эту настройку |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Защита от перебора, по IP и по действию (вход, регистрация, восстановление пароля…). Сеть IPv6 /64 считается одним клиентом |
| `NEVERRED_BACKUP_DIR` | — | Папка, куда сервер ежедневно копирует БД (хранит 14). Лучше вне тома или диска с БД. С версии 2.17.0 проверяет каждую копию, прежде чем принять её |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | Письма для восстановления. Без SMTP ссылка не отправляется |
| `NEVERRED_DEBUG` | — | `1` = без SMTP выводит ссылку для восстановления в консоль. Только для локального использования |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Ссылки в письмах |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = публичный сервис: подтверждение почты до создания аккаунта, принятие условий и квота на книгу. Для запуска нужны SMTP и `NEVERRED_APP_URL` |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | Новых аккаунтов с одного IP в день при `NEVERRED_VERIFY_EMAIL=1` (`0` = без ограничения). Увеличь, если у многих пользователей общий IP |
| `NEVERRED_USER_MAX_BYTES` | `0` (5 МБ с `NEVERRED_VERIFY_EMAIL=1`) | Максимальный размер книги каждого пользователя. Сохранение сверх него отклоняется, только если книга растёт |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | С версии 2.17.0: сколько МБ может занимать история версий всего сервера (`0` = без предела). Сверх этого удаляются самые старые версии того, кто занимает больше всех, но никогда — последняя версия пользователя |
| `NEVERRED_INACTIVE_DAYS` | `0` (никогда) | Дней без входа, после которых отправляется предупреждение по почте; учётная запись удаляется через 30 дней, если никто не войдёт |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | `secret.key` рядом с БД | Ключ, которым шифруются ключи Alpha Vantage в БД. Храни его вне тома с копиями |
| `NEVERRED_VERSION` | (из `backend/config.py`) | Подменяет версию, которую сообщает `/api/health`; лучше не трогать |

С версии 2.15.0 письма учётной записи отправляются на языке каждого пользователя (на испанском, если он ничего не выбрал).

## Телеметрия {#telemetria}

У сервера, запущенного из исходного кода или в Docker, нет получателя телеметрии: он ничего не отправляет. В официальных настольных пакетах получатель есть, но связь с ним не устанавливается, пока кто-то в установке не согласится. Подробнее — в [руководстве пользователя]({{ '/ru/guia/' | relative_url }}#telemetria).

## Резервные копии {#copias}

```bash
python3 backend/backup.py   # backend/backups/, хранит последние 14
```

Автоматизируй это через cron каждую ночь (см. заголовок скрипта) или поручи серверу через `NEVERRED_BACKUP_DIR`. В Docker направь эту папку на второй том или папку хоста: внутри тома с БД она пропала бы вместе с ней. Приложение также экспортирует JSON вручную.

История версий в приложении не заменяет эти копии: она хранится в той же базе данных.
