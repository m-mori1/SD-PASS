import os
import sys

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
from models import Project


def main():
    app = create_app()
    with app.app_context():
        for project in Project.query.order_by(Project.code.asc()).all():
            departments = [dept.code for dept in (project.departments or [])]
            print(project.code, repr(project.name), departments, repr(project.release_date))


if __name__ == "__main__":
    main()
