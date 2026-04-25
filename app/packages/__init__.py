from flask import Blueprint

packages = Blueprint('packages', __name__)

from app.packages import routes
