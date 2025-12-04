from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence

from models import Department, Project

@dataclass
class WorkflowEntry:
    role: str
    name: str
    department_code: Optional[str] = None
    department_name: Optional[str] = None
    auto_skip: bool = False

APP_TYPES_BY_DEVTYPE: Dict[str, List[str]] = {
    # 開発案件の申請ステップ
    "開発": ["要件定義", "基本設計", "開発・結合テスト", "受入テスト", "リリース"],
    # 保守案件の申請ステップ
    "保守": ["計画・承認", "実施・報告"],
    # 内製案件の申請ステップ
    "内製": ["計画・承認", "実施・報告"],
}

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
    # 要件定義は申請者のみで完了（承認ステップなし）
    if app_type == "要件定義":
        return []

    entries: List[WorkflowEntry] = []

    departments = sorted(project.departments or [], key=lambda d: (d.code or ""))
    for dept in departments:
        dept_code = dept.code or ""
        dept_name = dept.name or ""
        gm = (dept.gm or "").strip()
        dm = (dept.dm or "").strip()

        if gm:
            entries.append(
                WorkflowEntry(
                    role="department_gm",
                    name=gm,
                    department_code=dept_code,
                    department_name=dept_name,
                )
            )
        if dm:
            entries.append(
                WorkflowEntry(
                    role="department_dm",
                    name=dm,
                    department_code=dept_code,
                    department_name=dept_name,
                    auto_skip=bool(gm and gm == dm),
                )
            )

    return entries
