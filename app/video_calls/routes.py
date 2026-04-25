from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.video_calls import video_calls
from app import db
from app.models import User, WorkerProfile, Order, VideoCall, VideoCallEvent
from datetime import datetime, timedelta
import random
import string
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


def create_call_event(video_call_id, event_type, user_id=None, event_data=None):
    event = VideoCallEvent(
        video_call_id=video_call_id,
        event_type=event_type,
        user_id=user_id,
        event_data=event_data
    )
    db.session.add(event)
    db.session.commit()
    return event


def check_call_timeout(video_call):
    if video_call.is_expired():
        if video_call.status == 'pending':
            video_call.status = 'timeout'
            create_call_event(video_call.id, 'call_timeout', event_data={
                'reason': '等待接听超时',
                'timeout_minutes': video_call.timeout_minutes
            })
        elif video_call.status == 'active':
            video_call.status = 'disconnected'
            create_call_event(video_call.id, 'call_disconnected', event_data={
                'reason': '心跳超时，可能网络断线'
            })
        db.session.commit()
        return True
    return False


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
    
    from sqlalchemy import or_
    existing_call = VideoCall.query.filter(
        VideoCall.order_id == order.id,
        VideoCall.status.in_(['pending', 'active'])
    ).first()
    
    if existing_call:
        check_call_timeout(existing_call)
        if existing_call.status in ['pending', 'active']:
            return jsonify({
                'success': False,
                'message': '该订单已有待开始的视频通话',
                'data': {
                    'call_no': existing_call.call_no,
                    'channel_name': existing_call.channel_name,
                    'status': existing_call.status
                }
            }), 400
    
    data = request.get_json() or {}
    timeout_minutes = data.get('timeout_minutes', 5)
    
    try:
        timeout_minutes = int(timeout_minutes)
        if timeout_minutes < 1 or timeout_minutes > 30:
            timeout_minutes = 5
    except (TypeError, ValueError):
        timeout_minutes = 5
    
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
        status='pending',
        timeout_minutes=timeout_minutes,
        expired_at=datetime.now() + timedelta(minutes=timeout_minutes)
    )
    
    db.session.add(video_call)
    db.session.flush()
    
    create_call_event(video_call.id, 'call_created', user_id=user.id, event_data={
        'receiver_id': receiver_id,
        'channel_name': channel_name
    })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '视频通话已创建，等待对方接听',
        'data': {
            'call_id': video_call.id,
            'call_no': video_call.call_no,
            'channel_name': video_call.channel_name,
            'token': video_call.token,
            'receiver_id': receiver_id,
            'status': video_call.status,
            'timeout_minutes': video_call.timeout_minutes,
            'expired_at': video_call.expired_at.isoformat() if video_call.expired_at else None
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
    
    check_call_timeout(video_call)
    
    if video_call.status == 'timeout':
        return jsonify({
            'success': False,
            'message': '通话已超时'
        }), 400
    
    if video_call.status == 'ended':
        return jsonify({
            'success': False,
            'message': '通话已结束'
        }), 400
    
    if video_call.status == 'cancelled':
        return jsonify({
            'success': False,
            'message': '通话已取消'
        }), 400
    
    token = generate_token(video_call.channel_name, user_id)
    
    is_caller = (video_call.caller_id == user.id)
    
    if is_caller:
        if not video_call.caller_joined:
            video_call.caller_joined = True
            video_call.caller_joined_at = db.func.now()
            create_call_event(video_call.id, 'caller_joined', user_id=user.id)
    else:
        if not video_call.receiver_joined:
            video_call.receiver_joined = True
            video_call.receiver_joined_at = db.func.now()
            create_call_event(video_call.id, 'receiver_joined', user_id=user.id)
    
    if video_call.caller_joined and video_call.receiver_joined and video_call.status == 'pending':
        video_call.status = 'active'
        video_call.started_at = db.func.now()
        create_call_event(video_call.id, 'call_started', event_data={
            'both_joined': True
        })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '加入通话成功',
        'data': {
            'call_id': video_call.id,
            'call_no': video_call.call_no,
            'channel_name': video_call.channel_name,
            'token': token,
            'caller_id': video_call.caller_id,
            'receiver_id': video_call.receiver_id,
            'status': video_call.status,
            'is_caller': is_caller,
            'caller_joined': video_call.caller_joined,
            'receiver_joined': video_call.receiver_joined,
            'started_at': video_call.started_at.isoformat() if video_call.started_at else None
        }
    }), 200


@video_calls.route('/<int:call_id>/heartbeat', methods=['POST'])
@jwt_required()
def call_heartbeat(call_id):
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
            'message': '无权限操作此通话'
        }), 403
    
    if video_call.status != 'active':
        return jsonify({
            'success': False,
            'message': f'通话未在进行中: {video_call.status}'
        }), 400
    
    data = request.get_json() or {}
    
    video_call.expired_at = datetime.now() + timedelta(seconds=60)
    
    is_caller = (video_call.caller_id == user.id)
    
    create_call_event(video_call.id, 'heartbeat', user_id=user.id, event_data={
        'is_caller': is_caller,
        'network_status': data.get('network_status'),
        'quality': data.get('quality')
    })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '心跳更新成功',
        'data': {
            'next_heartbeat_seconds': 30,
            'server_time': datetime.now().isoformat()
        }
    }), 200


@video_calls.route('/<int:call_id>/reconnect', methods=['POST'])
@jwt_required()
def reconnect_call(call_id):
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
            'message': '无权限操作此通话'
        }), 403
    
    if video_call.status not in ['active', 'disconnected']:
        return jsonify({
            'success': False,
            'message': f'通话状态不允许重连: {video_call.status}'
        }), 400
    
    token = generate_token(video_call.channel_name, user_id)
    
    is_caller = (video_call.caller_id == user.id)
    
    if video_call.status == 'disconnected':
        video_call.status = 'active'
    
    video_call.reconnect_count += 1
    video_call.expired_at = datetime.now() + timedelta(minutes=5)
    
    create_call_event(video_call.id, 'reconnect', user_id=user.id, event_data={
        'reconnect_count': video_call.reconnect_count,
        'is_caller': is_caller
    })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '重连成功',
        'data': {
            'call_id': video_call.id,
            'call_no': video_call.call_no,
            'channel_name': video_call.channel_name,
            'token': token,
            'status': video_call.status,
            'reconnect_count': video_call.reconnect_count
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
    
    if video_call.status not in ['pending', 'active', 'disconnected']:
        return jsonify({
            'success': False,
            'message': f'通话已结束或不存在: {video_call.status}'
        }), 400
    
    is_caller = (video_call.caller_id == user.id)
    
    video_call.status = 'ended'
    video_call.ended_at = db.func.now()
    
    if video_call.started_at and video_call.ended_at:
        duration = (video_call.ended_at - video_call.started_at).total_seconds()
        video_call.duration = int(duration)
    
    create_call_event(video_call.id, 'call_ended', user_id=user.id, event_data={
        'ended_by': 'caller' if is_caller else 'receiver',
        'duration': video_call.duration
    })
    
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


@video_calls.route('/<int:call_id>/cancel', methods=['POST'])
@jwt_required()
def cancel_video_call(call_id):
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
            'message': '无权限操作此通话'
        }), 403
    
    if video_call.status != 'pending':
        return jsonify({
            'success': False,
            'message': f'只能取消待接听的通话: {video_call.status}'
        }), 400
    
    is_caller = (video_call.caller_id == user.id)
    
    video_call.status = 'cancelled'
    
    create_call_event(video_call.id, 'call_cancelled', user_id=user.id, event_data={
        'cancelled_by': 'caller' if is_caller else 'receiver'
    })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '通话已取消'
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
    
    from sqlalchemy import or_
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
    
    check_call_timeout(active_call)
    
    is_caller = (active_call.caller_id == user.id)
    is_receiver = (active_call.receiver_id == user.id)
    
    token = None
    if active_call.status in ['pending', 'active']:
        token = generate_token(active_call.channel_name, user_id)
    
    events = VideoCallEvent.query.filter_by(
        video_call_id=active_call.id
    ).order_by(VideoCallEvent.created_at.desc()).limit(10).all()
    
    event_list = []
    for event in events:
        event_list.append({
            'id': event.id,
            'event_type': event.event_type,
            'user_id': event.user_id,
            'event_data': event.event_data,
            'created_at': event.created_at.isoformat() if event.created_at else None
        })
    
    caller = active_call.caller
    receiver = active_call.receiver
    
    return jsonify({
        'success': True,
        'data': {
            'has_active_call': active_call.status in ['pending', 'active'],
            'active_call': {
                'call_id': active_call.id,
                'call_no': active_call.call_no,
                'order_id': active_call.order_id,
                'channel_name': active_call.channel_name,
                'token': token,
                'caller_id': active_call.caller_id,
                'caller_name': caller.real_name or caller.username if caller else None,
                'receiver_id': active_call.receiver_id,
                'receiver_name': receiver.real_name or receiver.username if receiver else None,
                'status': active_call.status,
                'is_caller': is_caller,
                'is_receiver': is_receiver,
                'caller_joined': active_call.caller_joined,
                'receiver_joined': active_call.receiver_joined,
                'timeout_minutes': active_call.timeout_minutes,
                'expired_at': active_call.expired_at.isoformat() if active_call.expired_at else None,
                'reconnect_count': active_call.reconnect_count,
                'duration': active_call.duration,
                'started_at': active_call.started_at.isoformat() if active_call.started_at else None,
                'created_at': active_call.created_at.isoformat() if active_call.created_at else None,
                'recent_events': event_list
            }
        }
    }), 200


@video_calls.route('/incoming', methods=['GET'])
@jwt_required()
def get_incoming_calls():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    incoming_calls = VideoCall.query.filter(
        VideoCall.receiver_id == user.id,
        VideoCall.status == 'pending'
    ).order_by(VideoCall.created_at.desc()).all()
    
    result = []
    for call in incoming_calls:
        check_call_timeout(call)
        if call.status != 'pending':
            continue
        
        caller = call.caller
        order = call.order
        
        result.append({
            'call_id': call.id,
            'call_no': call.call_no,
            'channel_name': call.channel_name,
            'caller_id': call.caller_id,
            'caller_name': caller.real_name or caller.username if caller else None,
            'order_id': call.order_id,
            'order_title': order.title if order else None,
            'timeout_minutes': call.timeout_minutes,
            'expired_at': call.expired_at.isoformat() if call.expired_at else None,
            'created_at': call.created_at.isoformat() if call.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': {
            'incoming_calls': result,
            'total': len(result)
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
        
        is_caller = (call.caller_id == user.id)
        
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
            'is_caller': is_caller,
            'caller_joined': call.caller_joined,
            'receiver_joined': call.receiver_joined,
            'duration': call.duration,
            'reconnect_count': call.reconnect_count,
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
