from flask import render_template, session

from utils.auth import login_required

from . import bp


@bp.route('/')
@login_required
def home():
    user = session.get('user')
    return render_template('index.html', user=user)


@bp.route('/knowledge')
@login_required
def knowledge():
    user = session.get('user')
    return render_template('knowledge.html', user=user)

