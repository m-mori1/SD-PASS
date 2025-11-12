from flask import Blueprint
bp = Blueprint("masters", __name__)
from . import routes
