import os
import sys

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
from models import Department


def main():
    app = create_app()
    with app.app_context():
        rows = Department.query.order_by(Department.code.asc()).all()
        for dept in rows:
            print(
                dept.id,
                repr(dept.code),
                repr(dept.name),
                repr(dept.gm),
                repr(dept.dm),
            )


if __name__ == "__main__":
    main()
