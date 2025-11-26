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


# 承認ルート定義（申請者は含めず、承認ステップのみ）
_WORKFLOW_DEFINITION_RAW: Dict[str, List[Dict[str, Sequence[str]]]] = {
    "開発": [
        {"app_type": "要件定義", "roles": []},  # 申請者のみで完了
        {
            "app_type": "基本設計",
            "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"],
        },
        {"app_type": "開発・結合テスト", "roles": ["system_gm", "system_dm"]},
        {
            "app_type": "受入テスト",
            "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"],
        },
        {
            "app_type": "リリース",
            "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"],
        },
    ],
    "保守": [
        {
            "app_type": "計画・承認",
            "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"],
        },
        {
            "app_type": "実施・報告",
            "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"],
        },
    ],
    "内製": [
        {
            "app_type": "計画・承認",
            "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"],
        },
        {
            "app_type": "実施・報告",
            "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"],
        },
    ],
}

APP_TYPES_BY_DEVTYPE: Dict[str, List[str]] = {
    dev_type: [step["app_type"] for step in steps]
    for dev_type, steps in _WORKFLOW_DEFINITION_RAW.items()
}


def get_app_type_sequence(dev_type: str) -> Sequence[str]:
    sequence = APP_TYPES_BY_DEVTYPE.get(dev_type or "", [])
    if sequence:
        return sequence
    return APP_TYPES_BY_DEVTYPE.get("開発", [])


def get_workflow_roles(dev_type: str, app_type: str) -> Sequence[str]:
    for step in _WORKFLOW_DEFINITION_RAW.get(dev_type or "", []):
        if step["app_type"] == app_type:
            return step["roles"]
    return ()


def _parse_codes(codes: Optional[Iterable[str] | str]) -> List[str]:
    if not codes:
        return []
    if isinstance(codes, str):
        items = codes.split(",")
    else:
        items = codes
    return [item.strip() for item in items if item and item.strip()]


def _resolve_system_departments(codes: Optional[Iterable[str] | str]) -> List[Department]:
    parsed = _parse_codes(codes)
    query = Department.query
    if parsed:
        return list(query.filter(Department.code.in_(parsed)))
    # Fallback: name contains "システム"
    return list(query.filter(Department.name.ilike("%システム%")))


def _append_department_entries(
    entries: List[WorkflowEntry],
    departments: Sequence[Department],
    gm_role: Optional[str],
    dm_role: Optional[str],
) -> None:
    for dept in departments:
        gm_name = (dept.gm or dept.dm or "").strip()
        dm_name = (dept.dm or "").strip()
        same_actor = bool(gm_name and dm_name and gm_name == dm_name)
        if gm_role and gm_name:
            entries.append(
                WorkflowEntry(
                    role=gm_role,
                    name=gm_name,
                    department_code=dept.code,
                    department_name=dept.name,
                    auto_skip=False,
                )
            )
        if dm_role and dm_name:
            entries.append(
                WorkflowEntry(
                    role=dm_role,
                    name=dm_name,
                    department_code=dept.code,
                    department_name=dept.name,
                    auto_skip=same_actor,
                )
            )


def build_workflow_entries(
    project: Project,
    app_type: str,
    system_department_codes: Optional[Iterable[str] | str] = None,
) -> List[WorkflowEntry]:
    roles = get_workflow_roles(project.dev_type, app_type)
    if not roles:
        return []

    entries: List[WorkflowEntry] = []
    include_initiative_gm = "initiative_gm" in roles
    include_initiative_dm = "initiative_dm" in roles
    include_system_gm = "system_gm" in roles
    include_system_dm = "system_dm" in roles

    system_departments = _resolve_system_departments(system_department_codes)
    system_codes = {dept.code for dept in system_departments if dept.code}
    initiative_departments = [
        dept for dept in (project.departments or []) if dept.code not in system_codes
    ]

    if include_system_gm or include_system_dm:
        _append_department_entries(
            entries,
            system_departments,
            "system_gm" if include_system_gm else None,
            "system_dm" if include_system_dm else None,
        )

    if include_initiative_gm or include_initiative_dm:
        _append_department_entries(
            entries,
            initiative_departments,
            "initiative_gm" if include_initiative_gm else None,
            "initiative_dm" if include_initiative_dm else None,
        )

    return entries
