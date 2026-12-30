---
layout: page
title: API
lang: zh
ref: /api/
permalink: /zh/api/
eyebrow: 文档
description: HTTP 端点、基于会话的认证、行情、遥测和响应码。
---

会话保存在 `HttpOnly` cookie 中；脚本也可以使用 `Authorization: Bearer`。CORS 仅限同源。从 2.17.0 起，使用 HTTPS 时 cookie 名为 `__Host-nr_session`；桌面版在 `Host` 不是 `127.0.0.1`、`localhost` 或 `::1` 时返回 `421`。从 2.18.0 起，应用会通过 `X-NeverRed-User` 发送其所持数据所属账户的 `id`：如果会话属于另一个账户，则返回 `401`。此请求头可选。

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>认证与账户</h3>
    <p>注册、登录、找回密码、演示和删除账户。</p>
    <span aria-hidden="true">查看端点 →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>会话</h3>
    <p>查看自己的会话，并轮换以结束其他会话。</p>
    <span aria-hidden="true">查看端点 →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>管理</h3>
    <p>安装中的账户：列表、角色、密码和两步验证。</p>
    <span aria-hidden="true">查看端点 →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>记账</h3>
    <p>读取和保存账户、分录、预算和周期分录。</p>
    <span aria-hidden="true">查看端点 →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>行情</h3>
    <p>Alpha Vantage 密钥、代码、自定义顺序和历史。</p>
    <span aria-hidden="true">查看端点 →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>系统与遥测</h3>
    <p>服务状态、标签页心跳和遥测同意。</p>
    <span aria-hidden="true">查看端点 →</span>
  </a>
</div>

## 认证与账户 {#autenticacion}

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/register` | `{name, email, password}`（从 2.15.0 起还有可选的 `lang`）→ `201 {token, user}`（已存在则 409）。在 `NEVERRED_VERIFY_EMAIL=1` 时只使用 `{email, lang}`，始终返回 `202 {pending: true}` 且不建立会话：链接通过邮件发送 |
| POST | `/api/verify` | 确认链接中的 `{token}` → `200 {pending: true, email}`，不做任何更改。提交 `{token, name, password, terms}`（以及可选的 `lang`）则用这些数据创建账户 → `200 {token, user}` 并建立会话。`terms` 是 `/api/health` 中的版本。链接无效时返回带 `code: "link"` 的 400，缺少条款时返回带 `code: "terms"` 的 400 |
| POST | `/api/terms` | `{version}` 接受现行条款；当 `user.terms_required` 带有其版本时需要接受（如果已不是现行版本则返回 409） |
| POST | `/api/login` | `{email, password}` → `200 {token, user}`（失败返回 401，限流时返回 429；如果是 2.16.0 之前尚未确认的账户，返回带 `code: "unverified"` 的 403，并重新发送链接）。启用两步验证（2.20.0）时，返回带 `code: "second_factor"` 和 5 分钟有效的 `ticket` 的 `401`：还需要输入验证码。从 2.23.0 起，账户被停用时返回带 `code: "suspended"` 的 `403`。如果服务器能发送邮件，登录时会设置 `nr_device` Cookie：不保存它的程序每次都算作新的浏览器，账户会收到通知（每天最多 5 封） |
| POST | `/api/login/code` | `{ticket, code}`（2.20.0）→ `200 {token, user}`。`code` 是应用的验证码或恢复码；使用恢复码时，`recovery_left` 表示剩余数量。如果许可已过期，返回带 `code: "ticket"` 的 `403` |
| POST | `/api/logout` | 结束当前会话 |
| POST | `/api/password` | `{current, new, code}` 修改密码并结束其他会话；从 2.23.0 起，还会使尚未使用的找回链接失效 |
| POST | `/api/email` | `{current, code, email}` 更改账户邮箱（2.23.0）。如果服务器能发送邮件，返回 `202 {ticket}`：此时尚未更改，新地址会收到 6 位验证码（一天超过 5 次则返回 `429`）。否则返回 `200 {user}`（如果属于其他账户则为 `409`） |
| POST | `/api/email/confirm` | `{ticket, code}` 完成更改 → `200 {user}`。验证码不对时返回带 `code: "mail_code"` 的 `403`，超过一小时则带 `code: "ticket"` |
| GET | `/api/second-factor` | 两步验证的状态（2.20.0）→ `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}`，已启用时还需 `code` → `200 {secret, ticket}`：供应用使用的新密钥。在下一步之前不会有任何改变 |
| POST | `/api/second-factor/enable` | `{ticket, code}`：用应用的验证码启用，或更换密钥 → `200 {user, recovery_codes}`，并结束其他会话 |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`：十个新的恢复码；之前的不再有效 |
| POST | `/api/second-factor/disable` | `{current, code}` 将其关闭（公共服务器返回 403） |
| POST | `/api/second-factor/later` | 登录时不再提示启用 |
| POST | `/api/reset-request` | `{email}` 发送找回链接（1 小时）；对尚未确认的账户，发送用于创建账户的链接 |
| POST | `/api/reset-confirm` | `{token, new}` 完成找回 |
| POST | `/api/demo` | 无需注册，创建一个属于自己的临时演示（`user.demo: true`）并建立会话；4 小时后删除。同时存在过多时返回 `503`。`{lang}`（可选，2.18.0）为其数据的语言 |
| DELETE | `/api/account` | `{current, code}`：删除用户及其所有数据（内部事件日志中也不留痕迹）。如果它是唯一的管理员且还有其他账户，则为 `409`（2.22.0） |
| GET | `/api/me` | 当前用户 + `last_export`（最近一次手动备份）。`user.remember`（2.17.0）：登录时未勾选“下次记住我”则为 `false`。`user.tour`（2.21.0）是“新手引导”的步骤：`0` 为未开始，`-1` 为已完成或已退出。`user.admin`（2.22.0）：账户是管理员时为 `true`，否则不出现 |
| PUT | `/api/me` | `{name}` 修改账户名称（1 到 40 个字符）；`{lang}`（2.15.0）修改界面和邮件的语言：`es`、`gl`、`en`、`pt`、`de`、`fr`、`it`、`ja`、`zh` 或 `ru`（其他值返回 400）；`{tour}`（2.21.0）为引导的步骤，-1 到 99 的整数 |

只有当账户使用两步验证（2.20.0）时才需要 `code`：它是应用的验证码或恢复码，只能使用一次。如果缺少或不正确，返回带 `code: "second_factor"` 的 `403`（失败次数过多时返回 `429`）；如果是密码错误，返回不带 `code` 的 `403`。在公共服务器上，启用之前几乎所有请求都返回带 `code: "second_factor_required"` 的 `403`。

## 会话 {#sesiones}

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/sessions` | 自己的会话。`device`（2.18.0）为其浏览器和系统，例如 `Firefox · Windows`；未知时为 `""` |
| POST | `/api/sessions/rotate` | 结束其他会话 |

## 管理 {#administracion}

从 2.22.0 起，仅限管理员账户：其他账户会收到 `403` 和 `code: "admin"`。`current` 和 `code` 是管理员自己的。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | 安装中的账户，从最早到最新，每页 20 个 → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`。`next` 是下一页的 `after`，或 `null`；`book_max` 是配额（`0` = 无配额）。不包括演示账户和未确认的注册。`suspended`（2.23.0）是停用的时间（`0` = 未停用） |
| POST | `/api/admin/accounts` | `{q, after}`（2.23.0）：内容相同，只列出名称或邮箱中包含 `q` 的账户 |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` 授予（`true`）或取消（`false`）角色。如果是第一个账户或唯一的管理员，则为 `409` |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` 创建一次性链接以设置密码 → 已通过邮件发送时为 `200 {sent: true}`（发送失败为 `502`），服务器没有邮件时为 `200 {link, expires_at}` |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` 关闭该账户的两步验证（未使用时为 `409`） |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}`（2.23.0）停用（`true`）或重新启用（`false`）该账户。如果是管理员则为 `409` |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}`（2.23.0）删除该账户及其所有数据。如果是管理员则为 `409` |

## 记账 {#contabilidad}

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/data` | 用户的账目，金额为十进制，带 `ETag`。如果保存的数据已损坏，返回带 `code: "data_unreadable"` 的 `500`。从 2.17.0 起返回 `{data, etag}`（客户端接受时会压缩），`If-None-Match` 匹配时返回 `304`。请使用正文中的 `etag`：会压缩的代理会改动响应头 |
| PUT | `/api/data` | 完整保存 `{accounts, entries, seq, currency, budgets, recurring}`，否则什么也不保存（有任何无效内容则 400）。带 `If-Match` 时，如果另一台设备先保存了，或（从 2.16.1 起）删除了数据，返回 409。如果超过 `NEVERRED_USER_MAX_BYTES` 并使账簿变大，返回带 `code: "quota"` 的 `413` |
| DELETE | `/api/data` | `{current, code}`：凭你的密码删除你的账目数据和历史；会保留一个可以恢复的“全部删除之前”版本（密码错误则 403） |
| GET | `/api/data/snapshots` | 版本历史：日期、原因和大小 |
| POST | `/api/data/snapshots` | `{reason: "import"}` 在导入前保存一份副本；从 2.16.1 起，`{reason: "conflict"}` 在解决冲突前保存。带 `data`（2.17.0）时保存所提交的数据，而不是服务器上的数据。如果正文无法读取或超过 10 MB，则返回 `400`（2.23.0） |
| POST | `/api/data/snapshots/<id>/restore` | `{code}`：恢复该版本；需要 `If-Match`，并先保存当前版本 |
| GET | `/api/data/snapshots/<id>/download` | 以 JSON 下载该版本 |
| GET | `/api/diagnose` | 诊断你的数据，只读 |
| POST | `/api/export-log` | 记录一次手动导出（用于备份提醒） |

金额用数字和小数点书写，最多两位小数，最大为 `9999999999999.99`。指数形式（`1e3`）、千位分隔符和更大的金额会得到 400。

从 2.23.0 起，如果服务器正忙于处理其他大型账簿，会返回带 `Retry-After` 的 `503`：请在相应秒数后重试。

## 行情 {#mercado}

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/market/status` | 是否有自己的密钥？+ 代码数量 + 当日剩余配额 |
| POST | `/api/market/key` | `{key}` 保存你个人的 Alpha Vantage 密钥（只存在服务器上） |
| DELETE | `/api/market/key` | 删除你的 Alpha Vantage 密钥 |
| GET | `/api/market/tickers` | 你的代码及最新收盘价和趋势（来自缓存，不消耗配额） |
| POST | `/api/market/tickers` | `{symbol}` 添加一个代码（验证并下载其序列；如果 Alpha Vantage 没有响应，返回 429“无响应”，不消耗配额） |
| PUT | `/api/market/order` | `{order}` 保存你自定义的代码顺序（你的代码列表） |
| DELETE | `/api/market/tickers?symbol=X` | 移除一个代码 |
| GET | `/api/market/history?symbol=X` | 每日收盘序列（约 100 个交易日；未复权，复权数据为付费功能）+ 最低/最高/涨跌 + 股息/拆股（`&refresh=1` 强制下载） |

## 系统与遥测 {#sistema}

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/ping` | `{tab}` 用于自动关闭的标签页心跳（无需认证）。从 2.16.1 起还有 `hidden` 和 `closing`（可选）：标签页被隐藏或正在关闭时为 `true`。响应中的 `quit_when_idle`（2.17.0）为 `false` 时无需再发送心跳 |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`。剩余空间少于 500 MB 时 `disk` 为 `"low"`；此时公共服务返回带 `ok: false` 的 `503`。设置了 `NEVERRED_BACKUP_DIR` 时，`backup`（2.17.0）表示最近一次备份的结果：`ok`、`failed` 或 `pending`。从 2.18.0 起，`mail` 表示能否发送邮件；在桌面应用中，`updates` 表示打开时是否检查更新。从 2.23.0 起，桌面应用也会给出 `backup`（自动备份关闭时为 `off`），可以设置时还有 `copies: true` |
| POST | `/api/telemetry` | 记录功能使用情况（未同意时 403；目录外的事件或保留给服务器的事件，如 `modo_*`、`so_*`、`libro_*` 或 `cuenta_activa_dia`，返回 400；从 2.17.0 起，每个账户每天超过 2000 个事件返回 429） |
| GET | `/api/telemetry-consent` | 遥测选项的状态 |
| PUT | `/api/telemetry-consent` | `{enabled}` 开启或关闭。关闭会删除保存在你服务器上的内容，但不会删除已发送的内容 |
| GET | `/api/telemetry-summary` | 你最近 30 天保存在此服务器上的事件 → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | 向接收端发送的状态：是否有目标、最近一次成功、失败次数和下次尝试 |
| POST | `/api/telemetry-forward` | 立即发送待发内容 → `200 {configured, pending, sent}`（演示中返回 403；距上次发送不足一分钟时返回 429） |
| PUT | `/api/updates` | `{enabled}`（2.18.0）：桌面应用打开时是否检查更新。对整个安装生效。桌面应用之外返回 `404`。从 2.23.0 起仅限管理员（其他账户返回带 `code: "admin"` 的 `403`） |
| GET | `/api/backups` | 桌面应用的自动备份（2.23.0），仅限管理员 → `200 {enabled, folder, path, last, problem}`：所选文件夹（`""` = 数据文件夹）、保存位置、最近一次备份的时间（`0` = 没有）以及问题（`""`、找不到文件夹时为 `missing`，或 `failed`）。桌面应用之外或设置了 `NEVERRED_BACKUP_DIR` 时返回 `404` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` 保存设置并返回同样的内容。会先完成应做的备份：如果做不到，返回带 `code: "folder"` 的 `400`，什么都不改变 |
