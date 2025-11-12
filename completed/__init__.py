from flask import Blueprint
bp = Blueprint("completed", __name__)
from . import routes
