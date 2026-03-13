# 監査法人向け設計書：SD-PASS 承認プロセス

## 1. 目的
本書は監査法人が SD-PASS の構成・アクセス制御・データフロー・運用上の留意点を把握するための概要を提供します。システムは申請・承認・マスタデータを一貫して管理する Web アプリケーションです。

## 2. 全体アーキテクチャ
- アプリケーションは `app.py` で Flask アプリを生成し、`applications`、`approvals`、`masters`、`completed`、`core`、`auth` の Blueprint を `/applications` などのパスで登録します。ビューと API を同一 Flask サーバーでホストし、テンプレートは `templates/` フォルダからレンダリングされます。
- ビジネスロジックは Blueprint ごとに分離され、フォーム表示／JSON API／ファイル送受信を提供しています。例えば申請一覧・詳細は `applications/routes.py`、承認操作は `approvals/routes.py`、マスタ CRUD は `masters/routes.py` が担当します（`docs/spec.md:24-26`）。
- データアクセスは SQLAlchemy + Flask-Migrate を用い、`models/__init__.py` で `Department`、`System`、`SystemOwner`、`Project`、`Application`、`ApplicationAudit` などのモデルを定義し、プロジェクト・申請・監査ログ・部門情報をリレーショナルに扱います。

## 3. 認証/認可
- 認証は Azure Entra ID と MSAL を利用し、`/auth/signin` から `auth/routes.py` を経由してトークンを受け取ります。`/auth/callback` でセッションにユーザー情報を格納し、必要に応じて `SystemOwner` テーブルや外部部門マスタでロールフラグ (`is_admin`、`is_system_owner`、`is_approver`) を更新します（`app.py:97-138`）。
- `utils/auth.py` の `roles_required` などで API へのアクセス制御を統一し、承認系 API は `approvals/routes.py:266` 以降で `approver`・`admin`・`system_owner` の権限を要求します。
- `app.py` の `before_request` フックで毎リクエストセッションに対し `SystemOwner` 照合・外部部門マスタ照合を行い、承認者フラグを動的に設定します。

## 4. データフローとワークフロー
- 申請者は `/applications/new` でプロジェクトを選択し、添付・説明・申請種類を入力。提出時に `_build_attachment_filename` でファイル名を正規化し `UPLOAD_FOLDER`（`config.py:56`）以下に保存したうえで、`Application` モデルの `attachment` カラムへ登録します。
- 状態遷移は「下書き」「申請中」「承認中」「承認済」「完了」「差戻し」「却下」で、`utils/workflow.py` が GM/DM 承認を生成・次承認者を計算し、`Application.next_approver` と `current_level` を進めます。
- 承認操作は `approvals/routes.py` で行い、承認/却下/差戻し時に `ApplicationAudit` にイベントを追加し、`Application.status` を更新しながら `utils/notifications.py` で承認者および申請者にメール通知します。
- マスタデータは `/masters` と API で管理し、`Project`・`System`・`SystemOwner` の CRUD を提供。プロジェクトでは年度・区分の妥当性 (`_generate_project_code`) や部門の必須登録を制約としてチェックします。

## 5. インフラと外部連携
- `config.py` の `SQLALCHEMY_DATABASE_URI`（`SystemDevelopment` DB）で申請データを永続化し、`DEPARTMENT_DB_URI`（`AccountManagement` DB）経由で外部部門マスタを参照します。部門情報は `regulus` DB から `DepartmentCD/DivmgrName/GrpmgrName` を取得し、GM/DM 承認者判定に利用します。
- SMTP 設定（`MAIL_SERVER`・`MAIL_PORT`・`MAIL_USE_TLS` など）を環境変数で制御し、未指定時は通知をスキップします。`utils/notifications.py` は `ThreadPoolExecutor` で非同期送信し、UI 応答性を維持します。

## 6. セキュリティと監査
- リダイレクト前には `auth/routes.py` と `utils/auth.py` でターゲットを検証し、悪意ある外部サイトへ誘導されないようにします。
- セッションは Flask の `SECRET_KEY` で署名され、CSRF は Blueprint 側のフォームで処理。ログイン後のアクセスルートはロール判定を通過した場合のみ表示/使用できます。
- 監査ログは `ApplicationAudit` に記録され、誰がいつどのアクション（承認・差戻し・却下・編集）を実行したかを `timestamp` と `action` カラムで保持します。
- 添付ファイルは最大5件程度で拡張子制限（PDF/DOCX/PPTX/画像/ZIP など）。ファイル操作は `applications/routes.py` で `secure_filename` を利用し、`request_id` フォルダ単位で削除可能です。

## 7. 運用/監査ポイント
- `/completed` から承認済・完了済申請を監査用に一覧可能で、提出日・完了日などを含むタイムスタンプを返します（`completed/routes.py:9`）。
- `logs/` ディレクトリや Flask の標準ロギングで操作履歴をトラブルシュートし、`utils/notifications.py` で送信結果を追跡できます。
- GM/DM が同一人物の場合には `utils/workflow.py` が DM 承認を省略し、二重承認を抑止します。運用上は承認レベル・コメント内容・通知結果を確認することが推奨されます。
