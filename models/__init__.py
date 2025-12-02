from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from extensions import db


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )


project_departments = db.Table(
    "project_departments",
    db.Column("project_id", db.Integer, db.ForeignKey("projects.id"), primary_key=True),
    db.Column(
        "department_id",
        db.Integer,
        db.ForeignKey("departments.id"),
        primary_key=True,
    ),
)


class Department(db.Model, TimestampMixin):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.Unicode(20), unique=True, nullable=False, index=True)
    name = db.Column(db.Unicode(120), nullable=False)
    org = db.Column(db.Unicode(120))
    gm = db.Column(db.Unicode(120))
    dm = db.Column(db.Unicode(120))

    projects = db.relationship(
        "Project",
        secondary=project_departments,
        back_populates="departments",
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "org": self.org,
            "gm": self.gm,
            "dm": self.dm,
            "createdAt": self.created_at.isoformat(),
            "updatedAt": self.updated_at.isoformat(),
        }


class System(db.Model, TimestampMixin):
    __tablename__ = "systems"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.Unicode(120), unique=True, nullable=False, index=True)
    description = db.Column(db.UnicodeText)

    projects = db.relationship("Project", back_populates="system")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "createdAt": self.created_at.isoformat(),
            "updatedAt": self.updated_at.isoformat(),
        }


class SystemOwner(db.Model, TimestampMixin):
    __tablename__ = "system_owners"

    id = db.Column(db.Integer, primary_key=True)
    entra_id = db.Column(db.Unicode(120), unique=True, nullable=False, index=True)
    name = db.Column(db.Unicode(120), nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)

    projects = db.relationship("Project", back_populates="system_owner")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "entraId": self.entra_id,
            "name": self.name,
             "isAdmin": bool(self.is_admin),
            "createdAt": self.created_at.isoformat(),
            "updatedAt": self.updated_at.isoformat(),
        }


class Project(db.Model, TimestampMixin):
    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.Unicode(32), unique=True, nullable=False, index=True)
    fiscal_year = db.Column(db.Unicode(20), nullable=False)
    dev_type = db.Column(db.Unicode(20), nullable=False)
    name = db.Column(db.Unicode(255), nullable=False)
    description = db.Column(db.UnicodeText)
    owner = db.Column(db.Unicode(120))
    created_on = db.Column(db.Date, default=date.today, nullable=False)
    release_date = db.Column(db.Date)
    system_owner_id = db.Column(db.Integer, db.ForeignKey("system_owners.id"))
    system_id = db.Column(db.Integer, db.ForeignKey("systems.id"))

    departments = db.relationship(
        "Department",
        secondary=project_departments,
        back_populates="projects",
    )

    applications = db.relationship(
        "Application",
        back_populates="project",
        cascade="all, delete-orphan",
    )

    system_owner = db.relationship("SystemOwner", back_populates="projects")
    system = db.relationship("System", back_populates="projects")

    def to_dict(self, with_departments: bool = True) -> dict:
        data = {
            "id": self.id,
            "code": self.code,
            "fiscalYear": self.fiscal_year,
            "devType": self.dev_type,
            "name": self.name,
            "description": self.description,
            "owner": self.owner,
            "createdOn": self.created_on.isoformat() if self.created_on else None,
            "releaseDate": self.release_date.isoformat() if self.release_date else None,
            "createdAt": self.created_at.isoformat(),
            "updatedAt": self.updated_at.isoformat(),
            "systemOwnerId": self.system_owner_id,
            "systemOwner": self.system_owner.to_dict() if self.system_owner else None,
            "systemId": self.system_id,
            "system": self.system.to_dict() if self.system else None,
        }
        if with_departments:
            departments: List[Department] = self.departments or []
            data["departments"] = [dept.to_dict() for dept in departments]
            data["departmentCodes"] = [dept.code for dept in departments]
        return data


class Application(db.Model, TimestampMixin):
    __tablename__ = "applications"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Unicode(32), unique=True, nullable=False, index=True)
    doc_name = db.Column(db.Unicode(255), nullable=False)
    applicant = db.Column(db.Unicode(120), nullable=False)
    request_date = db.Column(db.Date, nullable=False)
    app_type = db.Column(db.Unicode(120), nullable=False)
    status = db.Column(db.Unicode(20), nullable=False, default="承認待ち")
    description = db.Column(db.UnicodeText)
    attachment = db.Column(db.Unicode(255))
    next_approver = db.Column(db.Unicode(120))
    current_dept_idx = db.Column(db.Integer)
    current_level = db.Column(db.Integer)

    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False)
    project = db.relationship("Project", back_populates="applications")

    audit_events = db.relationship(
        "ApplicationAudit",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationAudit.timestamp",
    )

    def to_dict(self, with_audit: bool = False) -> dict:
        data = {
            "id": self.id,
            "requestId": self.request_id,
            "docName": self.doc_name,
            "applicant": self.applicant,
            "requestDate": self.request_date.isoformat() if self.request_date else None,
            "appType": self.app_type,
            "status": self.status,
            "description": self.description,
            "attachment": self.attachment,
            "nextApprover": self.next_approver,
            "currentDeptIdx": self.current_dept_idx,
            "currentLevel": self.current_level,
            "projectCode": self.project.code if self.project else None,
            "createdAt": self.created_at.isoformat(),
            "updatedAt": self.updated_at.isoformat(),
        }
        if with_audit:
            data["auditLog"] = [event.to_dict() for event in self.audit_events]
        return data


class ApplicationAudit(db.Model):
    __tablename__ = "application_audit_events"

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey("applications.id"), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    action = db.Column(db.Unicode(120), nullable=False)
    actor = db.Column(db.Unicode(120))
    note = db.Column(db.Unicode(255))

    application = db.relationship("Application", back_populates="audit_events")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "action": self.action,
            "actor": self.actor,
            "note": self.note,
        }
