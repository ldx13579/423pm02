from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_jwt_extended import JWTManager
from flask_migrate import Migrate
from flask_cors import CORS
from config import config

db = SQLAlchemy()
login_manager = LoginManager()
jwt = JWTManager()
migrate = Migrate()

def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    config[config_name].init_app(app)
    
    db.init_app(app)
    login_manager.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db)
    CORS(app)
    
    login_manager.login_view = 'auth.login'
    login_manager.login_message = '请先登录'
    
    from app.auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/api/auth')
    
    from app.services import services as services_blueprint
    app.register_blueprint(services_blueprint, url_prefix='/api/services')
    
    from app.users import users as users_blueprint
    app.register_blueprint(users_blueprint, url_prefix='/api/users')
    
    from app.workers import workers as workers_blueprint
    app.register_blueprint(workers_blueprint, url_prefix='/api/workers')
    
    from app.orders import orders as orders_blueprint
    app.register_blueprint(orders_blueprint, url_prefix='/api/orders')
    
    from app.payments import payments as payments_blueprint
    app.register_blueprint(payments_blueprint, url_prefix='/api/payments')
    
    from app.reviews import reviews as reviews_blueprint
    app.register_blueprint(reviews_blueprint, url_prefix='/api/reviews')
    
    from app.video_calls import video_calls as video_calls_blueprint
    app.register_blueprint(video_calls_blueprint, url_prefix='/api/video-calls')
    
    from app.packages import packages as packages_blueprint
    app.register_blueprint(packages_blueprint, url_prefix='/api/packages')
    
    from app.recurring import recurring as recurring_blueprint
    app.register_blueprint(recurring_blueprint, url_prefix='/api/recurring')
    
    return app

@login_manager.user_loader
def load_user(user_id):
    from app.models import User
    return User.query.get(int(user_id))
