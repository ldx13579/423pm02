from flask import Blueprint

video_calls = Blueprint('video_calls', __name__)

from app.video_calls import routes
