import os
import sys

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
from extensions import db
from models import Application, Department, Project

BAD_CHAR = '\ufffd'

def has_corruption(value):
    if not value:
        return False
    return BAD_CHAR in value or '???' in value

def clean_departments():
    removed = 0
    for dept in Department.query.all():
        if any(has_corruption(getattr(dept, field)) for field in ('code', 'name', 'org', 'gm', 'dm')):
            db.session.delete(dept)
            removed += 1
    return removed

def clean_projects():
    removed = 0
    for project in Project.query.all():
        if any(has_corruption(getattr(project, field)) for field in ('code', 'name', 'fiscal_year', 'dev_type', 'owner')):
            db.session.delete(project)
            removed += 1
    return removed

def clean_applications():
    removed = 0
    for application in Application.query.all():
        if any(has_corruption(getattr(application, field)) for field in ('request_id', 'doc_name', 'applicant', 'app_type', 'status', 'description', 'attachment', 'next_approver')):
            db.session.delete(application)
            removed += 1
    return removed

def main():
    app = create_app()
    with app.app_context():
        removed_departments = clean_departments()
        removed_projects = clean_projects()
        removed_applications = clean_applications()
        db.session.commit()
        print(f'Removed departments: {removed_departments}')
        print(f'Removed projects: {removed_projects}')
        print(f'Removed applications: {removed_applications}')

if __name__ == '__main__':
    main()
