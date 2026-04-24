from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.payments import payments
from app import db
from app.models import User, WorkerProfile, Order, Payment, Settlement
from datetime import datetime
import random
import string

def generate_payment_no():
    now = datetime.now()
    random_str = ''.join(random.choices(string.digits, k=6))
    return f"PY{now.strftime('%Y%m%d%H%M%S')}{random_str}"

def generate_settlement_no():
    now = datetime.now()
    random_str = ''.join(random.choices(string.digits, k=6))
    return f"ST{now.strftime('%Y%m%d%H%M%S')}{random_str}"

@payments.route('/orders/<int:order_id>/pay', methods=['POST'])
@jwt_required()
def pay_order(order_id):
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
    
    if order.status != 'completed':
        return jsonify({
            'success': False,
            'message': '订单未完成，无法支付'
        }), 400
    
    if order.payment_status == 'paid':
        return jsonify({
            'success': False,
            'message': '订单已支付'
        }), 400
    
    data = request.get_json()
    payment_method = data.get('payment_method', order.payment_method)
    
    payment_no = generate_payment_no()
    
    payment = Payment(
        payment_no=payment_no,
        user_id=user.id,
        order_id=order.id,
        amount=order.total_amount,
        payment_method=payment_method,
        status='paid',
        paid_at=datetime.utcnow()
    )
    
    order.payment_status = 'paid'
    order.payment_method = payment_method
    
    db.session.add(payment)
    db.session.commit()
    
    create_settlement(order)
    
    return jsonify({
        'success': True,
        'message': '支付成功',
        'data': {
            'payment_no': payment.payment_no,
            'amount': payment.amount,
            'paid_at': payment.paid_at.isoformat()
        }
    }), 200

def create_settlement(order):
    if not order.assigned_worker_id:
        return None
    
    worker = WorkerProfile.query.get(order.assigned_worker_id)
    if not worker:
        return None
    
    work_hours = 0.0
    if order.actual_start_time and order.actual_end_time:
        work_hours = (order.actual_end_time - order.actual_start_time).total_seconds() / 3600
    
    work_fee = worker.hourly_rate * work_hours if work_hours > 0 else order.total_amount
    
    material_fee = 0.0
    material_items = []
    
    total_amount = work_fee + material_fee
    
    platform_fee_rate = 0.1
    platform_fee = total_amount * platform_fee_rate
    worker_amount = total_amount - platform_fee
    
    settlement = Settlement(
        settlement_no=generate_settlement_no(),
        order_id=order.id,
        worker_id=worker.id,
        work_hours=round(work_hours, 2),
        work_fee=round(work_fee, 2),
        material_items=material_items,
        material_fee=round(material_fee, 2),
        other_fee=0.0,
        total_amount=round(total_amount, 2),
        platform_fee=round(platform_fee, 2),
        worker_amount=round(worker_amount, 2),
        status='pending'
    )
    
    db.session.add(settlement)
    db.session.commit()
    
    return settlement

@payments.route('/orders/<int:order_id>/settlement', methods=['GET'])
@jwt_required()
def get_settlement(order_id):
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
                'message': '无权限查看此结算'
            }), 403
        if order.assigned_worker_id != user.worker_profile.id:
            return jsonify({
                'success': False,
                'message': '无权限查看此结算'
            }), 403
    
    settlement = Settlement.query.filter_by(order_id=order.id).first()
    
    if not settlement:
        return jsonify({
            'success': False,
            'message': '结算不存在'
        }), 404
    
    worker = settlement.worker
    
    return jsonify({
        'success': True,
        'data': {
            'id': settlement.id,
            'settlement_no': settlement.settlement_no,
            'order_id': settlement.order_id,
            'order_no': order.order_no,
            'worker_name': worker.user.real_name if worker and worker.user else None,
            'work_hours': settlement.work_hours,
            'work_fee': settlement.work_fee,
            'material_items': settlement.material_items,
            'material_fee': settlement.material_fee,
            'other_fee': settlement.other_fee,
            'other_fee_remark': settlement.other_fee_remark,
            'total_amount': settlement.total_amount,
            'platform_fee': settlement.platform_fee,
            'worker_amount': settlement.worker_amount,
            'status': settlement.status,
            'paid_at': settlement.paid_at.isoformat() if settlement.paid_at else None,
            'created_at': settlement.created_at.isoformat() if settlement.created_at else None
        }
    }), 200

@payments.route('/my-settlements', methods=['GET'])
@jwt_required()
def get_my_settlements():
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
        }), 403
    
    wp = user.worker_profile
    
    status = request.args.get('status')
    
    query = Settlement.query.filter_by(worker_id=wp.id)
    
    if status:
        query = query.filter_by(status=status)
    
    settlements = query.order_by(Settlement.created_at.desc()).all()
    
    result = []
    for s in settlements:
        order = s.order
        result.append({
            'id': s.id,
            'settlement_no': s.settlement_no,
            'order_id': s.order_id,
            'order_no': order.order_no if order else None,
            'order_title': order.title if order else None,
            'work_hours': s.work_hours,
            'work_fee': s.work_fee,
            'material_fee': s.material_fee,
            'other_fee': s.other_fee,
            'total_amount': s.total_amount,
            'platform_fee': s.platform_fee,
            'worker_amount': s.worker_amount,
            'status': s.status,
            'paid_at': s.paid_at.isoformat() if s.paid_at else None,
            'created_at': s.created_at.isoformat() if s.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200

@payments.route('/my-payments', methods=['GET'])
@jwt_required()
def get_my_payments():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    status = request.args.get('status')
    
    query = Payment.query.filter_by(user_id=user.id)
    
    if status:
        query = query.filter_by(status=status)
    
    payments = query.order_by(Payment.created_at.desc()).all()
    
    result = []
    for p in payments:
        order = p.order
        result.append({
            'id': p.id,
            'payment_no': p.payment_no,
            'order_id': p.order_id,
            'order_no': order.order_no if order else None,
            'order_title': order.title if order else None,
            'amount': p.amount,
            'payment_method': p.payment_method,
            'transaction_id': p.transaction_id,
            'status': p.status,
            'paid_at': p.paid_at.isoformat() if p.paid_at else None,
            'remark': p.remark,
            'created_at': p.created_at.isoformat() if p.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200

@payments.route('/settlements/<int:settlement_id>/pay', methods=['POST'])
@jwt_required()
def pay_settlement(settlement_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_admin():
        return jsonify({
            'success': False,
            'message': '无权限操作'
        }), 403
    
    settlement = Settlement.query.get(settlement_id)
    
    if not settlement:
        return jsonify({
            'success': False,
            'message': '结算不存在'
        }), 404
    
    if settlement.status == 'paid':
        return jsonify({
            'success': False,
            'message': '结算已支付'
        }), 400
    
    settlement.status = 'paid'
    settlement.paid_at = datetime.utcnow()
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '结算支付成功'
    }), 200
