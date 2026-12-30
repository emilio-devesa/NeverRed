---
layout: page
title: 开发
lang: zh
ref: /desarrollo/
permalink: /zh/desarrollo/
eyebrow: 文档
description: NeverRed 的代码结构、测试和发布流程。
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>标准库后端</h3>
    <p>不依赖第三方库的 Python：HTTP 服务器、认证、SQLite、行情和遥测。</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>原生 JavaScript 前端</h3>
    <p>原生 HTML、CSS 和 JavaScript，没有框架，也没有构建步骤。纯会计逻辑与 Node 测试共用。</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>使用 SQLite 持久化，带 WAL、外键和迁移。数据库会自动创建，数据在更新后依然保留。</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 项测试</h3>
    <p>617 项后端测试、555 项前端测试和 55 项 Windows 自检。每次推送到 <code>main</code> 和开发分支以及拉取请求时运行 CI。</p>
  </article>
</div>

## 结构 {#estructura}

不依赖第三方库：后端使用 Python 标准库，前端使用原生 JS。

- `app.js`（组装和启动）+ `js/`（ES 模块：`core`、`views`、`data`、`ui` 和 `i18n`）+ `lib/contabilidad.js`（与测试共用的纯逻辑）
- `js/i18n/` — 翻译（从 2.15.0 起）：键是西班牙语原文，每种语言是一张 JSON 表（`en.json`、`de.json`…）；缺少的内容以西班牙语显示
- `index.html`、`styles.css`、`icon.svg`、PWA（`manifest.webmanifest`、`sw.js`）
- `backend/`：
  - `server.py` — HTTP 服务器（Handler、路由表、会话）和启动
  - `routes_auth.py`、`routes_twofactor.py`、`routes_admin.py`、`routes_data.py`、`routes_market.py`、`routes_telemetry.py` — 账户、两步验证、账户管理、数据、行情和遥测的路由
  - `ratelimit.py`、`auditlog.py`、`mail.py`、`mail_i18n.py` — 尝试次数限制、审计日志，以及以每位用户的语言发送的账户邮件
  - `config.py` — 路径、目录和 **唯一的版本号**（目前为 `2.23.0`）
  - `schema.py` — SQLite 连接（WAL、外键）、模式和迁移
  - `auth.py` — 密码（PBKDF2）和用户
  - `twofactor.py` — 两步验证：TOTP 验证码和恢复码（从 2.20.0 起）
  - `validation.py` — 账目数据的验证和修复（与前端规则相同）
  - `static.py` — 白名单、ETag/gzip/304、CSP
  - `money.py`、`integrity.py` — 以分为单位的精确金额和数据诊断
  - `diagnose_data.py`、`migrate_data.py` — 检查和迁移工具
  - `market.py` — Alpha Vantage 代理和按代码的缓存
  - `telemetry.py`、`telemetry_forward.py`、`telemetry_common.py` — 需选择加入的遥测（存储、签名发送以及与接收方的约定）。接收方（监视器和中继）在 [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor) 分支中开发
  - `backup.py`、`seed_demo.py`、`tests/`
- `frontend/tests/` — 针对逻辑、同步、遥测、Service Worker 和无障碍的 Node 测试
- `e2e/` — 在真实 Chromium 浏览器中的完整流程（不属于应用；由 CI 运行）
- `packaging/macos/`（`.app` + 通用 `.dmg`）、`packaging/linux/`（AppImage）、`packaging/windows/`（安装程序和 ZIP）以及 `packaging/update-common.sh`（共用的 Ed25519 签名、验证和更新）
- `packaging/i18n/` — 启动器和更新窗口的十种语言文本（从 2.18.0 起）
- `Dockerfile`、`compose.yaml`、`Caddyfile`；CI 和发布工作流位于 `.github/workflows/`
- `docs/ops/` — 已删去敏感信息的遥测和发布运维文档（不含机密）

## 测试 {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # 后端
node --test frontend/tests/*.test.mjs                              # 前端
python3 packaging/windows/selftest.py                              # Windows 安装包
```

必须使用 glob `*.test.mjs`：`node --test frontend/tests/` 在 Node ≥ 22 上会失败。CI（`.github/workflows/ci.yml`）使用 Python 3.9、3.12、3.15 和 Node 24。

## 发布 {#releases}

每个 `v*` 标签都会触发 Release 工作流（完整测试套件、GHCR 上的 Docker 镜像和来自 `CHANGELOG.md` 的发布说明）、macOS DMG、Linux AppImage 和 Windows：

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

除非构建时指定 `NEVERRED_BUILD_SINK`，安装包不带遥测目标；自己构建项目不会向任何人发送任何内容。

发布后，为资产签名（`ssh-keygen -Y sign`，Ed25519），并把它们的 `.sig` 上传到 Release：没有签名，应用不会安装更新（以安全方式失败）。完整流程见仓库中的 `docs/ops/releases.md`。

代码位于 [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed)。

## 许可证 {#licencia}

NeverRed 是自由软件：你可以依据 [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE) 第 3 版或任何更高版本使用、研究、修改和分享它。不提供任何担保。其中包含的其他作者的内容见 [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md)（西班牙语）。
