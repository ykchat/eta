# eta

バスの接近情報を表示する CLI（作成中）。

## 概要

- データ取得元: ODPT API、ODPT配布GTFS
- 保存先: `.cache/eta.sqlite3`

## 必要なもの

- Windows（Windows + WSL 2）
- [pixi](https://pixi.sh/)
- [ODPT開発者サイト](https://developer.odpt.org/)のアクセストークン（登録が必要）

## セットアップ

### 1. 環境を作成する

```powershell
pixi install
```

### 2. ODPTアクセストークンを設定する

環境変数 `ODPT_ACCESS_TOKEN` を優先し、未設定の場合は `.secrets/odpt.env` を読み込みます。

環境変数で設定する場合:

```powershell
$env:ODPT_ACCESS_TOKEN = Read-Host "ODPT access token" -MaskInput
```

`$env:` で設定した値は、そのターミナルを閉じると消えます。

環境ファイルで設定する場合:

次のファイルを作成します。

```text
.secrets/odpt.env
```

```dotenv
ODPT_ACCESS_TOKEN=<アクセストークン>
```

### 3. 取り込むGTFSを設定する

ODPT配布GTFSのうち、取り込むデータセットを次のファイルに登録します。
取り込むフィードを変えるときは、このファイルを編集します。

```text
.eta/odpt_gtfs.toml
```

```toml
[[feeds]]
operator = "KawasakiTsurumiRinkoBus"   # files/odpt/{operator}/{name}.zip
name = "allrinko"
```

各項目の意味（各値は[ODPT データカタログ](https://ckan.odpt.org/dataset)で確認）:

- `operator`: 事業者（URL の `files/odpt/{operator}/…` の部分）
- `name`: フィードの名前（`.zip` は付けない）

フィードごとに、`odpt_gtfs.{operator}.{name}` という取得元になります(例: `odpt_gtfs.KawasakiTsurumiRinkoBus.allrinko`)。
GTFS を使わない場合は、このファイルはなくてもかまいません。

## 最初の使い方

まず事業者と停留所・標柱を取り込みます。
ODPT API と、`.eta/odpt_gtfs.toml` に書いた GTFS の両方から取り込みます。

```powershell
pixi run eta sources update
```

取り込み後、事業者の一覧を確認できます。

```powershell
pixi run eta search operators
```

名称の一部で事業者を検索できます。

```powershell
pixi run eta search operators 臨港
```

名称の一部で停留所を検索します。

```powershell
pixi run eta search stations 川崎駅
```

検索結果の「名前」の列の値を指定して標柱を表示します。

```powershell
pixi run eta search poles 川崎鶴見臨港バス株式会社.川崎駅西口.1510
```

## コマンドリファレンス

### 取得元を一覧する

```powershell
pixi run eta sources list
```

取得元ごとに、取り込んだ事業者・停留所・標柱の数と、
`eta sources update` で最後に取り込んだ日時を表示します。
まだ取り込んでいない場合は、件数が0、日時が `-` になります。

### 取得元を取り込む

```powershell
pixi run eta sources update
pixi run eta sources update <取得元>
pixi run eta sources update <取得元> --operator <事業者の名前>
```

事業者と停留所・標柱を、取得元ごとにまとめて取り込みます。
取得元を指定しない場合は、すべての取得元のデータを取り込みます。
取得元を指定すると、その取得元のデータだけを取り込みます（ほかの取得元のデータは残ります）。
取得元には、`eta sources list` の「取得元」の列の値を指定します。

`--operator` を指定すると、その事業者の停留所・標柱だけを取り込みます（ほかの事業者のデータは残ります）。
`--operator` は、取得元と一緒に指定します。現在は `odpt_json` だけに対応しています。
`--operator` には、`eta search operators --source odpt_json` の「名前」の列の値を指定します。

### 事業者を検索する

```powershell
pixi run eta search operators
pixi run eta search operators <検索文字列>
pixi run eta search operators <検索文字列> --source <取得元>
```

検索対象は、事業者の日本語・英語表記です（大文字・小文字は区別しません）。
`--source` を指定すると、その取得元の事業者を検索します。現在は `odpt_json` だけに対応しています。

### 停留所を検索する

```powershell
pixi run eta search stations
pixi run eta search stations <検索文字列>
```

検索対象は、停留所の日本語・読み仮名・英語表記です（大文字・小文字は区別しません）。
結果には、停留所ごとの標柱数も表示します。

### 停留所の標柱を表示する

```powershell
pixi run eta search poles <停留所の名前>
```

`eta search stations` の「名前」の列の値を指定します。
のりばの番号の順に表示します。

## データ取得元

| ID | 説明 | 設定 |
| --- | --- | --- |
| `odpt_json` | ODPT APIから取得 | アクセストークンが必要 |
| `odpt_gtfs.{operator}.{name}` | 登録したGTFSから取得 | `.eta/odpt_gtfs.toml`とアクセストークンが必要 |

## データの保存

取り込んだデータは `.cache/eta.sqlite3` に保存されます。
ファイルを削除すると、再取り込みが必要です。

```powershell
Remove-Item .cache/eta.sqlite3
pixi run eta sources update
```

## Bitwarden Secrets Managerを使う

ODPTアクセストークンをBitwarden Secrets Managerで管理する場合:

1. Bitwarden Secrets Manager のプロジェクトに、シークレット `ODPT_ACCESS_TOKEN` を登録する
2. [bws](https://bitwarden.com/help/secrets-manager-cli/)をインストールする
3. マシンアカウントのアクセストークンとプロジェクトIDを環境変数に設定する
4. `eta-bws` タスクを使用する

```powershell
$env:BWS_ACCESS_TOKEN = Read-Host "BWS access token" -MaskInput
$env:BWS_PROJECT_ID = "<プロジェクトID>"
pixi run eta-bws sources update
```

`$env:` で設定した値は、ターミナルを閉じると消えます。
今後も使う場合は、ユーザー環境変数に設定します。

```powershell
$token = Read-Host "BWS access token" -MaskInput
[Environment]::SetEnvironmentVariable("BWS_ACCESS_TOKEN", $token, "User")
Remove-Variable token
[Environment]::SetEnvironmentVariable("BWS_PROJECT_ID", "<プロジェクトID>", "User")
```

`pixi run eta-bws <コマンド>` を使う場合、通常の `pixi run eta <コマンド>` を置き換えます。
取得元につながないコマンド（`sources list` と、`--source` を指定しない `search`）は、どちらで実行しても構いません。

## 開発

```powershell
pixi run -e dev typecheck   # Pyright strict
pixi run -e dev test        # pytest
```

CIではWindows上で型チェックとテストを実行します。
Pull Request ごとにチェックされ、失敗するとマージできません。

### WSLでの開発

1. Ubuntu へ git gh pixi をインストール

   ```bash
   sudo apt install -y git gh unzip
   curl -fsSL https://pixi.sh/install.sh | sh
   ```

2. Ubuntu で GitHub にログイン、git 認証に gh を設定

   ```bash
   gh auth login
   gh auth setup-git
   ```

3. Ubuntu へクローン

   ```bash
   git clone https://github.com/ykchat/eta.git ~/src/eta
   cd ~/src/eta
   pixi install -e dev
   ```

4. Ubuntu で VS Code を起動 (WSL 拡張機能のインストールが前提)

   ```bash
   code .
   ```

5. Ubuntu へ VS Code の各種拡張機能(Python, Pylanceなど)をインストール

6. Ubuntu へ bws をインストール 

   ```bash
   curl https://bws.bitwarden.com/install | sh
   ```

7. Windows で WSLENV を設定

   ```powershell
   [Environment]::SetEnvironmentVariable("WSLENV", "BWS_ACCESS_TOKEN/u:BWS_PROJECT_ID/u", "User")
   ```

8. Ubuntu を再起動、Ubuntu へログイン

   ```powershell
   wsl --shutdown
   wsl
   ```

## データ利用について

事業者などのデータは公共交通オープンデータセンターから取得しています。
利用時は、各データに設定されたライセンス（公共交通オープンデータ基本ライセンスなど）に従ってください。
