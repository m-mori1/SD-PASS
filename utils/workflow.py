from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence

from models import Department, Project


@dataclass
class WorkflowEntry:
    role: str
    name: str
    department_code: Optional[str] = None


_WORKFLOW_DEFINITION_RAW: Dict[str, List[Dict[str, Sequence[str]]]] = {
    "開発": [
        {"app_type": "要件定義", "roles": []},
        {"app_type": "基本設計", "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"]},
        {"app_type": "開発・結合テスト", "roles": ["system_gm", "system_dm"]},
        {"app_type": "受入テスト", "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"]},
        {"app_type": "リリース", "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"]},
    ],
    "保守": [
        {"app_type": "計画・承認", "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"]},
        {"app_type": "実施・報告", "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"]},
    ],
    "内製": [
        {"app_type": "計画・承認", "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"]},
        {"app_type": "実施・報告", "roles": ["initiative_gm", "initiative_dm", "system_gm", "system_dm"]},
    ],
}

APP_TYPES_BY_DEVTYPE: Dict[str, List[str]] = {
    dev_type: [step["app_type"] for step in steps]
    for dev_type, steps in _WORKFLOW_DEFINITION_RAW.items()
}


def get_app_type_sequence(dev_type: str) -> Sequence[str]:
    return APP_TYPES_BY_DEVTYPE.get(dev_type or "", [])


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
    # fallback: pick departments whose name contains "システム"
    return list(query.filter(Department.name.ilike("%システム%")))


def _expand_department_roles(
    departments: Sequence[Department],
    role: str,
) -> List[WorkflowEntry]:
    entries: List[WorkflowEntry] = []
    for dept in departments:
        gm = (dept.gm or "").strip()
        dm = (dept.dm or "").strip()
        if role.endswith("gm"):
            name = gm or dm
            if name:
                entries.append(WorkflowEntry(role=role, name=name, department_code=dept.code))
        elif role.endswith("dm"):
            if dm and dm != gm:
                entries.append(WorkflowEntry(role=role, name=dm, department_code=dept.code))
    return entries


def build_workflow_entries(
    project: Project,
    app_type: str,
    system_department_codes: Optional[Iterable[str] | str] = None,
) -> List[WorkflowEntry]:
    roles = get_workflow_roles(project.dev_type, app_type)
    if not roles:
        return []

    entries: List[WorkflowEntry] = []
    initiative_departments = project.departments or []
    system_departments = _resolve_system_departments(system_department_codes)

    for role in roles:
        if role.startswith("initiative"):
            entries.extend(_expand_department_roles(initiative_departments, role))
        elif role.startswith("system"):
            entries.extend(_expand_department_roles(system_departments, role))

    return entries
