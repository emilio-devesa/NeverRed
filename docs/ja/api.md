---
layout: page
title: API
lang: ja
ref: /api/
permalink: /ja/api/
eyebrow: ドキュメント
description: HTTP エンドポイント、セッションによる認証、マーケット、テレメトリー、レスポンスコード。
---

セッションは `HttpOnly` の cookie に保持されます。スクリプト用に `Authorization: Bearer` も受け付けます。CORS は同一オリジンに限定されます。2.17.0 からは、HTTPS での cookie の名前は `__Host-nr_session` です。デスクトップ版は、`Host` が `127.0.0.1`、`localhost`、`::1` のいずれでもない場合に `421` を返します。2.18.0 からは、アプリが `X-NeverRed-User` で、手元にあるデータのアカウントの `id` を送ります。セッションが別のアカウントのものなら `401` を返します。このヘッダーは任意です。

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>認証とアカウント</h3>
    <p>登録、ログイン、パスワードの再設定、デモ、アカウントの削除。</p>
    <span aria-hidden="true">エンドポイントを見る →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>セッション</h3>
    <p>自分のセッションの確認と、ほかのセッションを終了するためのローテーション。</p>
    <span aria-hidden="true">エンドポイントを見る →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>管理</h3>
    <p>インストール内のアカウント：一覧、役割、パスワード、2段階認証。</p>
    <span aria-hidden="true">エンドポイントを見る →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>帳簿</h3>
    <p>勘定、仕訳、予算、定期仕訳の読み込みと保存。</p>
    <span aria-hidden="true">エンドポイントを見る →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>マーケット</h3>
    <p>Alpha Vantage のキー、ティッカー、独自の並び順、履歴。</p>
    <span aria-hidden="true">エンドポイントを見る →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>システムとテレメトリー</h3>
    <p>サービスの状態、タブの信号、テレメトリーへの同意。</p>
    <span aria-hidden="true">エンドポイントを見る →</span>
  </a>
</div>

## 認証とアカウント {#autenticacion}

| メソッド | パス | 説明 |
|---|---|---|
| POST | `/api/register` | `{name, email, password}`（2.15.0 から任意の `lang` も）→ `201 {token, user}`（既に存在すれば 409）。`NEVERRED_VERIFY_EMAIL=1` では `{email, lang}` だけが使われ、応答は常に `202 {pending: true}` でセッションなし：リンクはメールで届きます |
| POST | `/api/verify` | 確認リンクの `{token}` → `200 {pending: true, email}`。何も変更しません。`{token, name, password, terms}`（任意の `lang` も）を送ると、そのデータでアカウントを作成 → `200 {token, user}` でセッションを開始。`terms` は `/api/health` のバージョンです。リンクが無効なら `code: "link"`、利用条件がなければ `code: "terms"` 付きの 400 |
| POST | `/api/terms` | `{version}` で現行の利用条件に同意。`user.terms_required` にそのバージョンが入っているときに求められます（現行でなくなっていれば 409） |
| POST | `/api/login` | `{email, password}` → `200 {token, user}`（失敗時は 401、制限時は 429。2.16.0 より前の未確認アカウントなら `code: "unverified"` 付きの 403 で、リンクを再送します）。2段階認証（2.20.0）が有効なら、`code: "second_factor"` と 5 分間有効な `ticket` 付きの `401` で、コードの入力が必要です。2.23.0 からは、アカウントが停止されていると `code: "suspended"` 付きの `403`。サーバーがメールを送れる場合、ログインすると `nr_device` クッキーが設定されます。これを保存しないプログラムは毎回新しいブラウザとみなされ、アカウントに通知が届きます（1 日最大 5 通） |
| POST | `/api/login/code` | `{ticket, code}`（2.20.0）→ `200 {token, user}`。`code` は認証アプリのコードかリカバリーコードで、後者なら `recovery_left` が残りの数を示します。許可の期限が切れていれば `code: "ticket"` 付きの `403` |
| POST | `/api/logout` | 現在のセッションを終了 |
| POST | `/api/password` | `{current, new, code}` でパスワードを変更し、ほかのセッションを終了。2.23.0 からは、未使用の再設定リンクも無効になります |
| POST | `/api/email` | `{current, code, email}` でアカウントのメールアドレスを変更（2.23.0）。サーバーがメールを送れる場合は `202 {ticket}`：まだ何も変わらず、新しいアドレスに 6 桁のコードが届きます（1 日 5 回を超えると `429`）。送れない場合は `200 {user}`（ほかのアカウントのものなら `409`） |
| POST | `/api/email/confirm` | `{ticket, code}` で変更を完了 → `200 {user}`。コードが違うと `code: "mail_code"`、1 時間を過ぎると `code: "ticket"` 付きの `403` |
| GET | `/api/second-factor` | 2段階認証の状態（2.20.0）→ `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}`、すでに有効なら `code` も → `200 {secret, ticket}`：アプリ用の新しい鍵。次の手順までは何も変わりません |
| POST | `/api/second-factor/enable` | `{ticket, code}`：アプリのコードで有効にするか、鍵を取り替える → `200 {user, recovery_codes}`。ほかのセッションを終了します |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`：新しいコード 10 個。以前のものは使えなくなります |
| POST | `/api/second-factor/disable` | `{current, code}` で解除（公開サーバーでは 403） |
| POST | `/api/second-factor/later` | ログイン時の案内を止める |
| POST | `/api/reset-request` | `{email}` に再設定リンク（1 時間）を送信。未確認のアカウントには作成用のリンクを送信 |
| POST | `/api/reset-confirm` | `{token, new}` で再設定を完了 |
| POST | `/api/demo` | 登録なしで自分専用の一時的なデモ（`user.demo: true`）を作成し、セッションを開始。4 時間後に削除されます。同時に多すぎる場合は `503`。`{lang}`（任意、2.18.0）はデータの言語です |
| DELETE | `/api/account` | `{current, code}`：ユーザーとそのすべてのデータを削除（内部のイベントログにも痕跡を残しません）。唯一の管理者で、ほかにアカウントがある場合は `409`（2.22.0） |
| GET | `/api/me` | 現在のユーザー + `last_export`（最後の手動バックアップ）。`user.remember`（2.17.0）は「次回もログイン状態を保持」なしでログインした場合に `false`。`user.tour`（2.21.0）はガイド「はじめに」のステップ：`0` は未開始、`-1` は完了または途中で終了。`user.admin`（2.22.0）は管理者のアカウントで `true`、それ以外では含まれません |
| PUT | `/api/me` | `{name}` でアカウント名を変更（1〜40 文字）。`{lang}`（2.15.0）でインターフェースとメールの言語：`es`、`gl`、`en`、`pt`、`de`、`fr`、`it`、`ja`、`zh`、`ru`（それ以外は 400）。`{tour}`（2.21.0）でガイドのステップ（-1〜99 の整数） |

`code` は、アカウントが2段階認証（2.20.0）を使っている場合にだけ必要です。認証アプリのコードかリカバリーコードで、1 回だけ使えます。ない場合や正しくない場合は `code: "second_factor"` 付きの `403`（失敗が多すぎると `429`）、パスワードが違う場合は `code` なしの `403` を返します。公開サーバーでは、有効にするまでほとんどの操作が `code: "second_factor_required"` 付きの `403` になります。

## セッション {#sesiones}

| メソッド | パス | 説明 |
|---|---|---|
| GET | `/api/sessions` | 自分のセッション。`device`（2.18.0）はブラウザとシステム（例：`Firefox · Windows`）。不明なら `""` |
| POST | `/api/sessions/rotate` | ほかのセッションを終了 |

## 管理 {#administracion}

2.22.0 から。管理者のアカウント専用で、それ以外には `403` と `code: "admin"` を返します。`current` と `code` は管理者自身のものです。

| メソッド | パス | 説明 |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | インストール内のアカウントを古い順に 20 件ずつ → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`。`next` は次のページの `after`、または `null`。`book_max` は容量の上限（`0` = なし）。デモと未確認の登録は含まれません。`suspended`（2.23.0）は停止された日時（`0` = 停止していない） |
| POST | `/api/admin/accounts` | `{q, after}`（2.23.0）：同じ内容で、名前かメールアドレスに `q` を含むものだけ |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` で役割を付与（`true`）または解除（`false`）。最初のアカウントまたは唯一の管理者の場合は `409` |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` でパスワードを選ぶための 1 回限りのリンクを作成 → メールで送信した場合は `200 {sent: true}`（失敗した場合は `502`）、サーバーにメールがない場合は `200 {link, expires_at}` |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` でそのアカウントの2段階認証を解除（使っていない場合は `409`） |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}`（2.23.0）でアカウントを停止（`true`）、または停止を解除（`false`）。管理者なら `409` |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}`（2.23.0）でアカウントとそのすべてのデータを削除。管理者なら `409` |

## 帳簿 {#contabilidad}

| メソッド | パス | 説明 |
|---|---|---|
| GET | `/api/data` | ユーザーの帳簿。金額は 10 進数で、`ETag` 付き。保存データが壊れている場合は `code: "data_unreadable"` 付きの `500`。2.17.0 からは `{data, etag}` を返します（受け付ける場合は圧縮）。`If-None-Match` が一致すれば `304`。圧縮するプロキシはヘッダーを変えるので、本文の `etag` を使ってください |
| PUT | `/api/data` | `{accounts, entries, seq, currency, budgets, recurring}` をすべて保存するか、何も保存しないか（どこかが無効なら 400）。`If-Match` 付きで、別のデバイスが先に保存していれば 409（2.16.1 からはデータを削除していた場合も）。`NEVERRED_USER_MAX_BYTES` を超えて帳簿が大きくなる場合は `code: "quota"` 付きの `413` |
| DELETE | `/api/data` | `{current, code}`：パスワードを使って帳簿データと履歴を削除。復元できる「すべて削除する前」のバージョンが 1 件残ります（パスワードが違えば 403） |
| GET | `/api/data/snapshots` | バージョン履歴：日付、理由、サイズ |
| POST | `/api/data/snapshots` | `{reason: "import"}` でインポート前にコピーを保存。2.16.1 からは `{reason: "conflict"}` で競合の解決前にも保存。`data`（2.17.0）を付けると、サーバーのデータの代わりにそのデータを保存。本文を読み取れない場合や 10 MB を超える場合は `400`（2.23.0） |
| POST | `/api/data/snapshots/<id>/restore` | `{code}`：そのバージョンを復元。`If-Match` が必要で、先に現在のものを保存します |
| GET | `/api/data/snapshots/<id>/download` | そのバージョンを JSON でダウンロード |
| GET | `/api/diagnose` | データの診断（読み取り専用） |
| POST | `/api/export-log` | 手動エクスポートを記録（バックアップのリマインダー用） |

金額は数字と小数点で書き、小数点以下は 2 桁まで、上限は `9999999999999.99` です。指数表記（`1e3`）、桁区切り、それより大きい金額は 400 になります。

2.23.0 からは、サーバーがほかの大きな帳簿の処理で混み合っていると `Retry-After` 付きの `503` を返します。その秒数が過ぎてから再送してください。

## マーケット {#mercado}

| メソッド | パス | 説明 |
|---|---|---|
| GET | `/api/market/status` | 自分のキーの有無 + ティッカーの数 + 1 日の残りクォータ |
| POST | `/api/market/key` | `{key}` で個人の Alpha Vantage キーを保存（サーバーにのみ保存されます） |
| DELETE | `/api/market/key` | Alpha Vantage キーを削除 |
| GET | `/api/market/tickers` | あなたのティッカーと最新の終値・トレンド（キャッシュから。クォータを消費しません） |
| POST | `/api/market/tickers` | `{symbol}` でティッカーを追加（検証して系列をダウンロード。Alpha Vantage が応答しなければ 429「応答なし」で、クォータは消費しません） |
| PUT | `/api/market/order` | `{order}` でティッカーの独自の並び順を保存（あなたのシンボルのリスト） |
| DELETE | `/api/market/tickers?symbol=X` | ティッカーを削除 |
| GET | `/api/market/history?symbol=X` | 日次の終値系列（約 100 営業日。未調整で、調整済みはプレミアム）+ 最小/最大/変化 + 配当/分割（`&refresh=1` でダウンロードを強制） |

## システムとテレメトリー {#sistema}

| メソッド | パス | 説明 |
|---|---|---|
| POST | `/api/ping` | `{tab}` 自動停止のためのタブの信号（認証不要）。2.16.1 からは `hidden` と `closing`（任意）も：タブが隠れているとき、または閉じられるときに `true`。応答の `quit_when_idle`（2.17.0）が `false` なら、以後の信号は不要 |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`。空きが 500 MB 未満だと `disk` は `"low"` になり、公開サービスでは `ok: false` 付きの `503` を返します。`NEVERRED_BACKUP_DIR` があるとき、`backup`（2.17.0）は最後のコピーの結果を示します：`ok`、`failed`、`pending`。2.18.0 からは、`mail` がメールを送信できるかどうか、デスクトップアプリでは `updates` が起動時にアップデートを確認するかどうかを示します。2.23.0 からは、デスクトップアプリでも `backup` が出ます（自動バックアップがオフなら `off`）。設定を変えられるときは `copies: true` も出ます |
| POST | `/api/telemetry` | 機能の利用を記録（同意がなければ 403。カタログ外の、または `modo_*`、`so_*`、`libro_*`、`cuenta_activa_dia` のようなサーバー専用のイベントは 400。2.17.0 からは、1 アカウントにつき 1 日 2000 件を超えると 429） |
| GET | `/api/telemetry-consent` | テレメトリー設定の状態 |
| PUT | `/api/telemetry-consent` | `{enabled}` でオン/オフ。オフにするとサーバーに保存されたものは削除されますが、すでに送ったものは削除されません |
| GET | `/api/telemetry-summary` | このサーバーに保存された過去 30 日間の自分のイベント → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | 受信側への送信の状態：送信先の有無、最後に成功した送信、失敗、次の試行 |
| POST | `/api/telemetry-forward` | 保留中のものを今すぐ送信 → `200 {configured, pending, sent}`（デモでは 403。1 分以内に送信済みなら 429） |
| PUT | `/api/updates` | `{enabled}`（2.18.0）：デスクトップアプリが起動時にアップデートを確認するかどうか。インストール全体に適用されます。デスクトップアプリ以外では `404`。2.23.0 からは管理者のみ（それ以外は `code: "admin"` 付きの `403`） |
| GET | `/api/backups` | デスクトップアプリの自動バックアップ（2.23.0）。管理者のみ → `200 {enabled, folder, path, last, problem}`：選んだフォルダー（`""` = データのフォルダー）、保存先、最後のバックアップの日時（`0` = なし）、問題（`""`、フォルダーが見つからなければ `missing`、または `failed`）。デスクトップアプリ以外や `NEVERRED_BACKUP_DIR` があるときは `404` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` で設定を保存し、同じ内容を返します。先に必要なバックアップを作り、できなければ `code: "folder"` 付きの `400` で何も変わりません |
