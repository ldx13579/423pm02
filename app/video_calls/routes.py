from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.video_calls import video_calls
from app import db
from app.models import User, WorkerProfile, Order, VideoCall
from datetime import datetime, timedelta
import random
import string
import uuid
import os
import json


def generate_channel_name(order_id, user_id):
    random_str = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
    return f"call_{order_id}_{user_id}_{random_str}"


def generate_token(channel_name, user_id, role='publisher', expire_hours=24):
    token_data = {
        'channel_name': channel_name,
        'user_id': user_id,
        'role': role,
        'expire_at': (datetime.utcnow() + timedelta(hours=expire_hours)).isoformat(),
        'created_at': datetime.utcnow().isoformat()
    }
    
    import base64
    import hmac
    import hashlib
    
    secret = os.environ.get('VIDEO_CALL_SECRET', 'default_secret_key_change_in_production')
    token_json = json.dumps(token_data, sort_keys=True)
    signature = hmac.new(
        secret.encode('utf-8'),
        token_json.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    
    token_payload = base64.b64encode(token_json.encode('utf-8')).decode('utf-8')
    final_token = f"{token_payload}.{signature}"
    
    return final_token


@video_calls.route('/orders/<int:order_id>/create', methods=['POST'])
@jwt_required()
def create_video_call(order_id):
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
    
    if order.status not in ['accepted', 'in_progress']:
        return jsonify({
            'success': False,
            'message': '只能在服务进行中发起视频通话'
        }), 400
    
    receiver_id = None
    if order.user_id == user.id:
        if not order.assigned_worker_id:
            return jsonify({
                'success': False,
                'message': '该订单没有服务人员'
            }), 400
        worker = WorkerProfile.query.get(order.assigned_worker_id)
        if not worker:
            return jsonify({
                'success': False,
                'message': '服务人员不存在'
            }), 404
        receiver_id = worker.user_id
    elif user.is_worker() and user.worker_profile:
        if order.assigned_worker_id != user.worker_profile.id:
            return jsonify({
                'success': False,
                'message': '无权限操作此订单'
            }), 403
        receiver_id = order.user_id
    else:
        return jsonify({
            'success': False,
            'message': '无权限操作此订单'
        }), 403
    
    existing_call = VideoCall.query.filter_by(
        order_id=order.id,
        status='pending'
    ).first()
    
    if existing_call:
        return jsonify({
            'success': False,
            'message': '该订单已有待开始的视频通话',
            'data': {
                'call_no': existing_call.call_no,
                'channel_name': existing_call.channel_name
            }
        }), 400
    
    call_no = f"VC{datetime.utcnow().strftime('%Y%m%d%H%M%S')}{''.join(random.choices(string.digits, k=6))}"
    channel_name = generate_channel_name(order_id, user_id)
    token = generate_token(channel_name, user_id)
    
    video_call = VideoCall(
        call_no=call_no,
        order_id=order.id,
        caller_id=user.id,
        receiver_id=receiver_id,
        channel_name=channel_name,
        token=token,
        status='pending'
    )
    
    db.session.add(video_call)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '视频通话已创建',
        'data': {
            'call_id': video_call.id,
            'call_no': video_call.call_no,
            'channel_name': video_call.channel_name,
            'token': video_call.token,
            'receiver_id': receiver_id,
            'status': video_call.status
        }
    }), 201


@video_calls.route('/<int:call_id>/join', methods=['POST'])
@jwt_required()
def join_video_call(call_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    video_call = VideoCall.query.get(call_id)
    
    if not video_call:
        return jsonify({
            'success': False,
            'message': '视频通话不存在'
        }), 404
    
    if video_call.caller_id != user.id and video_call.receiver_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限加入此通话'
        }), 403
    
    if video_call.status not in ['pending', 'active']:
        return jsonify({
            'success': False,
            'message': f'通话状态不允许加入: {video_call.status}'
        }), 400
    
    token = generate_token(video_call.channel_name, user_id)
    
    if video_call.status == 'pending':
        video_call.status = 'active'
        video_call.started_at = db.func.now()
        db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '获取通话Token成功',
        'data': {
            'call_id': video_call.id,
            'call_no': video_call.call_no,
            'channel_name': video_call.channel_name,
            'token': token,
            'caller_id': video_call.caller_id,
            'receiver_id': video_call.receiver_id,
            'status': video_call.status,
            'started_at': video_call.started_at.isoformat() if video_call.started_at else None
        }
    }), 200


@video_calls.route('/<int:call_id>/end', methods=['POST'])
@jwt_required()
def end_video_call(call_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    video_call = VideoCall.query.get(call_id)
    
    if not video_call:
        return jsonify({
            'success': False,
            'message': '视频通话不存在'
        }), 404
    
    if video_call.caller_id != user.id and video_call.receiver_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限结束此通话'
        }), 403
    
    if video_call.status != 'active':
        return jsonify({
            'success': False,
            'message': '通话未在进行中'
        }), 400
    
    video_call.status = 'ended'
    video_call.ended_at = db.func.now()
    
    if video_call.started_at and video_call.ended_at:
        duration = (video_call.ended_at - video_call.started_at).total_seconds()
        video_call.duration = int(duration)
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '通话已结束',
        'data': {
            'call_id': video_call.id,
            'call_no': video_call.call_no,
            'status': video_call.status,
            'duration': video_call.duration,
            'started_at': video_call.started_at.isoformat() if video_call.started_at else None,
            'ended_at': video_call.ended_at.isoformat() if video_call.ended_at else None
        }
    }), 200


@video_calls.route('/orders/<int:order_id>/active', methods=['GET'])
@jwt_required()
def get_active_call(order_id):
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
    
    active_call = VideoCall.query.filter(
        VideoCall.order_id == order.id,
        VideoCall.status.in_(['pending', 'active'])
    ).first()
    
    if not active_call:
        return jsonify({
            'success': True,
            'data': {
                'has_active_call': False,
                'active_call': None
            }
        }), 200
    
    token = generate_token(active_call.channel_name, user_id)
    
    return jsonify({
        'success': True,
        'data': {
            'has_active_call': True,
            'active_call': {
                'call_id': active_call.id,
                'call_no': active_call.call_no,
                'channel_name': active_call.channel_name,
                'token': token,
                'caller_id': active_call.caller_id,
                'receiver_id': active_call.receiver_id,
                'status': active_call.status,
                'started_at': active_call.started_at.isoformat() if active_call.started_at else None
            }
        }
    }), 200


@video_calls.route('/my-calls', methods=['GET'])
@jwt_required()
def get_my_calls():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    status = request.args.get('status')
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    from sqlalchemy import or_
    query = VideoCall.query.filter(
        or_(
            VideoCall.caller_id == user.id,
            VideoCall.receiver_id == user.id
        )
    )
    
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(VideoCall.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    result = []
    for call in pagination.items:
        caller = call.caller
        receiver = call.receiver
        order = call.order
        
        result.append({
            'id': call.id,
            'call_no': call.call_no,
            'order_id': call.order_id,
            'order_title': order.title if order else None,
            'caller_id': call.caller_id,
            'caller_name': caller.real_name or caller.username if caller else None,
            'receiver_id': call.receiver_id,
            'receiver_name': receiver.real_name or receiver.username if receiver else None,
            'channel_name': call.channel_name,
            'status': call.status,
            'duration': call.duration,
            'started_at': call.started_at.isoformat() if call.started_at else None,
            'ended_at': call.ended_at.isoformat() if call.ended_at else None,
            'created_at': call.created_at.isoformat() if call.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': {
            'calls': result,
            'pagination': {
                'page': pagination.page,
                'per_page': pagination.per_page,
                'total': pagination.total,
                'pages': pagination.pages
            }
        }
    }), 200
