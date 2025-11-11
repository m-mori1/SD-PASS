from __future__ import annotations

import json
import os
import sys
from datetime import date

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
from extensions import db
from models import Application, Department, Project, SystemOwner

DEPT_CODE = "T001"
DEPT_NAME = "テスト第一部"
DEPT_GM = "テスト部門長"
DEPT_DM = "テスト科長"
OWNER_ENTRA_ID = "test-owner"
OWNER_NAME = "テスト担当者"
DEV_PROJECT_CODE = "UT-DEV-001"
MNT_PROJECT_CODE = "UT-MNT-001"
FISCAL_YEAR = "2026年12月期"
DEV_TYPE_DEV = "開発"
DEV_TYPE_MNT = "保守"


def remove_existing_projects(codes: list[str]) -> None:
    for code in codes:
        project = Project.query.filter_by(code=code).first()
        if project:
            Application.query.filter_by(project_id=project.id).delete()
            db.session.delete(project)
    db.session.flush()


def ensure_department() -> Department:
    dept = Department.query.filter_by(code=DEPT_CODE).first()
    if dept is None:
        dept = Department(code=DEPT_CODE, name=DEPT_NAME, org=DEPT_NAME, gm=DEPT_GM, dm=DEPT_DM)
        db.session.add(dept)
    else:
        dept.name = DEPT_NAME
        dept.org = DEPT_NAME
        dept.gm = DEPT_GM
        dept.dm = DEPT_DM
    return dept


def ensure_system_owner() -> SystemOwner:
    owner = SystemOwner.query.filter_by(entra_id=OWNER_ENTRA_ID).first()
    if owner is None:
        owner = SystemOwner(entra_id=OWNER_ENTRA_ID, name=OWNER_NAME)
        db.session.add(owner)
    else:
        owner.name = OWNER_NAME
    return owner


def ensure_project(code: str, dev_type: str, owner: SystemOwner, dept: Department) -> Project:
    project = Project.query.filter_by(code=code).first()
    if project is None:
        project = Project(
            code=code,
            fiscal_year=FISCAL_YEAR,
            dev_type=dev_type,
            name=f"{dev_type}テスト案件",
            description=f"{dev_type}のテスト用プロジェクト",
            owner=owner.name,
            created_on=date.today(),
            release_date=date(2026, 12, 31),
            system_owner=owner,
        )
        project.departments.append(dept)
        db.session.add(project)
    else:
        project.dev_type = dev_type
        project.system_owner = owner
        project.owner = owner.name
        if dept not in project.departments:
            project.departments.append(dept)
    return project


def create_application(client, project_code: str, app_type: str):
    payload = {
        "projectCode": project_code,
        "appType": app_type,
        "applicant": "テスト太郎",
        "requestDate": date.today().isoformat(),
        "description": f"{app_type} のテスト申請",
        "attachment": "",
    }
    return client.post("/applications/api/applications", json=payload)


def fetch_next_types(client, project_code: str):
    return client.get(f"/applications/api/applications/next-types/{project_code}")


def show_response(resp):
    try:
        payload = resp.get_json()
    except Exception:
        payload = resp.get_data(as_text=True)
    if isinstance(payload, dict):
        text = json.dumps(payload, ensure_ascii=False)
    else:
        text = str(payload)
    print(f"  -> {resp.status_code}: {text}")


def main():
    app = create_app()
    with app.app_context():
        remove_existing_projects([DEV_PROJECT_CODE, MNT_PROJECT_CODE])
        owner = ensure_system_owner()
        dept = ensure_department()
        dev_project = ensure_project(DEV_PROJECT_CODE, DEV_TYPE_DEV, owner, dept)
        mnt_project = ensure_project(MNT_PROJECT_CODE, DEV_TYPE_MNT, owner, dept)
        dev_code = dev_project.code
        mnt_code = mnt_project.code
        db.session.commit()

        client = app.test_client()
        with client.session_transaction() as sess:
            sess["user"] = {"name": "テスト太郎", "email": "test@example.com", "oid": "test-oid"}

        print("=== 開発プロジェクトの次の申請種別 ===")
        show_response(fetch_next_types(client, dev_code))

        print("1. 要件定義の申請（期待: 成功）")
        show_response(create_application(client, dev_code, "要件定義"))

        print("1-確認) 次に許可される種別")
        show_response(fetch_next_types(client, dev_code))

        print("2. （スキップ試行）開発・結合テストで申請（期待: 400エラー）")
        show_response(create_application(client, dev_code, "開発・結合テスト"))

        print("3. 正しい順序で基本設計を申請（期待: 成功）")
        show_response(create_application(client, dev_code, "基本設計"))

        print("3-確認) 次に許可される種別")
        show_response(fetch_next_types(client, dev_code))

        print("=== 保守プロジェクトの順序確認 ===")
        show_response(fetch_next_types(client, mnt_code))

        print("A. 計画・承認（期待: 成功）")
        show_response(create_application(client, mnt_code, "計画・承認"))

        print("B. 再度 計画・承認 を送信（期待: 400エラー）")
        show_response(create_application(client, mnt_code, "計画・承認"))

        print("C. 実施・報告（期待: 成功）")
        show_response(create_application(client, mnt_code, "実施・報告"))

        print("C-確認) 次に許可される種別")
        show_response(fetch_next_types(client, mnt_code))

        total_applications = Application.query.filter(Application.project_id.in_([dev_project.id, mnt_project.id])).count()
        print(f"登録済みテスト申請件数: {total_applications}")


if __name__ == "__main__":
    main()
