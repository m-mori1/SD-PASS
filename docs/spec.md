# SD-PASS 承認プロセス 仕様書

## 1. 目的と技術構成
- **目的:** システム変更申請を一本化して部門承認のワークフローで処理し、プロジェクト横断で完了履歴を可視化する。
- **技術基盤:** `app.py:24` で初期化された Flask アプリ、SQLAlchemy + Flask-Migrate（`extensions.py`）、Azure Entra ID/MSAL OAuth（`auth/routes.py:37`、`auth/msal_client.py:1`）、SMTP ベース通知（`utils/mail.py:1`）。
- **ブループリント:** `app.py:52` で `applications`、`approvals`、`masters`、`completed`、`core`、`auth` を登録。各モジュールは `/applications` や `/approvals` などの名前空間でルーティングされる。

## 2. 役割と認証
- **主要ロール:** `applicant`（申請者）、`approver`（承認者）、`system_owner`（システム担当者）、`admin`（管理者）。`app.py:120` のセッションフックで `SystemOwner` 情報を参照しながら役割フラグを設定し、`utils/auth.py` が各エンドポイントへのアクセス制御を担う。
- **Azure 認証:** `/signin` で認証ページに誘導し、MSAL 経由で `/callback` でトークンを受け取る（`auth/routes.py:37`、`auth/routes.py:54`）。`/signout` はセッションをクリアし、必要ならテナントのログアウト URL へリダイレクトする（`auth/routes.py:107`）。
- **安全なリダイレクト:** ログイン前に `auth/routes.py:23` と `utils/auth.py:17` でリダイレクト先を検証し、外部誘導を防止する。

## 3. ドメインモデル
| エンティティ | 説明 | 主な属性 |
| --- | --- | --- |
| `Department` (`models/__init__.py:31`) | 外部部門マスタの GM/DM 情報をキャッシュし、ワークフローで使用する。 |
| `System` (`models/__init__.py:60`) | プロジェクトを分類する概念。説明や紐づけに活用。 |
| `SystemOwner` (`models/__init__.py:79`) | Entra ID に対する担当者名と `is_admin` フラグを保持し、プロジェクト編集権限や管理者的振る舞いを制御。 |
| `Project` (`models/__init__.py:100`) | 会計年度、開発区分、所属部門、オーナー/システムとの関係、および `Application` との紐づけ情報を持つ。 |
| `Application` (`models/__init__.py:155`) | 申請ステータス、次の承認者、現在レベル、添付ファイル情報などを持ち、プロジェクトへ所属。 |
| `ApplicationAudit` (`models/__init__.py:204`) | 申請に紐づく変更履歴。アクション、担当者、備考、タイムスタンプを保持。

## 4. 中核ワークフロー
### 4.1 申請の流れ
- 申請者は一覧/詳細/編集画面（`applications/routes.py:362`〜）と `/api/applications`（`applications/routes.py:700`）を操作し、プロジェクトコードの存在確認や `_validate_app_type`（`applications/routes.py:636`）で順序制御しつつ下書き保存を選択できる。
- ステータスは「下書き」「申請中」「承認待ち」「承認済み」「完了」「差戻し」「却下」で遷移。下書きから提出可能、編集時は添付追加、削除は下書き状態のみ許可（`applications/routes.py:917`）。
- ワークフローは開発区分別の申請種別配列（`utils/workflow.py:21`）と `build_workflow_entries`（`utils/workflow.py:45`）で GM/DM 承認者を準備し、外部部門マスタ（`DEPARTMENT_DB_URI`）の情報を参照。
- 添付ファイルは `UPLOAD_FOLDER/<request_id>` へ `secure_filename` とインデックス付き命名で保存し、削除時はフォルダごと削除する（`applications/routes.py:285`・`329`）。

### 4.2 承認処理
- 承認者は `/approvals/pending`（`approvals/routes.py:72`）で保留中の申請を確認し、役割ラベル付きワークフロープレビューと `/api/.../approve`/`reject`/`remand`（`approvals/routes.py:266`、`303`、`332`）で処理する。
- 承認で `Application` のステータス・監査ログ（`approvals/routes.py:375`）を更新し、自動スキップされる DM を飛ばしながら `next_approver` を進め、次の承認者へ通知（`utils/notifications.py:152`）。
- 却下・差戻しはいずれもコメント必須で申請者へ通知（`utils/notifications.py:193`、`211`）。
- 通知は外部部門マスタや `SystemOwner` からメールアドレスを解決し、`ThreadPoolExecutor` で非同期 SMTP 送信を行う（`utils/notifications.py:1`〜`119`）。

### 4.3 マスタデータとプロジェクト
- 管理者/システム担当者はマスタ UI + API で `Project`・`System`・`SystemOwner` を管理。部門データは外部の `regulus` マスタから取得し（`masters/routes.py:228`〜`258`）、必要に応じてローカル登録。
- プロジェクト CRUD API（`masters/routes.py:411`、`488`、`553`、`617`、`672`）では年度/区分/名称の妥当性チェック、`_generate_project_code`（`masters/routes.py:97`）でコード生成、部門の最低1件登録を強制。
- システム/オーナーの一覧/作成/更新/削除 API（`masters/routes.py:286`、`293`、`302`、`320`、`340`、`358`、`370`）は重複と紐づくプロジェクトの削除制約を考慮。
- プロジェクト詳細画面は申請履歴を表示し、提出・完了のタイムスタンプを算出して返す（`masters/routes.py:488`）。

### 4.4 補助的ビュー
- トップ（`/`）は保留中/下書き件数と、シーケンス完了済みプロジェクトの次ステップ候補を表示（`core/routes.py:6`）。
- `/knowledge` と `/system-specs`（後者は管理者/システム担当者限定）は静的な説明ページ（`core/routes.py:34`・`41`）。
- `/completed` は承認済み/完了の申請リストを監査用に公開（`completed/routes.py:9`）。

## 5. API と画面構成
- 申請画面:
  - `/applications/`（一覧）と `/applications/detail` はプロジェクト・オーナー情報を結合し、ステータス/プロジェクト/システム担当フィルターを前提 (`applications/routes.py:362`)。
  - `/applications/new`、`/applications/edit/<request_id>` はワークフロープレビュー、添付、監査ログを含むフォームを提供（`applications/routes.py:465`、`540`）。
- JSON API:
  - `/api/applications`（作成）、`/api/applications/<id>`（詳細）、`.../update`、`.../delete` で CRUD および添付/提出処理を担当（`applications/routes.py:568`、`700`、`831`、`917`）。
  - `/api/applications/workflow-preview` および `/api/applications/next-types/<project_code>` でクライアントに次承認者の候補を返す（`applications/routes.py:586`、`608`）。
  - `/attachments/<request_id>/<index>` で保存済みファイルをダウンロード（`applications/routes.py:628`）。
- 承認 API（`approvals/routes.py:266`、`303`、`332`）は `roles_required("approver", "admin", "system_owner")` で保護される。
- マスタ API は §4.3 で述べたとおり `/masters` にテンプレート連携されている。

## 6. 添付ファイルと保存
- 添付は `config.py:41`/`config.py:60` の `MAX_ATTACHMENTS`・`ATTACHMENT_ALLOWED_EXTENSIONS` で制限。 `_build_attachment_filename` で正規化し、申請IDごとに保存（`applications/routes.py:256`〜`285`）。
- `attachment` カラムは `stored|label` を改行で並べた文字列としてシリアル化され、ダウンロード時に復元。申請削除時にフォルダを丸ごと削除（`applications/routes.py:310`、`329`、`928`）。

## 7. 設定と外部依存
- **DB:** `SQLALCHEMY_DATABASE_URI` は `SystemDevelopment` をデフォルトとし、Flask-Migrate でマイグレーションを管理（`config.py:16`）。
- **部門マスタ:** `DEPARTMENT_DB_URI` を使って部門/承認者検索を行い、ワークフローや通知で共有（`config.py:48`）。
- **Azure:** `AZURE_TENANT_ID`、`AZURE_CLIENT_ID`、`AZURE_CLIENT_SECRET`、`AZURE_REDIRECT_URI` は MSAL ログイン必須（`config.py:21`、`auth/msal_client.py:7`）。
- **メール:** SMTP サーバー/ポート/TLS 情報は任意。未設定なら通知送信をスキップ（`config.py:52`、`utils/mail.py:1`）。
- **システム情報:** `SYSTEM_APPROVAL_DEPARTMENT_CODES` はシステム共通の承認部門を指定し（`config.py:34`）、`SYSTEM_NAME`/`SYSTEM_FULL_TITLE` が UI タイトルになる。
- **アップロード:** `UPLOAD_FOLDER` および `MAX_ATTACHMENTS`/`ATTACHMENT_ALLOWED_EXTENSIONS` でファイル保存を制御。

## 8. 運用留意点
- セッションはリクエストごとに `SystemOwner` を照会し、保留申請や部門マスタ照合で `is_approver` フラグを更新（`app.py:120`）。
- 通知は非同期スレッドで送信され、画面操作の応答性を維持（`utils/notifications.py:76`）。
- GM/DM が同一人物の場合、DM 承認を自動スキップして二重承認を防止（`utils/workflow.py:29`）。
- 下書きは提出まで編集可能。提出後は `current_level`/`current_dept_idx` で進捗を追跡し、順次次の承認者へルーティング。
