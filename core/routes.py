from flask import render_template, session

from models import Application
from utils.auth import login_required, roles_required

from . import bp


@bp.route('/')
@login_required
def home():
    user = session.get('user')
    pending_applications = (
        Application.query.filter(Application.status == "承認待ち").count()
    )
    draft_applications = Application.query.filter(Application.status == "下書き").count()
    stats = {
        "pending_applications": pending_applications,
        "draft_applications": draft_applications,
        "pending_approvals": pending_applications,
    }
    return render_template('index.html', user=user, stats=stats)


@bp.route('/knowledge')
@login_required
def knowledge():
    user = session.get('user')
    return render_template('knowledge.html', user=user)


@bp.route('/system-specs')
@login_required
@roles_required("admin", "system_owner")
def system_specs():
    user = session.get('user')
    return render_template('system_specs.html', user=user)

