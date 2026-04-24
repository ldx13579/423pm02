from datetime import datetime, timezone
from app import db
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin


def utcnow() -> datetime:
    """
    获取当前UTC时间，返回带时区信息的datetime对象。
    替代 utcnow()，解决时区隐式转换的隐患。
    
    注意：SQLite不支持带时区的DateTime字段，所以存储时会去除时区信息，
    但统一使用UTC时间确保一致性。
    """
    return datetime.now(timezone.utc)

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, index=True, nullable=False)
    email = db.Column(db.String(120), unique=True, index=True, nullable=False)
    phone = db.Column(db.String(20), unique=True, index=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    
    role = db.Column(db.String(20), default='user')
    status = db.Column(db.String(20), default='active')
    
    real_name = db.Column(db.String(64))
    id_card = db.Column(db.String(20))
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    worker_profile = db.relationship('WorkerProfile', backref='user', uselist=False, lazy=True)
    orders = db.relationship('Order', backref='user', lazy='dynamic')
    payments = db.relationship('Payment', backref='user', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_worker(self):
        return self.role == 'worker'
    
    def is_admin(self):
        return self.role == 'admin'
    
    def __repr__(self):
        return f'<User {self.username}>'

class WorkerProfile(db.Model):
    __tablename__ = 'worker_profiles'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    
    description = db.Column(db.Text)
    experience_years = db.Column(db.Integer, default=0)
    hourly_rate = db.Column(db.Float, default=0.0)
    
    service_areas = db.Column(db.JSON)
    service_types = db.Column(db.JSON)
    
    id_card_front = db.Column(db.String(256))
    id_card_back = db.Column(db.String(256))
    certificates = db.Column(db.JSON)
    
    verification_status = db.Column(db.String(20), default='pending')
    verification_remark = db.Column(db.String(256))
    verified_at = db.Column(db.DateTime)
    
    avg_rating = db.Column(db.Float, default=0.0)
    total_orders = db.Column(db.Integer, default=0)
    completed_orders = db.Column(db.Integer, default=0)
    
    is_available = db.Column(db.Boolean, default=True)
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    bids = db.relationship('Bid', backref='worker', lazy='dynamic')
    service_tracking = db.relationship('ServiceTracking', backref='worker', lazy='dynamic')
    settlements = db.relationship('Settlement', backref='worker', lazy='dynamic')
    
    def is_verified(self):
        return self.verification_status == 'approved'
    
    def __repr__(self):
        return f'<WorkerProfile {self.user_id}>'

class ServiceType(db.Model):
    __tablename__ = 'service_types'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    description = db.Column(db.Text)
    icon = db.Column(db.String(256))
    base_price = db.Column(db.Float, default=0.0)
    price_unit = db.Column(db.String(20), default='hour')
    
    is_active = db.Column(db.Boolean, default=True)
    sort_order = db.Column(db.Integer, default=0)
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    orders = db.relationship('Order', backref='service_type', lazy='dynamic')
    
    def __repr__(self):
        return f'<ServiceType {self.name}>'

class ServiceArea(db.Model):
    __tablename__ = 'service_areas'
    
    id = db.Column(db.Integer, primary_key=True)
    province = db.Column(db.String(32))
    city = db.Column(db.String(32))
    district = db.Column(db.String(32))
    address = db.Column(db.String(256))
    
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    
    is_active = db.Column(db.Boolean, default=True)
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    def full_name(self):
        return f"{self.province}{self.city}{self.district}"
    
    orders = db.relationship('Order', backref='service_area', lazy='dynamic')
    
    def __repr__(self):
        return f'<ServiceArea {self.full_name()}>'

class Order(db.Model):
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    order_no = db.Column(db.String(32), unique=True, index=True, nullable=False)
    
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    service_type_id = db.Column(db.Integer, db.ForeignKey('service_types.id'))
    service_area_id = db.Column(db.Integer, db.ForeignKey('service_areas.id'))
    assigned_worker_id = db.Column(db.Integer, db.ForeignKey('worker_profiles.id'))
    
    title = db.Column(db.String(128))
    description = db.Column(db.Text)
    
    service_address = db.Column(db.String(256))
    service_latitude = db.Column(db.Float)
    service_longitude = db.Column(db.Float)
    
    expected_start_time = db.Column(db.DateTime)
    expected_duration = db.Column(db.Integer, default=1)
    actual_start_time = db.Column(db.DateTime)
    actual_end_time = db.Column(db.DateTime)
    
    budget = db.Column(db.Float, default=0.0)
    total_amount = db.Column(db.Float, default=0.0)
    
    payment_method = db.Column(db.String(20), default='postpaid')
    payment_status = db.Column(db.String(20), default='pending')
    
    status = db.Column(db.String(20), default='pending')
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    bids = db.relationship('Bid', backref='order', lazy='dynamic')
    service_tracking = db.relationship('ServiceTracking', backref='order', lazy='dynamic')
    payments = db.relationship('Payment', backref='order', lazy='dynamic')
    settlement = db.relationship('Settlement', backref='order', uselist=False, lazy=True)
    
    def generate_order_no(self):
        now = datetime.now()
        return f"HK{now.strftime('%Y%m%d%H%M%S')}{self.id:06d}"
    
    def __repr__(self):
        return f'<Order {self.order_no}>'

class Bid(db.Model):
    __tablename__ = 'bids'
    
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    worker_id = db.Column(db.Integer, db.ForeignKey('worker_profiles.id'), nullable=False)
    
    bid_amount = db.Column(db.Float, default=0.0)
    estimated_duration = db.Column(db.Integer, default=1)
    remark = db.Column(db.String(256))
    
    is_selected = db.Column(db.Boolean, default=False)
    selected_at = db.Column(db.DateTime)
    
    status = db.Column(db.String(20), default='active')
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    __table_args__ = (
        db.UniqueConstraint('order_id', 'worker_id', name='_order_worker_uc'),
    )
    
    def __repr__(self):
        return f'<Bid {self.id} Order {self.order_id}>'

class ServiceTracking(db.Model):
    __tablename__ = 'service_tracking'
    
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    worker_id = db.Column(db.Integer, db.ForeignKey('worker_profiles.id'), nullable=False)
    
    track_type = db.Column(db.String(20))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    
    checkin_time = db.Column(db.DateTime)
    checkout_time = db.Column(db.DateTime)
    
    remark = db.Column(db.String(256))
    photos = db.Column(db.JSON)
    
    created_at = db.Column(db.DateTime, default=utcnow)
    
    def __repr__(self):
        return f'<ServiceTracking {self.id} Order {self.order_id}>'

class Payment(db.Model):
    __tablename__ = 'payments'
    
    id = db.Column(db.Integer, primary_key=True)
    payment_no = db.Column(db.String(32), unique=True, index=True, nullable=False)
    
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'))
    
    amount = db.Column(db.Float, default=0.0)
    payment_method = db.Column(db.String(20))
    transaction_id = db.Column(db.String(64))
    
    status = db.Column(db.String(20), default='pending')
    paid_at = db.Column(db.DateTime)
    
    remark = db.Column(db.String(256))
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    def generate_payment_no(self):
        now = datetime.now()
        return f"PY{now.strftime('%Y%m%d%H%M%S')}{self.id:06d}"
    
    def __repr__(self):
        return f'<Payment {self.payment_no}>'

class Settlement(db.Model):
    __tablename__ = 'settlements'
    
    id = db.Column(db.Integer, primary_key=True)
    settlement_no = db.Column(db.String(32), unique=True, index=True, nullable=False)
    
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    worker_id = db.Column(db.Integer, db.ForeignKey('worker_profiles.id'), nullable=False)
    
    work_hours = db.Column(db.Float, default=0.0)
    work_fee = db.Column(db.Float, default=0.0)
    
    material_items = db.Column(db.JSON)
    material_fee = db.Column(db.Float, default=0.0)
    
    other_fee = db.Column(db.Float, default=0.0)
    other_fee_remark = db.Column(db.String(256))
    
    total_amount = db.Column(db.Float, default=0.0)
    platform_fee = db.Column(db.Float, default=0.0)
    worker_amount = db.Column(db.Float, default=0.0)
    
    status = db.Column(db.String(20), default='pending')
    paid_at = db.Column(db.DateTime)
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    def generate_settlement_no(self):
        now = datetime.now()
        return f"ST{now.strftime('%Y%m%d%H%M%S')}{self.id:06d}"
    
    def __repr__(self):
        return f'<Settlement {self.settlement_no}>'
