from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.orders import orders
from app import db
from app.models import User, WorkerProfile, Order, Bid, ServiceTracking, ServiceType, utcnow
from app.utils import validate_coordinates, validate_latitude, validate_longitude
from datetime import datetime
import random
import string

def generate_order_no():
    now = datetime.now()
    random_str = ''.join(random.choices(string.digits, k=6))
    return f"HK{now.strftime('%Y%m%d%H%M%S')}{random_str}"

@orders.route('', methods=['POST'])
@jwt_required()
def create_order():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    data = request.get_json()
    
    required_fields = ['title', 'service_type_id', 'service_address', 'expected_start_time']
    if not all(k in data for k in required_fields):
        return jsonify({
            'success': False,
            'message': '缺少必要的订单信息'
        }), 400
    
    expected_start_time = None
    try:
        expected_start_time = datetime.fromisoformat(data['expected_start_time'].replace('Z', '+00:00'))
    except:
        return jsonify({
            'success': False,
            'message': '时间格式错误'
        }), 400
    
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    if latitude is not None or longitude is not None:
        is_valid, error_msg = validate_coordinates(latitude, longitude)
        if not is_valid:
            return jsonify({
                'success': False,
                'message': f'坐标参数错误: {error_msg}'
            }), 400
    
    service_area_id = data.get('service_area_id')
    if service_area_id is not None:
        from app.models import ServiceArea
        service_area = ServiceArea.query.get(service_area_id)
        if not service_area:
            return jsonify({
                'success': False,
                'message': '指定的服务区域不存在'
            }), 400
    
    order_no = generate_order_no()
    
    order = Order(
        order_no=order_no,
        user_id=user.id,
        service_type_id=data.get('service_type_id'),
        service_area_id=service_area_id,
        title=data['title'],
        description=data.get('description', ''),
        service_address=data['service_address'],
        service_latitude=latitude,
        service_longitude=longitude,
        expected_start_time=expected_start_time,
        expected_duration=data.get('expected_duration', 1),
        budget=data.get('budget', 0.0),
        payment_method=data.get('payment_method', 'postpaid'),
        status='pending'
    )
    
    db.session.add(order)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '订单创建成功，系统正在为您匹配合适的家政人员',
        'data': {
            'id': order.id,
            'order_no': order.order_no,
            'status': order.status
        }
    }), 201

@orders.route('/<int:order_id>', methods=['GET'])
@jwt_required()
def get_order_detail(order_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    order = Order.query.get(order_id)
    
    if not order:
        return jsonify({
            'success': False,
            'message': '订单不存在'
        }), 404
    
    if order.user_id != user.id:
        if not user.is_worker() or not user.worker_profile:
            return jsonify({
                'success': False,
                'message': '无权限查看此订单'
            }), 403
        if order.assigned_worker_id != user.worker_profile.id:
            return jsonify({
                'success': False,
                'message': '无权限查看此订单'
            }), 403
    
    service_type = order.service_type
    service_area = order.service_area
    user_info = order.user
    assigned_worker = None
    
    if order.assigned_worker_id:
        worker = WorkerProfile.query.get(order.assigned_worker_id)
        if worker:
            assigned_worker = {
                'id': worker.id,
                'user_id': worker.user.id,
                'real_name': worker.user.real_name,
                'phone': worker.user.phone,
                'avg_rating': worker.avg_rating,
                'experience_years': worker.experience_years
            }
    
    bids = []
    if order.status == 'pending' or order.status == 'bidding':
        bid_list = Bid.query.filter_by(order_id=order.id, status='active').all()
        for bid in bid_list:
            worker = bid.worker
            bids.append({
                'id': bid.id,
                'worker_id': worker.id,
                'worker_name': worker.user.real_name or worker.user.username,
                'worker_phone': worker.user.phone,
                'avg_rating': worker.avg_rating,
                'experience_years': worker.experience_years,
                'bid_amount': bid.bid_amount,
                'estimated_duration': bid.estimated_duration,
                'remark': bid.remark,
                'is_selected': bid.is_selected,
                'created_at': bid.created_at.isoformat() if bid.created_at else None
            })
    
    service_tracking = []
    if order.status in ['in_progress', 'completed']:
        tracking_list = ServiceTracking.query.filter_by(
            order_id=order.id
        ).order_by(ServiceTracking.created_at).all()
        for track in tracking_list:
            service_tracking.append({
                'id': track.id,
                'track_type': track.track_type,
                'latitude': track.latitude,
                'longitude': track.longitude,
                'checkin_time': track.checkin_time.isoformat() if track.checkin_time else None,
                'checkout_time': track.checkout_time.isoformat() if track.checkout_time else None,
                'remark': track.remark,
                'photos': track.photos,
                'created_at': track.created_at.isoformat() if track.created_at else None
            })
    
    return jsonify({
        'success': True,
        'data': {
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
            'actual_start_time': order.actual_start_time.isoformat() if order.actual_start_time else None,
            'actual_end_time': order.actual_end_time.isoformat() if order.actual_end_time else None,
            'budget': order.budget,
            'total_amount': order.total_amount,
            'payment_method': order.payment_method,
            'payment_status': order.payment_status,
            'status': order.status,
            'user_name': user_info.real_name or user_info.username,
            'user_phone': user_info.phone,
            'assigned_worker': assigned_worker,
            'bids': bids,
            'service_tracking': service_tracking,
            'created_at': order.created_at.isoformat() if order.created_at else None
        }
    }), 200

@orders.route('/<int:order_id>/bids', methods=['POST'])
@jwt_required()
def place_bid(order_id):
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
    
    order = Order.query.get(order_id)
    
    if not order:
        return jsonify({
            'success': False,
            'message': '订单不存在'
        }), 404
    
    if order.status not in ['pending', 'bidding']:
        return jsonify({
            'success': False,
            'message': '订单已结束接单'
        }), 400
    
    existing_bid = Bid.query.filter_by(
        order_id=order.id,
        worker_id=wp.id
    ).first()
    
    if existing_bid:
        return jsonify({
            'success': False,
            'message': '您已对该订单进行过报价'
        }), 400
    
    data = request.get_json()
    
    bid = Bid(
        order_id=order.id,
        worker_id=wp.id,
        bid_amount=data.get('bid_amount', 0.0),
        estimated_duration=data.get('estimated_duration', 1),
        remark=data.get('remark', '')
    )
    
    order.status = 'bidding'
    
    db.session.add(bid)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '报价成功，请等待用户选择'
    }), 200

@orders.route('/<int:order_id>/select-worker', methods=['POST'])
@jwt_required()
def select_worker(order_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    order = Order.query.get(order_id)
    
    if not order:
        return jsonify({
            'success': False,
            'message': '订单不存在'
        }), 404
    
    if order.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限操作此订单'
        }), 403
    
    if order.status != 'bidding':
        return jsonify({
            'success': False,
            'message': '订单状态不允许选择服务人员'
        }), 400
    
    data = request.get_json()
    bid_id = data.get('bid_id')
    
    if not bid_id:
        return jsonify({
            'success': False,
            'message': '请选择要确认的报价'
        }), 400
    
    selected_bid = Bid.query.get(bid_id)
    
    if not selected_bid or selected_bid.order_id != order.id:
        return jsonify({
            'success': False,
            'message': '报价不存在'
        }), 404
    
    selected_bid.is_selected = True
    selected_bid.selected_at = utcnow()
    selected_bid.status = 'selected'
    
    other_bids = Bid.query.filter(
        Bid.order_id == order.id,
        Bid.id != bid_id
    ).all()
    for bid in other_bids:
        bid.status = 'rejected'
    
    order.assigned_worker_id = selected_bid.worker_id
    order.total_amount = selected_bid.bid_amount
    order.status = 'accepted'
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '服务人员确认成功，请等待服务人员上门服务',
        'data': {
            'order_status': order.status,
            'total_amount': order.total_amount
        }
    }), 200

@orders.route('/<int:order_id>/cancel', methods=['POST'])
@jwt_required()
def cancel_order(order_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    order = Order.query.get(order_id)
    
    if not order:
        return jsonify({
            'success': False,
            'message': '订单不存在'
        }), 404
    
    if order.user_id != user.id:
        if not user.is_worker() or not user.worker_profile:
            return jsonify({
                'success': False,
                'message': '无权限操作此订单'
            }), 403
        if order.assigned_worker_id != user.worker_profile.id:
            return jsonify({
                'success': False,
                'message': '无权限操作此订单'
            }), 403
    
    if order.status in ['completed', 'cancelled']:
        return jsonify({
            'success': False,
            'message': '订单已完成或已取消'
        }), 400
    
    order.status = 'cancelled'
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '订单已取消'
    }), 200
