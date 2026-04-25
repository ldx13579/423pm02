from flask import Blueprint

recurring = Blueprint('recurring', __name__)

from app.recurring import routes
