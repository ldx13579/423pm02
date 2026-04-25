from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.recurring import recurring
from app import db
from app.models import User, WorkerProfile, ServiceType, ServiceArea, ServicePackage, Order, RecurringOrder, GeneratedOrder
from datetime import datetime, timedelta, date
from dateutil import rrule
from dateutil.parser import parse as parse_date
import random
import string


def generate_order_no():
    now = datetime.now()
    random_str = ''.join(random.choices(string.digits, k=6))
    return f"HK{now.strftime('%Y%m%d%H%M%S')}{random_str}"


def generate_recurring_no():
    now = datetime.now()
    random_str = ''.join(random.choices(string.digits, k=6))
    return f"RO{now.strftime('%Y%m%d%H%M%S')}{random_str}"


def calculate_next_occurrence(recurring_order, from_date=None, include_from_date=True):
    if from_date is None:
        from_date = date.today()
    
    if recurring_order.frequency_type == 'weekly':
        week_days = recurring_order.week_days or []
        if not week_days:
            return None
        
        days_until_next = {}
        for i, day in enumerate(['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']):
            if day in week_days:
                target_weekday = i
                current_weekday = from_date.weekday()
                days_diff = (target_weekday - current_weekday + 7) % 7
                
                if days_diff == 0:
                    if include_from_date:
                        next_date = from_date
                        days_until_next[next_date] = day
                    else:
                        next_date = from_date + timedelta(days=7)
                        days_until_next[next_date] = day
                else:
                    next_date = from_date + timedelta(days=days_diff)
                    days_until_next[next_date] = day
        
        if days_until_next:
            next_date = min(days_until_next.keys())
            if recurring_order.start_date and next_date < recurring_order.start_date:
                return None
            if recurring_order.end_date and next_date > recurring_order.end_date:
                return None
            
            occurrence_count = GeneratedOrder.query.filter_by(
                recurring_order_id=recurring_order.id
            ).count()
            
            if recurring_order.max_occurrences and occurrence_count >= recurring_order.max_occurrences:
                return None
            
            return next_date
    
    elif recurring_order.frequency_type == 'monthly':
        month_days = recurring_order.month_days or []
        if not month_days:
            return None
        
        if include_from_date:
            next_month = from_date.replace(day=1)
        else:
            next_month = from_date.replace(day=1) + timedelta(days=32)
            next_month = next_month.replace(day=1)
        
        possible_dates = []
        for day in month_days:
            try:
                next_date = next_month.replace(day=day)
                if include_from_date:
                    if next_date >= from_date:
                        possible_dates.append(next_date)
                else:
                    possible_dates.append(next_date)
            except ValueError:
                pass
        
        if not possible_dates:
            next_month = next_month + timedelta(days=32)
            next_month = next_month.replace(day=1)
            for day in month_days:
                try:
                    next_date = next_month.replace(day=day)
                    possible_dates.append(next_date)
                except ValueError:
                    pass
        
        if possible_dates:
            next_date = min(possible_dates)
            if recurring_order.start_date and next_date < recurring_order.start_date:
                return None
            if recurring_order.end_date and next_date > recurring_order.end_date:
                return None
            
            occurrence_count = GeneratedOrder.query.filter_by(
                recurring_order_id=recurring_order.id
            ).count()
            
            if recurring_order.max_occurrences and occurrence_count >= recurring_order.max_occurrences:
                return None
            
            return next_date
    
    elif recurring_order.frequency_type == 'daily':
        if include_from_date:
            next_date = from_date
        else:
            next_date = from_date + timedelta(days=recurring_order.frequency_value)
        
        if recurring_order.start_date and next_date < recurring_order.start_date:
            if include_from_date:
                next_date = recurring_order.start_date
            else:
                return None
        
        if recurring_order.end_date and next_date > recurring_order.end_date:
            return None
        
        occurrence_count = GeneratedOrder.query.filter_by(
            recurring_order_id=recurring_order.id
        ).count()
        
        if recurring_order.max_occurrences and occurrence_count >= recurring_order.max_occurrences:
            return None
        
        return next_date
    
    return None


def create_order_from_recurring(recurring_order, scheduled_date):
    if recurring_order.status != 'active':
        return None, '重复预约已暂停'
    
    scheduled_datetime = datetime.combine(scheduled_date, datetime.min.time())
    if recurring_order.start_time:
        try:
            hours, minutes = map(int, recurring_order.start_time.split(':'))
            scheduled_datetime = scheduled_datetime.replace(hour=hours, minute=minutes)
        except:
            pass
    
    occurrence_count = GeneratedOrder.query.filter_by(
        recurring_order_id=recurring_order.id
    ).count()
    
    order_no = generate_order_no()
    
    description = recurring_order.description or ''
    description += f'\n固定时段预约: 第{occurrence_count + 1}次服务'
    
    order = Order(
        order_no=order_no,
        user_id=recurring_order.user_id,
        service_type_id=recurring_order.service_type_id,
        service_area_id=recurring_order.service_area_id,
        title=recurring_order.title,
        description=description,
        service_address=recurring_order.service_address,
        service_latitude=recurring_order.service_latitude,
        service_longitude=recurring_order.service_longitude,
        expected_start_time=scheduled_datetime,
        expected_duration=int(recurring_order.duration_hours) if recurring_order.duration_hours >= 1 else 1,
        budget=recurring_order.budget_per_order,
        payment_method=recurring_order.payment_method,
        status='pending'
    )
    
    db.session.add(order)
    db.session.flush()
    
    generated_order = GeneratedOrder(
        recurring_order_id=recurring_order.id,
        order_id=order.id,
        scheduled_date=scheduled_date,
        scheduled_time=recurring_order.start_time,
        occurrence_number=occurrence_count + 1
    )
    
    db.session.add(generated_order)
    
    next_occurrence = calculate_next_occurrence(recurring_order, scheduled_date, include_from_date=False)
    if next_occurrence:
        recurring_order.next_generation_at = datetime.combine(next_occurrence, datetime.min.time())
    else:
        recurring_order.status = 'completed'
    
    recurring_order.last_generated_at = db.func.now()
    
    db.session.commit()
    
    return order, None


@recurring.route('', methods=['GET'])
@jwt_required()
def get_my_recurring_orders():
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
    
    query = RecurringOrder.query.filter_by(user_id=user.id)
    
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(RecurringOrder.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    result = []
    for ro in pagination.items:
        service_type = ro.service_type
        service_area = ro.service_area
        package = ro.package
        
        generated_count = ro.generated_orders.count()
        
        result.append({
            'id': ro.id,
            'recurring_no': ro.recurring_no,
            'title': ro.title,
            'description': ro.description,
            'service_type_id': ro.service_type_id,
            'service_type_name': service_type.name if service_type else None,
            'service_area_id': ro.service_area_id,
            'service_area_name': service_area.full_name() if service_area else None,
            'service_address': ro.service_address,
            'package_id': ro.package_id,
            'package_name': package.name if package else None,
            'frequency_type': ro.frequency_type,
            'frequency_value': ro.frequency_value,
            'week_days': ro.week_days,
            'month_days': ro.month_days,
            'start_time': ro.start_time,
            'duration_hours': ro.duration_hours,
            'start_date': ro.start_date.isoformat() if ro.start_date else None,
            'end_date': ro.end_date.isoformat() if ro.end_date else None,
            'max_occurrences': ro.max_occurrences,
            'generated_count': generated_count,
            'last_generated_at': ro.last_generated_at.isoformat() if ro.last_generated_at else None,
            'next_generation_at': ro.next_generation_at.isoformat() if ro.next_generation_at else None,
            'budget_per_order': ro.budget_per_order,
            'payment_method': ro.payment_method,
            'status': ro.status,
            'pause_reason': ro.pause_reason,
            'paused_at': ro.paused_at.isoformat() if ro.paused_at else None,
            'created_at': ro.created_at.isoformat() if ro.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': {
            'recurring_orders': result,
            'pagination': {
                'page': pagination.page,
                'per_page': pagination.per_page,
                'total': pagination.total,
                'pages': pagination.pages
            }
        }
    }), 200


@recurring.route('/<int:recurring_id>', methods=['GET'])
@jwt_required()
def get_recurring_detail(recurring_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    ro = RecurringOrder.query.get(recurring_id)
    
    if not ro:
        return jsonify({
            'success': False,
            'message': '重复预约不存在'
        }), 404
    
    if ro.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限查看此预约'
        }), 403
    
    service_type = ro.service_type
    service_area = ro.service_area
    package = ro.package
    
    generated_orders = []
    for go in ro.generated_orders.order_by(GeneratedOrder.occurrence_number).all():
        order = go.order
        generated_orders.append({
            'id': go.id,
            'order_id': go.order_id,
            'order_no': order.order_no if order else None,
            'order_status': order.status if order else None,
            'scheduled_date': go.scheduled_date.isoformat() if go.scheduled_date else None,
            'scheduled_time': go.scheduled_time,
            'occurrence_number': go.occurrence_number,
            'created_at': go.created_at.isoformat() if go.created_at else None
        })
    
    generated_count = len(generated_orders)
    next_occurrence = calculate_next_occurrence(ro)
    
    return jsonify({
        'success': True,
        'data': {
            'id': ro.id,
            'recurring_no': ro.recurring_no,
            'title': ro.title,
            'description': ro.description,
            'service_type_id': ro.service_type_id,
            'service_type_name': service_type.name if service_type else None,
            'service_area_id': ro.service_area_id,
            'service_area_name': service_area.full_name() if service_area else None,
            'service_address': ro.service_address,
            'service_latitude': ro.service_latitude,
            'service_longitude': ro.service_longitude,
            'package_id': ro.package_id,
            'package_name': package.name if package else None,
            'frequency_type': ro.frequency_type,
            'frequency_value': ro.frequency_value,
            'week_days': ro.week_days,
            'month_days': ro.month_days,
            'start_time': ro.start_time,
            'duration_hours': ro.duration_hours,
            'start_date': ro.start_date.isoformat() if ro.start_date else None,
            'end_date': ro.end_date.isoformat() if ro.end_date else None,
            'max_occurrences': ro.max_occurrences,
            'generated_count': generated_count,
            'last_generated_at': ro.last_generated_at.isoformat() if ro.last_generated_at else None,
            'next_generation_at': ro.next_generation_at.isoformat() if ro.next_generation_at else None,
            'next_occurrence': next_occurrence.isoformat() if next_occurrence else None,
            'budget_per_order': ro.budget_per_order,
            'payment_method': ro.payment_method,
            'status': ro.status,
            'pause_reason': ro.pause_reason,
            'paused_at': ro.paused_at.isoformat() if ro.paused_at else None,
            'created_at': ro.created_at.isoformat() if ro.created_at else None,
            'generated_orders': generated_orders
        }
    }), 200


@recurring.route('', methods=['POST'])
@jwt_required()
def create_recurring_order():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    data = request.get_json()
    
    required_fields = ['title', 'frequency_type', 'start_time', 'start_date']
    if not all(k in data for k in required_fields):
        return jsonify({
            'success': False,
            'message': '缺少必要的预约信息'
        }), 400
    
    frequency_type = data['frequency_type']
    if frequency_type not in ['daily', 'weekly', 'monthly']:
        return jsonify({
            'success': False,
            'message': '无效的频率类型，可选值: daily, weekly, monthly'
        }), 400
    
    if frequency_type == 'weekly' and not data.get('week_days'):
        return jsonify({
            'success': False,
            'message': '每周预约需要指定星期几'
        }), 400
    
    if frequency_type == 'monthly' and not data.get('month_days'):
        return jsonify({
            'success': False,
            'message': '每月预约需要指定日期'
        }), 400
    
    try:
        start_date = parse_date(data['start_date']).date()
    except:
        return jsonify({
            'success': False,
            'message': '开始日期格式错误'
        }), 400
    
    end_date = None
    if data.get('end_date'):
        try:
            end_date = parse_date(data['end_date']).date()
            if end_date < start_date:
                return jsonify({
                    'success': False,
                    'message': '结束日期不能早于开始日期'
                }), 400
        except:
            return jsonify({
                'success': False,
                'message': '结束日期格式错误'
            }), 400
    
    service_area_id = data.get('service_area_id')
    if service_area_id:
        service_area = ServiceArea.query.get(service_area_id)
        if not service_area:
            return jsonify({
                'success': False,
                'message': '服务区域不存在'
            }), 400
    
    service_type_id = data.get('service_type_id')
    if service_type_id:
        service_type = ServiceType.query.get(service_type_id)
        if not service_type:
            return jsonify({
                'success': False,
                'message': '服务类型不存在'
            }), 400
    
    package_id = data.get('package_id')
    if package_id:
        package = ServicePackage.query.get(package_id)
        if not package or package.user_id != user.id:
            return jsonify({
                'success': False,
                'message': '套餐不存在或无权限使用'
            }), 400
    
    latitude = data.get('latitude')
    longitude = data.get('longitude')
    if latitude is not None or longitude is not None:
        from app.utils import validate_coordinates
        is_valid, error_msg = validate_coordinates(latitude, longitude)
        if not is_valid:
            return jsonify({
                'success': False,
                'message': f'坐标参数错误: {error_msg}'
            }), 400
    
    try:
        ro = RecurringOrder(
            recurring_no=generate_recurring_no(),
            user_id=user.id,
            title=data['title'],
            description=data.get('description', ''),
            service_type_id=service_type_id,
            service_area_id=service_area_id,
            service_address=data.get('service_address', ''),
            service_latitude=latitude,
            service_longitude=longitude,
            package_id=package_id,
            frequency_type=frequency_type,
            frequency_value=data.get('frequency_value', 1),
            week_days=data.get('week_days'),
            month_days=data.get('month_days'),
            start_time=data['start_time'],
            duration_hours=data.get('duration_hours', 2.0),
            start_date=start_date,
            end_date=end_date,
            max_occurrences=data.get('max_occurrences'),
            budget_per_order=data.get('budget_per_order', 0.0),
            payment_method=data.get('payment_method', 'postpaid'),
            status='active'
        )
        
        next_occurrence = calculate_next_occurrence(ro, start_date)
        if next_occurrence:
            ro.next_generation_at = datetime.combine(next_occurrence, datetime.min.time())
        
        db.session.add(ro)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '固定时段预约创建成功',
            'data': {
                'id': ro.id,
                'recurring_no': ro.recurring_no,
                'status': ro.status,
                'next_occurrence': next_occurrence.isoformat() if next_occurrence else None
            }
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'message': f'创建预约失败: {str(e)}'
        }), 500


@recurring.route('/<int:recurring_id>/pause', methods=['POST'])
@jwt_required()
def pause_recurring(recurring_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    ro = RecurringOrder.query.get(recurring_id)
    
    if not ro:
        return jsonify({
            'success': False,
            'message': '重复预约不存在'
        }), 404
    
    if ro.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限操作此预约'
        }), 403
    
    if ro.status != 'active':
        return jsonify({
            'success': False,
            'message': f'预约状态不允许暂停: {ro.status}'
        }), 400
    
    data = request.get_json() or {}
    
    ro.status = 'paused'
    ro.pause_reason = data.get('reason', '')
    ro.paused_at = db.func.now()
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '预约已暂停'
    }), 200


@recurring.route('/<int:recurring_id>/resume', methods=['POST'])
@jwt_required()
def resume_recurring(recurring_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    ro = RecurringOrder.query.get(recurring_id)
    
    if not ro:
        return jsonify({
            'success': False,
            'message': '重复预约不存在'
        }), 404
    
    if ro.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限操作此预约'
        }), 403
    
    if ro.status != 'paused':
        return jsonify({
            'success': False,
            'message': f'预约状态不允许恢复: {ro.status}'
        }), 400
    
    ro.status = 'active'
    ro.pause_reason = None
    ro.paused_at = None
    
    next_occurrence = calculate_next_occurrence(ro)
    if next_occurrence:
        ro.next_generation_at = datetime.combine(next_occurrence, datetime.min.time())
    else:
        ro.status = 'completed'
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '预约已恢复',
        'data': {
            'next_occurrence': next_occurrence.isoformat() if next_occurrence else None
        }
    }), 200


@recurring.route('/<int:recurring_id>/cancel', methods=['POST'])
@jwt_required()
def cancel_recurring(recurring_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    ro = RecurringOrder.query.get(recurring_id)
    
    if not ro:
        return jsonify({
            'success': False,
            'message': '重复预约不存在'
        }), 404
    
    if ro.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限操作此预约'
        }), 403
    
    if ro.status == 'completed':
        return jsonify({
            'success': False,
            'message': '预约已完成，无法取消'
        }), 400
    
    data = request.get_json() or {}
    
    ro.status = 'cancelled'
    ro.pause_reason = data.get('reason', '用户取消')
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '预约已取消'
    }), 200


@recurring.route('/<int:recurring_id>/trigger', methods=['POST'])
@jwt_required()
def trigger_recurring(recurring_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    ro = RecurringOrder.query.get(recurring_id)
    
    if not ro:
        return jsonify({
            'success': False,
            'message': '重复预约不存在'
        }), 404
    
    if ro.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限操作此预约'
        }), 403
    
    if ro.status != 'active':
        return jsonify({
            'success': False,
            'message': f'预约状态不允许生成订单: {ro.status}'
        }), 400
    
    next_occurrence = calculate_next_occurrence(ro)
    if not next_occurrence:
        return jsonify({
            'success': False,
            'message': '没有可生成的订单，预约可能已完成'
        }), 400
    
    order, error = create_order_from_recurring(ro, next_occurrence)
    
    if error:
        return jsonify({
            'success': False,
            'message': error
        }), 400
    
    return jsonify({
        'success': True,
        'message': '订单生成成功',
        'data': {
            'order_id': order.id,
            'order_no': order.order_no,
            'scheduled_date': next_occurrence.isoformat()
        }
    }), 201


@recurring.route('/<int:recurring_id>', methods=['PUT'])
@jwt_required()
def update_recurring(recurring_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    ro = RecurringOrder.query.get(recurring_id)
    
    if not ro:
        return jsonify({
            'success': False,
            'message': '重复预约不存在'
        }), 404
    
    if ro.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限操作此预约'
        }), 403
    
    data = request.get_json()
    
    if 'title' in data:
        ro.title = data['title']
    if 'description' in data:
        ro.description = data['description']
    if 'service_address' in data:
        ro.service_address = data['service_address']
    if 'start_time' in data:
        ro.start_time = data['start_time']
    if 'duration_hours' in data:
        ro.duration_hours = data['duration_hours']
    if 'budget_per_order' in data:
        ro.budget_per_order = data['budget_per_order']
    if 'payment_method' in data:
        ro.payment_method = data['payment_method']
    
    if 'end_date' in data:
        if data['end_date']:
            try:
                end_date = parse_date(data['end_date']).date()
                if ro.start_date and end_date < ro.start_date:
                    return jsonify({
                        'success': False,
                        'message': '结束日期不能早于开始日期'
                    }), 400
                ro.end_date = end_date
            except:
                return jsonify({
                    'success': False,
                    'message': '结束日期格式错误'
                }), 400
        else:
            ro.end_date = None
    
    if 'max_occurrences' in data:
        ro.max_occurrences = data['max_occurrences']
    
    if ro.status == 'active':
        next_occurrence = calculate_next_occurrence(ro)
        if next_occurrence:
            ro.next_generation_at = datetime.combine(next_occurrence, datetime.min.time())
        else:
            ro.status = 'completed'
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '预约更新成功'
    }), 200
