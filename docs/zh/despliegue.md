---
layout: page
title: 部署
lang: zh
ref: /despliegue/
permalink: /zh/despliegue/
eyebrow: 文档
description: Docker、使用 Python 的 VPS、环境变量和备份。
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">复制</button>
    </header>
    <p>镜像随每个版本发布到 GHCR。数据库保存在卷 <code>neverred-data</code> 中。</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>自己的服务器</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">复制</button>
    </header>
    <p>用 Python 启动服务器，并且只通过 HTTPS 对外提供，放在 Caddy 后面或直接使用 TLS。</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

镜像由 Release 工作流在每个标签上构建并发布（`ghcr.io/emilio-devesa/neverred:2.23.0`）。Release 发布后，`:2.23` 和 `:latest` 才会指向这个镜像。也可以使用附带的 `compose.yaml`：`docker compose up -d --build`。数据库保存在卷中。

从 2.19.0 起，镜像也支持 `arm64`（安装 64 位系统的 Raspberry Pi 和 ARM 服务器）。此外，使用 `compose.yaml` 时，容器只能写入 `/data` 和 `/tmp`，最多占用 512 MB 内存（`mem_limit`）：如果把备份或密钥放在其他文件夹，请将其挂载为卷。如果是公共服务，可能会同时保存许多大型账簿，请把该限制提高到 1 GB。

示例只在你的电脑上监听。要从另一台电脑访问，请在前面放一个带 TLS 的代理：不要以明文开放端口。即使在 Caddy 后面，也请让端口保持在 `127.0.0.1`：如果向整个网络开放，就可以不加密、绕过 Caddy（以及 `ufw`）直接访问。

## 普通 VPS {#vps}

始终通过 **HTTPS** 提供服务：放在自动 TLS 的 Caddy 后面（示例见 `Caddyfile`），或通过 `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY` 直接使用 TLS。

## 第一个账户 {#primera-cuenta}

从 2.22.0 起，最先创建的账户是管理员，且其角色不能取消：请在把地址告诉别人之前自己先创建。如果在已有的服务器上，最早的账户不是你的，请用 `NEVERRED_ADMIN` 和你账户的邮箱启动一次；第一个账户仍然是管理员。[管理员可以做什么]({{ '/zh/guia/' | relative_url }}#administrar-cuentas)。

## 环境变量 {#variables}

| 变量 | 默认值 | 用途 |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | 监听地址和端口 |
| `NEVERRED_DB` | `backend/neverred.db` | 数据库路径（Docker 中为 `/data/neverred.db`） |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | 直接 HTTPS |
| `NEVERRED_SESSION_DAYS` | `30` | 会话有效期 |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | 闲置过期 |
| `NEVERRED_TRUST_PROXY` | — | 仅当你的代理（Caddy、nginx）可信、且无法绕过它访问服务器时设为 `1`：此时限流基于真实 IP，即 `X-Forwarded-For` 的最后一个值 |
| `NEVERRED_METRICS` | — | `1` = 每个请求的延迟指标（在控制台输出 JSON）；`NEVERRED_LOG_FILE` 将其写入文件。不含请求体，也不含 `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | 工具 → 行情所用的服务器密钥（每位用户也可以保存自己的） |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = 关闭最后一个标签页时停止服务器（macOS 的 `.app` 模式） |
| `NEVERRED_IDLE_TIMEOUT` | `20` | 从关闭最后一个标签页到服务器停止之间的秒数 |
| `NEVERRED_NO_UPDATE` | — | `1` = 桌面应用不检查更新，并隐藏该设置 |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | 防暴力破解，按 IP 和操作（登录、注册、找回密码等）分别计数。一个 IPv6 /64 网络算作一个客户端 |
| `NEVERRED_BACKUP_DIR` | — | 服务器每天复制一份数据库的文件夹（保留 14 份）。最好放在数据库所在卷或磁盘之外。从 2.17.0 起，每份副本都会先经过检查才算有效。在桌面应用中，它优先于 **自动备份** 设置（2.23.0） |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | 账户邮件：找回密码、确认，以及从 2.23.0 起的安全通知。没有 SMTP 就不会发送。端口 587（STARTTLS），从 2.23.0 起也可用 465（从连接开始就加密） |
| `NEVERRED_DEBUG` | — | `1` = 没有 SMTP 时，在控制台显示找回链接。仅限本地使用 |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | 邮件中的链接 |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = 公共服务：创建账户前确认邮箱、接受条款、强制两步验证（2.20.0），并对每个账簿设置配额。启动需要 SMTP 和 `NEVERRED_APP_URL` |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | 自 2.23.0 起，用于隐私政策和条款的服务提供者信息：名称、税号、地址、联系方式、托管和邮件发送的供应商及所在国家，以及访问日志和备份的保留天数。设置 `NEVERRED_VERIFY_EMAIL=1` 时，启动时会提示缺少的项目 |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | `NEVERRED_VERIFY_EMAIL=1` 时每个 IP 每天可创建的新账户数（`0` = 不限）。如果许多用户共用同一个 IP，请调高 |
| `NEVERRED_USER_MAX_BYTES` | `0`（`NEVERRED_VERIFY_EMAIL=1` 时为 5 MB） | 每位用户账簿的最大大小。超出时，只有让账簿变大的保存才会被拒绝 |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | 从 2.17.0 起：整个服务器的版本历史可占用的 MB 数（`0` = 不限）。超出时，先删除占用最多的用户的最旧版本，绝不删除任何人的最新版本 |
| `NEVERRED_INACTIVE_DAYS` | `0`（从不） | 多少天未登录后发送邮件提醒；如果 30 天后仍无人登录，账户将被删除。不适用于管理员（2.22.0）和已停用的账户（2.23.0） |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | 数据库旁的 `secret.key` | 用于加密数据库中 Alpha Vantage 密钥的密钥；从 2.20.0 起，也加密两步验证的密钥。请将其保存在备份卷之外，并单独备份：没有它，只能用恢复码登录 |
| `NEVERRED_2FA_OFF` | — | 从 2.20.0 起：启动时要关闭两步验证的账户邮箱。用完后请移除该变量。[何时使用]({{ '/zh/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | 从 2.22.0 起：如果第一个账户不是你的，启动时要设为管理员的账户邮箱。用完后请移除该变量。[第一个账户](#primera-cuenta) |
| `NEVERRED_VERSION` | （来自 `backend/config.py`） | 覆盖 `/api/health` 报告的版本；最好不要改动 |

从 2.15.0 起，账户邮件以每位用户的语言发送（未选择时为西班牙语）。

## 遥测 {#telemetria}

从源代码或 Docker 启动的服务器没有遥测接收方：它什么也不发送。官方桌面安装包带有一个接收方，但在安装中有人同意之前不会联系它。详情见 [使用指南]({{ '/zh/guia/' | relative_url }}#telemetria)。

## 备份 {#copias}

```bash
python3 backend/backup.py   # backend/backups/，保留最近 14 份
```

可以用 cron 每晚自动执行（见脚本开头），或通过 `NEVERRED_BACKUP_DIR` 交给服务器完成。在 Docker 中，请把该文件夹指向第二个卷或主机上的文件夹：放在数据库所在的卷里，会和数据库一起丢失。应用也可以手动导出 JSON。

应用的版本历史不能替代这些备份：它和数据库存放在一起。

在 2.22.0 及更早版本中，已删除的数据可能仍留在数据库以及之后创建的备份中（使用 Docker 时不会）。从 2.23.0 起会将其覆盖，首次启动时还会清理以前的残留：磁盘需要有相当于数据库两倍大小的可用空间。旧备份不会改变：请删除不再需要的备份。
