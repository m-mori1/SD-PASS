# DB設計書

## 1. 概要
- モデルは `models/__init__.py` で定義された SQLAlchemy ORM をベースにし、`TimestampMixin`（`created_at`/`updated_at`）を多くのテーブルで共有している。
- 申請ワークフローは `projects` → `applications` → `application_audit_events` の流れに沿い、`departments` / `systems` / `system_owners` で参照整合性を保ちながら進行する。
- 添付ファイルはファイルシステム（`UPLOAD_FOLDER/<request_id>`）に保存され、`applications.attachment` カラムに `stored|label` の改行区切りでメタデータを持たせる。

## 2. テーブル定義

### departments

| カラム | 論理名 | 型 | 制約 | 備考 |
| --- | --- | --- | --- | --- |
| `id` | 部門ID | Integer | PK |  |
| `code` | 部門コード | Unicode(20) | NOT NULL, UNIQUE | `project_departments` との紐付けキー |
| `name` | 部門名 | Unicode(120) | NOT NULL |  |
| `org` | 組織 | Unicode(120) | NULLABLE |  |
| `gm` | 部門長名 | Unicode(120) | NULLABLE | ワークフローで GM 承認者になる |
| `dm` | グループ長名 | Unicode(120) | NULLABLE | ワークフローで DM 承認者になる |
| `created_at` | 作成日時 | DateTime | NOT NULL | `TimestampMixin`  |
| `updated_at` | 更新日時 | DateTime | NOT NULL | `TimestampMixin`  |

#### インデックス
- `ix_departments_code`（UNIQUE）

#### 関係
- `project_departments.department_id` からリンク
- `utils/workflow` で GM/DM 情報を参照

### systems

| カラム | 論理名 | 型 | 制約 | 備考 |
| --- | --- | --- | --- | --- |
| `id` | システムID | Integer | PK |  |
| `name` | システム名 | Unicode(120) | NOT NULL, UNIQUE |  |
| `description` | 説明 | UnicodeText | NULLABLE |  |
| `created_at` | 作成日時 | DateTime | NOT NULL |  |
| `updated_at` | 更新日時 | DateTime | NOT NULL |  |

#### インデックス
- `ix_systems_name`（UNIQUE）

#### 関係
- `projects.system_id`（FK, `ON DELETE SET NULL`）

### system_owners

| カラム | 論理名 | 型 | 制約 | 備考 |
| --- | --- | --- | --- | --- |
| `id` | システム担当者ID | Integer | PK |  |
| `entra_id` | Entra ID | Unicode(120) | NOT NULL, UNIQUE | Azure Entra ID の小文字で比較される |
| `name` | 担当者名 | Unicode(120) | NOT NULL | セッションの `user.name` に設定 |
| `is_admin` | 管理者フラグ | Boolean | NOT NULL, DEFAULT False | 管理者権限のソース |
| `created_at` | 作成日時 | DateTime | NOT NULL |  |
| `updated_at` | 更新日時 | DateTime | NOT NULL |  |

#### インデックス
- `ix_system_owners_entra_id`（UNIQUE）

#### 関係
- `projects.system_owner_id`

### projects

| カラム | 論理名 | 型 | 制約 | 備考 |
| --- | --- | --- | --- | --- |
| `id` | プロジェクトID | Integer | PK |  |
| `code` | プロジェクトコード | Unicode(32) | NOT NULL, UNIQUE | `masters.routes` で生成 |
| `fiscal_year` | 会計年度 | Unicode(20) | NOT NULL |  |
| `dev_type` | 開発区分 | Unicode(20) | NOT NULL | `utils/workflow.APP_TYPES_BY_DEVTYPE` 参照 |
| `name` | プロジェクト名 | Unicode(255) | NOT NULL |  |
| `description` | 説明 | UnicodeText | NULLABLE |  |
| `owner` | オーナー名 | Unicode(120) | NULLABLE |  |
| `created_on` | 作成日 | Date | NOT NULL |  |
| `release_date` | リリース予定日 | Date | NULLABLE |  |
| `system_owner_id` | システム担当者ID | Integer | NULLABLE | FK (`system_owners.id`) |
| `system_id` | システムID | Integer | NULLABLE | FK (`systems.id`) |
| `created_at` | 作成日時 | DateTime | NOT NULL |  |
| `updated_at` | 更新日時 | DateTime | NOT NULL |  |

#### インデックス
- `ix_projects_code`（UNIQUE）、`ix_projects_system_owner_id`、`ix_projects_system_id`

#### 関係
- `applications.project_id`
- `project_departments.project_id`
- `system_owner_id`, `system_id` で `system_owners`/`systems` を参照

### project_departments

| カラム | 論理名 | 型 | 制約 | 備考 |
| --- | --- | --- | --- | --- |
| `project_id` | プロジェクトID | Integer | PK, FK (`projects.id`) |  |
| `department_id` | 部門ID | Integer | PK, FK (`departments.id`) |  |

### applications

| カラム | 論理名 | 型 | 制約 | 備考 |
| --- | --- | --- | --- | --- |
| `id` | 申請ID | Integer | PK |  |
| `request_id` | 申請コード | Unicode(32) | NOT NULL, UNIQUE | `AP-YYYYMMDD-XXX` 形式 |
| `doc_name` | 文書名 | Unicode(255) | NOT NULL | `project.name + app_type` |
| `applicant` | 申請者 | Unicode(120) | NOT NULL |  |
| `request_date` | 申請日 | Date | NOT NULL |  |
| `app_type` | 申請種別 | Unicode(120) | NOT NULL | `WorkflowEntry` 参照 |
| `status` | ステータス | Unicode(20) | NOT NULL | ステータス列 (`applications/routes.py` 参照) |
| `description` | 内容 | UnicodeText | NULLABLE |  |
| `attachment` | 添付ファイル情報 | Unicode(255) | NULLABLE | `stored|label` 改行 |
| `next_approver` | 次承認者 | Unicode(120) | NULLABLE | 通知先の名前 |
| `current_dept_idx` | 現在部門インデックス | Integer | NULLABLE | ワークフローの部門インデックス |
| `current_level` | 現在承認レベル | Integer | NULLABLE | ワークフローの承認レベル |
| `project_id` | プロジェクトID | Integer | NOT NULL | FK (`projects.id`) |
| `created_at` | 作成日時 | DateTime | NOT NULL |  |
| `updated_at` | 更新日時 | DateTime | NOT NULL |  |

#### インデックス
- `ix_applications_request_id`（UNIQUE）

#### 関係
- `application_audit_events.application_id`
- `notify_*` 系で `next_approver` を参照

### application_audit_events

| カラム | 論理名 | 型 | 制約 | 備考 |
| --- | --- | --- | --- | --- |
| `id` | 監査イベントID | Integer | PK |  |
| `application_id` | 申請ID | Integer | NOT NULL | FK (`applications.id`) |
| `timestamp` | タイムスタンプ | DateTime | NOT NULL | `datetime.utcnow` がデフォルト |
| `action` | 操作 | Unicode(120) | NOT NULL | 例: `申請`, `承認`, `差戻し` |
| `actor` | 担当者 | Unicode(120) | NULLABLE | `session["user"]` か明示的 |
| `note` | 備考 | Unicode(255) | NULLABLE | `dept_label|||role_label|||remark` |
## 3. ワークフロー上のキー制約
- `applications.status` の移行はコード側で制御され、`UNFINISHED_STATUSES / FINAL_STATUSES` (`applications/routes.py`) に従う。
- `applications.next_approver` は `Session` 上の `user` と照合し、`utils/workflow.build_workflow_entries` 結果で順次埋められる。
- `projects` の `dev_type` に基づく `APP_TYPES_BY_DEVTYPE` で `app_type` の順序制御し、`applications` では `_validate_app_type` で順番や重複・未完了確認を実施。

## 4. 運用メモ
- 添付は最大 `MAX_ATTACHMENTS` 件で、拡張子チェック後に `_build_attachment_filename` で `request_id` プレフィクス付きのファイル名を生成。`attachment` カラムにメタデータを保持し、削除時に `_remove_attachment_folder` でフォルダごと削除する。
- `system_owner` は `is_admin` フラグで UI 操作（`templates/system_owners.html` など）や `utils/auth.user_has_role` で権限付与に利用。
- `system_id`/`system_owner_id` は NULLABLE だが、`masters.routes` でフォーム送信時に必須チェックを入れて補完。
