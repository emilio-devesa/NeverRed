---
layout: page
title: 開発
lang: ja
ref: /desarrollo/
permalink: /ja/desarrollo/
eyebrow: ドキュメント
description: NeverRed のコード構成、テスト、リリースの手順。
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>標準ライブラリのバックエンド</h3>
    <p>サードパーティの依存なしの Python：HTTP サーバー、認証、SQLite、マーケット、テレメトリー。</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>素の JavaScript のフロントエンド</h3>
    <p>ネイティブの HTML、CSS、JavaScript。フレームワークもビルドもありません。純粋な会計ロジックは Node のテストと共有しています。</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>WAL、外部キー、マイグレーションを使う SQLite で永続化。データベースは自動で作成され、データはアップデート後も残ります。</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 件のテスト</h3>
    <p>バックエンド 617 件、フロントエンド 555 件、Windows のセルフテスト 55 件。<code>main</code> と開発ブランチへの push、およびプルリクエストで CI を実行します。</p>
  </article>
</div>

## 構成 {#estructura}

サードパーティの依存なし：バックエンドは Python の標準ライブラリ、フロントエンドは素の JS。

- `app.js`（組み立てと起動）+ `js/`（ES モジュール：`core`、`views`、`data`、`ui`、`i18n`）+ `lib/contabilidad.js`（テストと共有する純粋なロジック）
- `js/i18n/` — 翻訳（2.15.0 から）：キーはスペイン語の原文で、言語ごとに JSON の表（`en.json`、`de.json`…）があります。訳がないものはスペイン語で表示されます
- `index.html`、`styles.css`、`icon.svg`、PWA（`manifest.webmanifest`、`sw.js`）
- `backend/`：
  - `server.py` — HTTP サーバー（Handler、ルート表、セッション）と起動
  - `routes_auth.py`、`routes_twofactor.py`、`routes_admin.py`、`routes_data.py`、`routes_market.py`、`routes_telemetry.py` — アカウント、2段階認証、アカウントの管理、データ、マーケット、テレメトリーのルート
  - `ratelimit.py`、`auditlog.py`、`mail.py`、`mail_i18n.py` — 試行回数の制限、監査ログ、各ユーザーの言語でのアカウントメール
  - `config.py` — パス、ディレクトリ、そして **唯一のバージョン**（現在 `2.23.0`）
  - `schema.py` — SQLite 接続（WAL、外部キー）、スキーマ、マイグレーション
  - `auth.py` — パスワード（PBKDF2）とユーザー
  - `twofactor.py` — 2段階認証：TOTP コードとリカバリーコード（2.20.0 から）
  - `validation.py` — 帳簿データの検証と修復（フロントエンドと同じ規則）
  - `static.py` — 許可リスト、ETag/gzip/304、CSP
  - `money.py`、`integrity.py` — セント単位の正確な金額とデータの診断
  - `diagnose_data.py`、`migrate_data.py` — 確認とマイグレーションのユーティリティ
  - `market.py` — Alpha Vantage のプロキシとシンボルごとのキャッシュ
  - `telemetry.py`、`telemetry_forward.py`、`telemetry_common.py` — オプトインのテレメトリー（保存、署名付き送信、受信側との契約）。受信側（モニターとリレー）は [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor) ブランチで開発しています
  - `backup.py`、`seed_demo.py`、`tests/`
- `frontend/tests/` — ロジック、同期、テレメトリー、Service Worker、アクセシビリティの Node テスト
- `e2e/` — 実際の Chromium ブラウザでの通し確認（アプリには含まれません。CI が実行します）
- `packaging/macos/`（`.app` + ユニバーサル `.dmg`）、`packaging/linux/`（AppImage）、`packaging/windows/`（インストーラーと ZIP）、`packaging/update-common.sh`（共通の Ed25519 署名、検証、アップデート）
- `packaging/i18n/` — ランチャーとアップデート画面の 10 言語のテキスト（2.18.0 から）
- `Dockerfile`、`compose.yaml`、`Caddyfile`。CI とリリースのワークフローは `.github/workflows/`
- `docs/ops/` — テレメトリーとリリースの運用手順（秘密情報を除いた版）

## テスト {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # バックエンド
node --test frontend/tests/*.test.mjs                              # フロントエンド
python3 packaging/windows/selftest.py                              # Windows パッケージ
```

glob `*.test.mjs` が必要です：`node --test frontend/tests/` は Node ≥ 22 では失敗します。CI（`.github/workflows/ci.yml`）は Python 3.9、3.12、3.15 と Node 24 を使います。

## リリース {#releases}

`v*` タグごとに Release ワークフロー（全テストスイート、GHCR の Docker イメージ、`CHANGELOG.md` からのリリースノート）、macOS の DMG、Linux の AppImage、Windows が動きます：

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

ビルド時に `NEVERRED_BUILD_SINK` を指定しない限り、パッケージにはテレメトリーの送信先がありません。自分でプロジェクトをビルドしても、誰にも何も送られません。

公開後、アセットに署名し（`ssh-keygen -Y sign`、Ed25519）、その `.sig` を Release にアップロードします。署名がなければアプリはアップデートをインストールしません（安全側で失敗します）。手順の詳細はリポジトリの `docs/ops/releases.md` にあります。

コードは [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed) にあります。

## ライセンス {#licencia}

NeverRed は自由ソフトウェアです。[GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE) バージョン 3 またはそれ以降の条件で、使用、調査、変更、共有ができます。無保証です。ほかの作者による部分は [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md)（スペイン語）に記載しています。
