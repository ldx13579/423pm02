from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.workers import workers
from app import db
from app.models import User, WorkerProfile, Order, Bid, ServiceTracking, utcnow
from app.utils import validate_coordinates
from datetime import datetime

@workers.route('/available-orders', methods=['GET'])
@jwt_required()
def get_available_orders():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_worker() or not user.worker_profile:
        return jsonify({
            'success': False,
            'message': '您还不是认证的家政人员'
        }), 403
    
    wp = user.worker_profile
    
    if not wp.is_verified():
        return jsonify({
            'success': False,
            'message': '您的资料还在审核中，暂时无法接单'
        }), 403
    
    query = Order.query.filter_by(status='pending')
    
    if wp.service_types:
        query = query.filter(Order.service_type_id.in_(wp.service_types))
    
    if wp.service_areas:
        from sqlalchemy import or_
        query = query.filter(
            or_(
                Order.service_area_id.in_(wp.service_areas),
                Order.service_area_id.is_(None)
            )
        )
    
    orders = query.order_by(Order.created_at.desc()).all()
    
    result = []
    for order in orders:
        service_type = order.service_type
        service_area = order.service_area
        user_info = order.user
        
        existing_bid = Bid.query.filter_by(
            order_id=order.id,
            worker_id=wp.id
        ).first()
        
        result.append({
            'id': order.id,
            'order_no': order.order_no,
            'title': order.title,
            'description': order.description,
            'service_type': {
                'id': service_type.id if service_type else None,
                'name': service_type.name if service_type else None
            },
            'service_area': {
                'id': service_area.id if service_area else None,
                'province': service_area.province if service_area else None,
                'city': service_area.city if service_area else None,
                'district': service_area.district if service_area else None,
                'full_name': service_area.full_name() if service_area else None
            } if service_area else None,
            'service_address': order.service_address,
            'service_latitude': order.service_latitude,
            'service_longitude': order.service_longitude,
            'expected_start_time': order.expected_start_time.isoformat() if order.expected_start_time else None,
            'expected_duration': order.expected_duration,
            'budget': order.budget,
            'user_name': user_info.real_name or user_info.username,
            'user_phone': user_info.phone,
            'has_bidded': existing_bid is not None,
            'created_at': order.created_at.isoformat() if order.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200

@workers.route('/my-bids', methods=['GET'])
@jwt_required()
def get_my_bids():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_worker() or not user.worker_profile:
        return jsonify({
            'success': False,
            'message': '您还不是认证的家政人员'
        }), 403
    
    wp = user.worker_profile
    
    bids = Bid.query.filter_by(
        worker_id=wp.id
    ).order_by(Bid.created_at.desc()).all()
    
    result = []
    for bid in bids:
        order = bid.order
        service_type = order.service_type if order else None
        
        result.append({
            'id': bid.id,
            'order_id': order.id if order else None,
            'order_no': order.order_no if order else None,
            'order_title': order.title if order else None,
            'service_type': {
                'id': service_type.id if service_type else None,
                'name': service_type.name if service_type else None
            },
            'service_address': order.service_address if order else None,
            'expected_start_time': order.expected_start_time.isoformat() if order and order.expected_start_time else None,
            'bid_amount': bid.bid_amount,
            'estimated_duration': bid.estimated_duration,
            'remark': bid.remark,
            'is_selected': bid.is_selected,
            'selected_at': bid.selected_at.isoformat() if bid.selected_at else None,
            'order_status': order.status if order else None,
            'created_at': bid.created_at.isoformat() if bid.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200

@workers.route('/my-assigned-orders', methods=['GET'])
@jwt_required()
def get_my_assigned_orders():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_worker() or not user.worker_profile:
        return jsonify({
            'success': False,
            'message': '您还不是认证的家政人员'
        }), 403
    
    wp = user.worker_profile
    
    status = request.args.get('status')
    
    query = Order.query.filter_by(assigned_worker_id=wp.id)
    
    if status:
        query = query.filter_by(status=status)
    
    orders = query.order_by(Order.created_at.desc()).all()
    
    result = []
    for order in orders:
        service_type = order.service_type
        user_info = order.user
        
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
            'total_amount': order.total_amount,
            'payment_method': order.payment_method,
            'payment_status': order.payment_status,
            'status': order.status,
            'user_name': user_info.real_name or user_info.username,
            'user_phone': user_info.phone,
            'created_at': order.created_at.isoformat() if order.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200

@workers.route('/orders/<int:order_id>/checkin', methods=['POST'])
@jwt_required()
def order_checkin(order_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_worker() or not user.worker_profile:
        return jsonify({
            'success': False,
            'message': '您还不是认证的家政人员'
        }), 403
    
    wp = user.worker_profile
    order = Order.query.get(order_id)
    
    if not order:
        return jsonify({
            'success': False,
            'message': '订单不存在'
        }), 404
    
    if order.assigned_worker_id != wp.id:
        return jsonify({
            'success': False,
            'message': '您不是该订单的服务人员'
        }), 403
    
    if order.status not in ['accepted', 'in_progress']:
        return jsonify({
            'success': False,
            'message': '订单状态不允许签到'
        }), 400
    
    data = request.get_json()
    
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    if latitude is not None or longitude is not None:
        is_valid, error_msg = validate_coordinates(latitude, longitude)
        if not is_valid:
            return jsonify({
                'success': False,
                'message': f'GPS坐标错误: {error_msg}'
            }), 400
    
    tracking = ServiceTracking(
        order_id=order.id,
        worker_id=wp.id,
        track_type='checkin',
        latitude=latitude,
        longitude=longitude,
        checkin_time=utcnow(),
        remark=data.get('remark'),
        photos=data.get('photos')
    )
    
    order.actual_start_time = utcnow()
    order.status = 'in_progress'
    
    db.session.add(tracking)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '签到成功',
        'data': {
            'checkin_time': tracking.checkin_time.isoformat()
        }
    }), 200

@workers.route('/orders/<int:order_id>/checkout', methods=['POST'])
@jwt_required()
def order_checkout(order_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_worker() or not user.worker_profile:
        return jsonify({
            'success': False,
            'message': '您还不是认证的家政人员'
        }), 403
    
    wp = user.worker_profile
    order = Order.query.get(order_id)
    
    if not order:
        return jsonify({
            'success': False,
            'message': '订单不存在'
        }), 404
    
    if order.assigned_worker_id != wp.id:
        return jsonify({
            'success': False,
            'message': '您不是该订单的服务人员'
        }), 403
    
    if order.status != 'in_progress':
        return jsonify({
            'success': False,
            'message': '订单状态不允许签退'
        }), 400
    
    data = request.get_json()
    
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    if latitude is not None or longitude is not None:
        is_valid, error_msg = validate_coordinates(latitude, longitude)
        if not is_valid:
            return jsonify({
                'success': False,
                'message': f'GPS坐标错误: {error_msg}'
            }), 400
    
    tracking = ServiceTracking(
        order_id=order.id,
        worker_id=wp.id,
        track_type='checkout',
        latitude=latitude,
        longitude=longitude,
        checkout_time=utcnow(),
        remark=data.get('remark'),
        photos=data.get('photos')
    )
    
    order.actual_end_time = utcnow()
    order.status = 'completed'
    
    if order.actual_start_time and order.actual_end_time:
        duration = (order.actual_end_time - order.actual_start_time).total_seconds() / 3600
        
        if not order.total_amount or order.total_amount <= 0:
            selected_bid = Bid.query.filter_by(
                order_id=order.id,
                worker_id=wp.id,
                is_selected=True
            ).first()
            
            if selected_bid:
                order.total_amount = selected_bid.bid_amount
            else:
                return jsonify({
                    'success': False,
                    'message': '订单金额未设置，无法完成签退'
                }), 400
    
    db.session.add(tracking)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '签退成功，服务已完成',
        'data': {
            'checkout_time': tracking.checkout_time.isoformat(),
            'total_amount': order.total_amount
        }
    }), 200

@workers.route('/orders/<int:order_id>/update-gps', methods=['POST'])
@jwt_required()
def update_gps(order_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_worker() or not user.worker_profile:
        return jsonify({
            'success': False,
            'message': '您还不是认证的家政人员'
        }), 403
    
    wp = user.worker_profile
    order = Order.query.get(order_id)
    
    if not order:
        return jsonify({
            'success': False,
            'message': '订单不存在'
        }), 404
    
    if order.assigned_worker_id != wp.id:
        return jsonify({
            'success': False,
            'message': '您不是该订单的服务人员'
        }), 403
    
    if order.status != 'in_progress':
        return jsonify({
            'success': False,
            'message': '订单状态不允许更新GPS'
        }), 400
    
    data = request.get_json()
    
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    is_valid, error_msg = validate_coordinates(latitude, longitude)
    if not is_valid:
        return jsonify({
            'success': False,
            'message': f'GPS坐标错误: {error_msg}'
        }), 400
    
    tracking = ServiceTracking(
        order_id=order.id,
        worker_id=wp.id,
        track_type='gps',
        latitude=latitude,
        longitude=longitude
    )
    
    db.session.add(tracking)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'GPS位置更新成功'
    }), 200
