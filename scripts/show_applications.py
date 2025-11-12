import os
import sys

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
from models import Application


def main():
    app = create_app()
    with app.app_context():
        for app_obj in Application.query.order_by(Application.request_id.asc()).all():
            print(
                app_obj.request_id,
                repr(app_obj.doc_name),
                repr(app_obj.app_type),
                repr(app_obj.next_approver),
                app_obj.project.code if app_obj.project else None,
            )


if __name__ == "__main__":
    main()
