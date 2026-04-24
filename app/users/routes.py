from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.users import users
from app import db
from app.models import User, WorkerProfile, Order

@users.route('/become-worker', methods=['POST'])
@jwt_required()
def become_worker():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    if user.is_worker():
        return jsonify({
            'success': False,
            'message': '您已经是家政人员'
        }), 400
    
    data = request.get_json()
    
    if not user.real_name or not user.id_card:
        if not data.get('real_name') or not data.get('id_card'):
            return jsonify({
                'success': False,
                'message': '请提供真实姓名和身份证号'
            }), 400
        user.real_name = data.get('real_name')
        user.id_card = data.get('id_card')
    
    worker_profile = WorkerProfile(
        user_id=user.id,
        description=data.get('description', ''),
        experience_years=data.get('experience_years', 0),
        hourly_rate=data.get('hourly_rate', 0.0),
        service_areas=data.get('service_areas', []),
        service_types=data.get('service_types', []),
        id_card_front=data.get('id_card_front'),
        id_card_back=data.get('id_card_back'),
        certificates=data.get('certificates', [])
    )
    
    user.role = 'worker'
    db.session.add(worker_profile)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '申请成为家政人员成功，请等待平台审核',
        'data': {
            'verification_status': worker_profile.verification_status
        }
    }), 200

@users.route('/worker-profile', methods=['GET'])
@jwt_required()
def get_worker_profile():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    if not user.is_worker() or not user.worker_profile:
        return jsonify({
            'success': False,
            'message': '您还不是家政人员'
        }), 400
    
    wp = user.worker_profile
    
    return jsonify({
        'success': True,
        'data': {
            'id': wp.id,
            'user_id': user.id,
            'username': user.username,
            'real_name': user.real_name,
            'phone': user.phone,
            'description': wp.description,
            'experience_years': wp.experience_years,
            'hourly_rate': wp.hourly_rate,
            'service_areas': wp.service_areas,
            'service_types': wp.service_types,
            'id_card_front': wp.id_card_front,
            'id_card_back': wp.id_card_back,
            'certificates': wp.certificates,
            'verification_status': wp.verification_status,
            'verification_remark': wp.verification_remark,
            'verified_at': wp.verified_at.isoformat() if wp.verified_at else None,
            'avg_rating': wp.avg_rating,
            'total_orders': wp.total_orders,
            'completed_orders': wp.completed_orders,
            'is_available': wp.is_available
        }
    }), 200

@users.route('/worker-profile', methods=['PUT'])
@jwt_required()
def update_worker_profile():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    if not user.is_worker() or not user.worker_profile:
        return jsonify({
            'success': False,
            'message': '您还不是家政人员'
        }), 400
    
    wp = user.worker_profile
    data = request.get_json()
    
    if 'description' in data:
        wp.description = data['description']
    if 'experience_years' in data:
        wp.experience_years = data['experience_years']
    if 'hourly_rate' in data:
        wp.hourly_rate = data['hourly_rate']
    if 'service_areas' in data:
        wp.service_areas = data['service_areas']
    if 'service_types' in data:
        wp.service_types = data['service_types']
    if 'id_card_front' in data:
        wp.id_card_front = data['id_card_front']
    if 'id_card_back' in data:
        wp.id_card_back = data['id_card_back']
    if 'certificates' in data:
        wp.certificates = data['certificates']
    if 'is_available' in data:
        wp.is_available = data['is_available']
    
    if wp.verification_status == 'approved':
        wp.verification_status = 'pending'
        wp.verification_remark = None
        wp.verified_at = None
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '资料更新成功，请等待重新审核'
    }), 200

@users.route('/my-orders', methods=['GET'])
@jwt_required()
def get_my_orders():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    status = request.args.get('status')
    
    query = Order.query.filter_by(user_id=user.id)
    
    if status:
        query = query.filter_by(status=status)
    
    orders = query.order_by(Order.created_at.desc()).all()
    
    result = []
    for order in orders:
        service_type = order.service_type
        assigned_worker = None
        if order.assigned_worker_id:
            worker = WorkerProfile.query.get(order.assigned_worker_id)
            if worker:
                assigned_worker = {
                    'id': worker.id,
                    'real_name': worker.user.real_name,
                    'phone': worker.user.phone
                }
        
        result.append({
            'id': order.id,
            'order_no': order.order_no,
            'title': order.title,
            'description': order.description,
            'service_type': {
                'id': service_type.id if service_type else None,
                'name': service_type.name if service_type else None
            },
            'service_address': order.service_address,
            'service_latitude': order.service_latitude,
            'service_longitude': order.service_longitude,
            'expected_start_time': order.expected_start_time.isoformat() if order.expected_start_time else None,
            'expected_duration': order.expected_duration,
            'actual_start_time': order.actual_start_time.isoformat() if order.actual_start_time else None,
            'actual_end_time': order.actual_end_time.isoformat() if order.actual_end_time else None,
            'budget': order.budget,
            'total_amount': order.total_amount,
            'payment_method': order.payment_method,
            'payment_status': order.payment_status,
            'status': order.status,
            'assigned_worker': assigned_worker,
            'created_at': order.created_at.isoformat() if order.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200

@users.route('/admin/workers/pending', methods=['GET'])
@jwt_required()
def get_pending_workers():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_admin():
        return jsonify({
            'success': False,
            'message': '无权限访问'
        }), 403
    
    workers = WorkerProfile.query.filter_by(
        verification_status='pending'
    ).order_by(WorkerProfile.created_at).all()
    
    result = []
    for wp in workers:
        u = wp.user
        result.append({
            'id': wp.id,
            'user_id': u.id,
            'username': u.username,
            'real_name': u.real_name,
            'phone': u.phone,
            'id_card': u.id_card,
            'description': wp.description,
            'experience_years': wp.experience_years,
            'hourly_rate': wp.hourly_rate,
            'service_areas': wp.service_areas,
            'service_types': wp.service_types,
            'id_card_front': wp.id_card_front,
            'id_card_back': wp.id_card_back,
            'certificates': wp.certificates,
            'created_at': wp.created_at.isoformat() if wp.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200

@users.route('/admin/workers/<int:worker_id>/verify', methods=['POST'])
@jwt_required()
def verify_worker(worker_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_admin():
        return jsonify({
            'success': False,
            'message': '无权限访问'
        }), 403
    
    worker = WorkerProfile.query.get(worker_id)
    
    if not worker:
        return jsonify({
            'success': False,
            'message': '家政人员不存在'
        }), 404
    
    data = request.get_json()
    status = data.get('status')
    remark = data.get('remark', '')
    
    if status not in ['approved', 'rejected']:
        return jsonify({
            'success': False,
            'message': '无效的审核状态'
        }), 400
    
    worker.verification_status = status
    worker.verification_remark = remark
    if status == 'approved':
        from datetime import datetime
        worker.verified_at = datetime.utcnow()
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '审核成功'
    }), 200
