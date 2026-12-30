---
layout: page
title: デプロイ
lang: ja
ref: /despliegue/
permalink: /ja/despliegue/
eyebrow: ドキュメント
description: Docker、Python を使う VPS、環境変数、バックアップ。
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">コピー</button>
    </header>
    <p>イメージはリリースごとに GHCR で公開されます。データベースはボリューム <code>neverred-data</code> に保持されます。</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>自前のサーバー</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">コピー</button>
    </header>
    <p>Python でサーバーを起動し、Caddy の背後か直接 TLS で、HTTPS でのみ公開します。</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

イメージはタグごとに Release ワークフローがビルドして公開します（`ghcr.io/emilio-devesa/neverred:2.23.0`）。`:2.23` と `:latest` は、Release が公開されるとこのイメージに切り替わります。付属の `compose.yaml` も使えます：`docker compose up -d --build`。データベースはボリュームに保持されます。

2.19.0 からは `arm64`（64 ビットのシステムを入れた Raspberry Pi や ARM サーバー）でも動きます。また、`compose.yaml` ではコンテナが書き込めるのは `/data` と `/tmp` だけで、メモリは最大 512 MB です（`mem_limit`）。バックアップや鍵を別のフォルダーに置く場合は、ボリュームとしてマウントしてください。公開サービスでは、大きな帳簿が同時に多数保存されることがあるため、この上限を 1 GB に上げてください。

この例はあなたのパソコンでのみ待ち受けます。別のパソコンからアクセスするには、前段に TLS 付きのプロキシを置いてください。ポートを平文で公開しないでください。Caddy の背後でもポートは `127.0.0.1` のままにしてください。ネットワーク全体に公開すると、暗号化なしで、Caddy も `ufw` も通らずにアクセスできてしまいます。

## 一般的な VPS {#vps}

必ず **HTTPS** で提供してください。自動 TLS の Caddy の背後（例は `Caddyfile`）か、`NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY` による直接 TLS です。

## 最初のアカウント {#primera-cuenta}

2.22.0 から、最初に作られたアカウントが管理者になり、その役割は外せません。アドレスを誰かに教える前に、自分で作成してください。以前からあるサーバーで、いちばん古いアカウントが自分のものでない場合は、`NEVERRED_ADMIN` に自分のアカウントのメールアドレスを指定して一度起動してください。最初のアカウントも管理者のままです。[管理者にできること]({{ '/ja/guia/' | relative_url }}#administrar-cuentas)。

## 環境変数 {#variables}

| 変数 | 既定値 | 用途 |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | 待ち受けアドレスとポート |
| `NEVERRED_DB` | `backend/neverred.db` | データベースのパス（Docker では `/data/neverred.db`） |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | 直接 HTTPS |
| `NEVERRED_SESSION_DAYS` | `30` | セッションの有効期間 |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | 無操作による失効 |
| `NEVERRED_TRUST_PROXY` | — | プロキシ（Caddy、nginx）が信頼でき、かつそれを通らずにサーバーへ到達できない場合のみ `1`。その場合、制限は実際の IP（`X-Forwarded-For` の最後の値）に対して行われます |
| `NEVERRED_METRICS` | — | `1` = リクエストごとのレイテンシー指標（コンソールに JSON）。`NEVERRED_LOG_FILE` でファイルに書き出します。本文と `/api/ping` は含みません |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | ツール → マーケット用のサーバーのキー（各ユーザーも自分のキーを保存できます） |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = 最後のタブを閉じたらサーバーを停止（macOS の `.app` モード） |
| `NEVERRED_IDLE_TIMEOUT` | `20` | 最後のタブを閉じてからサーバーが停止するまでの秒数 |
| `NEVERRED_NO_UPDATE` | — | `1` = デスクトップアプリはアップデートを確認せず、その設定を表示しない |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | 総当たり攻撃への対策（IP ごと、かつログイン・登録・パスワード再設定などの操作ごと）。IPv6 の /64 ネットワークは 1 クライアントとして数えます |
| `NEVERRED_BACKUP_DIR` | — | サーバーがデータベースを毎日コピーするフォルダー（14 件保持）。データベースのボリュームやディスクの外が望ましい。2.17.0 からは、各コピーを確認してから採用します。デスクトップアプリでは **自動バックアップ** の設定より優先されます（2.23.0） |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | アカウントのメール：再設定、確認、2.23.0 からはセキュリティの通知。SMTP がなければ送られません。ポートは 587（STARTTLS）、2.23.0 からは 465（最初から暗号化）も使えます |
| `NEVERRED_DEBUG` | — | `1` = SMTP がない場合、再設定リンクをコンソールに表示。ローカル利用専用 |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | メール内のリンク |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = 公開サービス：アカウント作成前のメール確認、利用条件への同意、必須の2段階認証（2.20.0）、帳簿ごとの容量制限。起動には SMTP と `NEVERRED_APP_URL` が必要 |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | 2.23.0 から。プライバシーポリシーと利用条件に表示する提供者の情報：名前、税番号、住所、連絡先、ホスティングとメール送信の事業者と国、アクセスログとバックアップの保存日数。`NEVERRED_VERIFY_EMAIL=1` の場合、足りない項目を起動時に知らせます |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | `NEVERRED_VERIFY_EMAIL=1` のとき、IP ごとの 1 日あたりの新規アカウント数（`0` = 制限なし）。多くのユーザーが同じ IP を共有する場合は増やしてください |
| `NEVERRED_USER_MAX_BYTES` | `0`（`NEVERRED_VERIFY_EMAIL=1` では 5 MB） | 各ユーザーの帳簿の最大サイズ。超える保存は、帳簿が大きくなる場合にのみ拒否されます |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | 2.17.0 から：サーバー全体のバージョン履歴が使える容量（MB、`0` = 上限なし）。超えると、最も多く使っているユーザーの古いバージョンから削除されます。各ユーザーの最新のバージョンは残ります |
| `NEVERRED_INACTIVE_DAYS` | `0`（なし） | ログインがない日数。過ぎるとメールで知らせ、その 30 日後までに誰もログインしなければアカウントを削除します。管理者（2.22.0）と停止中のアカウント（2.23.0）には適用されません |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | データベースの隣の `secret.key` | データベース内の Alpha Vantage キーと、2.20.0 からは2段階認証の鍵を暗号化する鍵。バックアップのボリュームの外に保管し、別にコピーも取ってください。失うと、リカバリーコードでしかログインできません |
| `NEVERRED_2FA_OFF` | — | 2.20.0 から。起動時に2段階認証を解除するアカウントのメールアドレス。使ったあとは変数を外してください。[使う場面]({{ '/ja/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | 2.22.0 から。最初のアカウントが自分のものでないときに、起動時に管理者にするアカウントのメールアドレス。使ったあとは変数を外してください。[最初のアカウント](#primera-cuenta) |
| `NEVERRED_VERSION` | （`backend/config.py` から） | `/api/health` が返すバージョンを上書き。触らないのが無難です |

2.15.0 から、アカウントのメールは各ユーザーの言語で送られます（選んでいなければスペイン語）。

## テレメトリー {#telemetria}

ソースコードや Docker で起動したサーバーにはテレメトリーの受信先がなく、何も送りません。公式のデスクトップパッケージには受信先がありますが、インストールの誰かが同意するまでは接続しません。詳しくは [使い方ガイド]({{ '/ja/guia/' | relative_url }}#telemetria) を参照してください。

## バックアップ {#copias}

```bash
python3 backend/backup.py   # backend/backups/、最新 14 件を保持
```

cron で毎晩自動化するか（スクリプトの冒頭を参照）、`NEVERRED_BACKUP_DIR` でサーバーに任せます。Docker では、そのフォルダーを 2 つ目のボリュームかホストのフォルダーに向けてください。データベースのボリューム内では、データベースと一緒に失われてしまいます。アプリからは JSON を手動でエクスポートすることもできます。

アプリのバージョン履歴はこのバックアップの代わりにはなりません。同じデータベースに保存されているからです。

2.22.0 までは、削除したデータがデータベースやその後に作成したバックアップの中に残ることがありました（Docker では残りません）。2.23.0 からは上書きされ、最初の起動時に残っていたものも消去されます。そのためにデータベースの 2 倍の空き容量が必要です。古いバックアップは変わらないので、不要になったものは削除してください。
