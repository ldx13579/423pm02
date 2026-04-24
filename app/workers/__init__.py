from flask import Blueprint

workers = Blueprint('workers', __name__)

from app.workers import routes
