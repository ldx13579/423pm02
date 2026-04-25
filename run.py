import os
from app import create_app, db
from app.models import User, WorkerProfile, ServiceType, ServiceArea, Order, Bid, ServiceTracking, Payment, Settlement
from flask_migrate import Migrate

app = create_app(os.getenv('FLASK_ENV') or 'default')
migrate = Migrate(app, db)

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'WorkerProfile': WorkerProfile,
        'ServiceType': ServiceType,
        'ServiceArea': ServiceArea,
        'Order': Order,
        'Bid': Bid,
        'ServiceTracking': ServiceTracking,
        'Payment': Payment,
        'Settlement': Settlement
    }

@app.cli.command()
def init_db():
    """Initialize the database."""
    db.create_all()
    print('Database initialized.')

@app.cli.command()
def init_service_types():
    """Initialize default service types."""
    service_types = [
        {'name': '日常保洁', 'description': '家庭日常清洁服务', 'base_price': 50.0, 'price_unit': 'hour'},
        {'name': '深度保洁', 'description': '家庭深度清洁服务', 'base_price': 80.0, 'price_unit': 'hour'},
        {'name': '开荒保洁', 'description': '新房装修后清洁', 'base_price': 100.0, 'price_unit': 'hour'},
        {'name': '月嫂服务', 'description': '专业月嫂护理服务', 'base_price': 200.0, 'price_unit': 'day'},
        {'name': '育婴师', 'description': '专业育婴师服务', 'base_price': 150.0, 'price_unit': 'day'},
        {'name': '老人护理', 'description': '老人日常护理服务', 'base_price': 100.0, 'price_unit': 'day'},
        {'name': '钟点工', 'description': '临时钟点工服务', 'base_price': 40.0, 'price_unit': 'hour'},
        {'name': '家电清洗', 'description': '家电清洗服务', 'base_price': 80.0, 'price_unit': 'item'},
    ]
    
    for st in service_types:
        existing = ServiceType.query.filter_by(name=st['name']).first()
        if not existing:
            service_type = ServiceType(**st)
            db.session.add(service_type)
    
    db.session.commit()
    print('Service types initialized.')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
