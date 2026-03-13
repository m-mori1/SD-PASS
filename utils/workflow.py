from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence

from flask import current_app
from sqlalchemy import create_engine, text

from models import Department, Project


@dataclass
class WorkflowEntry:
    role: str
    name: str
    department_code: Optional[str] = None
    department_name: Optional[str] = None
    auto_skip: bool = False


APP_TYPES_BY_DEVTYPE: Dict[str, List[str]] = {
    # 開発
    "開発": ["要件定義", "基本設計", "開発・結合テスト", "受入テスト", "リリース"],
    # 保守
    "保守": ["計画・承認", "実施・報告"],
    # 内製
    "内製": ["計画・承認", "実施・報告"],
}

_external_department_engine = None
_external_department_uri = None


def get_app_type_sequence(dev_type: str) -> Sequence[str]:
    return APP_TYPES_BY_DEVTYPE.get(dev_type or "", [])


def get_workflow_roles(dev_type: str, app_type: str) -> Sequence[str]:
    for step in _WORKFLOW_DEFINITION_RAW.get(dev_type or "", []):
        if step.get("app_type") == app_type:
            return step.get("roles", [])
    return ()


def build_workflow_entries(
    project: Project,
    app_type: str,
    system_department_codes: Optional[Iterable[str] | str] = None,
) -> List[WorkflowEntry]:
    # 要件定義は別途ロジックで扱うためここでは空を返す
    if app_type == "要件定義":
        return []

    entries: List[WorkflowEntry] = []
    ext_map = _fetch_external_departments_map()

    def _append_entries(
        dept_code: str,
        role_prefix: str,
        dept_label: Optional[str] = None,
        allow_auto_skip: bool = True,
    ):
        ext = ext_map.get(dept_code, {})
        dept_name = dept_label or ext.get("name") or dept_code
        gm = (ext.get("gm") or "").strip()
        dm = (ext.get("dm") or "").strip()
        if gm:
            entries.append(
                WorkflowEntry(
                    role=f"{role_prefix}_gm",
                    name=gm,
                    department_code=dept_code,
                    department_name=dept_name,
                )
            )
        if dm:
            entries.append(
                WorkflowEntry(
                    role=f"{role_prefix}_dm",
                    name=dm,
                    department_code=dept_code,
                    department_name=dept_name,
                    auto_skip=bool(allow_auto_skip and gm and gm == dm),
                )
            )

    # システム部門（固定コード）を先に追加
    if system_department_codes:
        if isinstance(system_department_codes, str):
            codes = [c.strip() for c in system_department_codes.split(",") if c.strip()]
        else:
            codes = [c.strip() for c in system_department_codes if c]
        for code in codes:
            # GM=DM ならスキップ可に戻す
            _append_entries(code, role_prefix="system", allow_auto_skip=True)

    sys_code_set = set(codes) if system_department_codes else set()
    departments = sorted(project.departments or [], key=lambda d: (d.code or ""))
    for dept in departments:
        dept_code = dept.code or ""
        dept_name = dept.name or ""
        if sys_code_set and dept_code in sys_code_set:
            # 既にシステム部門として追加済みの場合は重複を避ける
            continue
        _append_entries(dept_code, role_prefix="department", dept_label=dept_name)

    return entries


def _get_department_engine():
    global _external_department_engine, _external_department_uri
    uri = current_app.config.get("DEPARTMENT_DB_URI")
    if not uri:
        return None
    if _external_department_engine is None or uri != _external_department_uri:
        _external_department_engine = create_engine(uri)
        _external_department_uri = uri
    return _external_department_engine


def _fetch_external_departments_map() -> Dict[str, Dict[str, str]]:
    """
    regulus の部門マスタを code -> {name, gm, dm} で取得する
    """
    engine = _get_department_engine()
    if engine is None:
        return {}
    query = text(
        """
        SELECT DepartmentCD, DepartmentName, DivmgrName, GrpmgrName
        FROM dbo.Department
        WHERE IsApprovalDept = 1
          AND DeleteDt IS NULL
        """
    )
    with engine.connect() as conn:
        rows = conn.execute(query).fetchall()
    return {
        (row.DepartmentCD or "").strip(): {
            "name": (row.DepartmentName or "").strip(),
            # GM: グループ長(GrpmgrName), DM: 部門長(DivmgrName)
            "gm": (row.GrpmgrName or "").strip(),
            "dm": (row.DivmgrName or "").strip(),
        }
        for row in rows
    }


_WORKFLOW_DEFINITION_RAW: Dict[str, List[Dict[str, object]]] = {
    # 必要に応じて後続で埋める定義。既存の呼び出しを壊さないため残しておく。
}
