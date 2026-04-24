from flask import request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from app.auth import auth
from app import db
from app.models import User, WorkerProfile
from datetime import datetime, timedelta

@auth.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    
    if not all(k in data for k in ['username', 'email', 'phone', 'password']):
        return jsonify({
            'success': False,
            'message': '缺少必要的注册信息'
        }), 400
    
    if User.query.filter_by(username=data['username']).first():
        return jsonify({
            'success': False,
            'message': '用户名已存在'
        }), 400
    
    if User.query.filter_by(email=data['email']).first():
        return jsonify({
            'success': False,
            'message': '邮箱已被注册'
        }), 400
    
    if User.query.filter_by(phone=data['phone']).first():
        return jsonify({
            'success': False,
            'message': '手机号已被注册'
        }), 400
    
    user = User(
        username=data['username'],
        email=data['email'],
        phone=data['phone'],
        real_name=data.get('real_name'),
        id_card=data.get('id_card')
    )
    user.set_password(data['password'])
    
    db.session.add(user)
    db.session.commit()
    
    if data.get('role') == 'worker':
        worker_profile = WorkerProfile(
            user_id=user.id,
            description=data.get('description'),
            experience_years=data.get('experience_years', 0),
            hourly_rate=data.get('hourly_rate', 0.0),
            service_areas=data.get('service_areas'),
            service_types=data.get('service_types')
        )
        db.session.add(worker_profile)
        user.role = 'worker'
        db.session.commit()
    
    access_token = create_access_token(identity=user.id, expires_delta=timedelta(days=7))
    
    return jsonify({
        'success': True,
        'message': '注册成功',
        'data': {
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'phone': user.phone,
                'role': user.role,
                'real_name': user.real_name
            },
            'access_token': access_token
        }
    }), 201

@auth.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    
    if not all(k in data for k in ['username', 'password']):
        return jsonify({
            'success': False,
            'message': '用户名和密码不能为空'
        }), 400
    
    user = User.query.filter_by(username=data['username']).first()
    if not user:
        user = User.query.filter_by(email=data['username']).first()
    if not user:
        user = User.query.filter_by(phone=data['username']).first()
    
    if not user or not user.check_password(data['password']):
        return jsonify({
            'success': False,
            'message': '用户名或密码错误'
        }), 401
    
    if user.status != 'active':
        return jsonify({
            'success': False,
            'message': '账户已被禁用，请联系客服'
        }), 403
    
    access_token = create_access_token(identity=user.id, expires_delta=timedelta(days=7))
    
    user_data = {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'phone': user.phone,
        'role': user.role,
        'real_name': user.real_name
    }
    
    if user.is_worker() and user.worker_profile:
        user_data['worker_profile'] = {
            'id': user.worker_profile.id,
            'verification_status': user.worker_profile.verification_status,
            'is_verified': user.worker_profile.is_verified(),
            'avg_rating': user.worker_profile.avg_rating,
            'total_orders': user.worker_profile.total_orders,
            'completed_orders': user.worker_profile.completed_orders,
            'is_available': user.worker_profile.is_available
        }
    
    return jsonify({
        'success': True,
        'message': '登录成功',
        'data': {
            'user': user_data,
            'access_token': access_token
        }
    }), 200

@auth.route('/profile', methods=['GET'])
@jwt_required()
def get_profile():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    user_data = {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'phone': user.phone,
        'role': user.role,
        'real_name': user.real_name,
        'id_card': user.id_card,
        'created_at': user.created_at.isoformat() if user.created_at else None
    }
    
    if user.is_worker() and user.worker_profile:
        wp = user.worker_profile
        user_data['worker_profile'] = {
            'id': wp.id,
            'description': wp.description,
            'experience_years': wp.experience_years,
            'hourly_rate': wp.hourly_rate,
            'service_areas': wp.service_areas,
            'service_types': wp.service_types,
            'verification_status': wp.verification_status,
            'verification_remark': wp.verification_remark,
            'verified_at': wp.verified_at.isoformat() if wp.verified_at else None,
            'avg_rating': wp.avg_rating,
            'total_orders': wp.total_orders,
            'completed_orders': wp.completed_orders,
            'is_available': wp.is_available
        }
    
    return jsonify({
        'success': True,
        'data': user_data
    }), 200

@auth.route('/profile', methods=['PUT'])
@jwt_required()
def update_profile():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    data = request.get_json()
    
    if 'email' in data:
        existing = User.query.filter(
            User.email == data['email'],
            User.id != user.id
        ).first()
        if existing:
            return jsonify({
                'success': False,
                'message': '邮箱已被使用'
            }), 400
        user.email = data['email']
    
    if 'phone' in data:
        existing = User.query.filter(
            User.phone == data['phone'],
            User.id != user.id
        ).first()
        if existing:
            return jsonify({
                'success': False,
                'message': '手机号已被使用'
            }), 400
        user.phone = data['phone']
    
    if 'real_name' in data:
        user.real_name = data['real_name']
    
    if 'id_card' in data:
        user.id_card = data['id_card']
    
    if 'password' in data and data.get('password'):
        user.set_password(data['password'])
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '资料更新成功'
    }), 200

@auth.route('/logout', methods=['POST'])
@jwt_required()
def logout():
    return jsonify({
        'success': True,
        'message': '登出成功'
    }), 200
