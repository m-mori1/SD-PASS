from flask import Blueprint

bp = Blueprint("approvals", __name__)
from . import routes
