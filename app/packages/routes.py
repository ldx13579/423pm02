from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.packages import packages
from app import db
from app.models import User, WorkerProfile, ServiceType, ServiceArea, ServicePackage, PackageItem, Order
from datetime import datetime
import random
import string


def generate_order_no():
    now = datetime.now()
    random_str = ''.join(random.choices(string.digits, k=6))
    return f"HK{now.strftime('%Y%m%d%H%M%S')}{random_str}"


def check_package_availability(package):
    unavailable_services = []
    for item in package.items:
        service_type = item.service_type
        if not service_type:
            unavailable_services.append(f"服务项 ID:{item.id} 关联的服务类型不存在")
        elif not service_type.is_active:
            unavailable_services.append(f"服务 '{service_type.name}' 已停用")
    
    can_use = (package.is_active and len(unavailable_services) == 0)
    return can_use, unavailable_services


@packages.route('', methods=['GET'])
@jwt_required()
def get_my_packages():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    is_active = request.args.get('is_active', 'true').lower() == 'true'
    
    query = ServicePackage.query.filter_by(user_id=user.id)
    
    if is_active:
        query = query.filter_by(is_active=True)
    
    packages = query.order_by(ServicePackage.sort_order, ServicePackage.created_at.desc()).all()
    
    result = []
    for package in packages:
        total_price = package.calculate_total_price()
        can_use, unavailable_services = check_package_availability(package)
        
        items = []
        for item in package.items:
            service_type = item.service_type
            item_can_use = service_type and service_type.is_active
            items.append({
                'id': item.id,
                'service_type_id': item.service_type_id,
                'service_type_name': service_type.name if service_type else None,
                'service_type_base_price': service_type.base_price if service_type else None,
                'service_type_is_active': service_type.is_active if service_type else False,
                'quantity': item.quantity,
                'duration_hours': item.duration_hours,
                'custom_price': item.custom_price,
                'notes': item.notes,
                'item_price': item.custom_price or (service_type.base_price * item.quantity if service_type else 0.0),
                'can_use': item_can_use
            })
        
        result.append({
            'id': package.id,
            'name': package.name,
            'description': package.description,
            'icon': package.icon,
            'is_default': package.is_default,
            'is_active': package.is_active,
            'can_use': can_use,
            'unavailable_services': unavailable_services,
            'sort_order': package.sort_order,
            'total_price': total_price,
            'items_count': package.items.count(),
            'items': items,
            'created_at': package.created_at.isoformat() if package.created_at else None,
            'updated_at': package.updated_at.isoformat() if package.updated_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200


@packages.route('/<int:package_id>', methods=['GET'])
@jwt_required()
def get_package_detail(package_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    package = ServicePackage.query.get(package_id)
    
    if not package:
        return jsonify({
            'success': False,
            'message': '套餐不存在'
        }), 404
    
    if package.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限查看此套餐'
        }), 403
    
    total_price = package.calculate_total_price()
    can_use, unavailable_services = check_package_availability(package)
    
    items = []
    for item in package.items:
        service_type = item.service_type
        item_can_use = service_type and service_type.is_active
        items.append({
            'id': item.id,
            'service_type_id': item.service_type_id,
            'service_type_name': service_type.name if service_type else None,
            'service_type_base_price': service_type.base_price if service_type else None,
            'service_type_price_unit': service_type.price_unit if service_type else None,
            'service_type_is_active': service_type.is_active if service_type else False,
            'quantity': item.quantity,
            'duration_hours': item.duration_hours,
            'custom_price': item.custom_price,
            'notes': item.notes,
            'item_price': item.custom_price or (service_type.base_price * item.quantity if service_type else 0.0),
            'can_use': item_can_use
        })
    
    return jsonify({
        'success': True,
        'data': {
            'id': package.id,
            'name': package.name,
            'description': package.description,
            'icon': package.icon,
            'is_default': package.is_default,
            'is_active': package.is_active,
            'can_use': can_use,
            'unavailable_services': unavailable_services,
            'sort_order': package.sort_order,
            'total_price': total_price,
            'items_count': len(items),
            'items': items,
            'created_at': package.created_at.isoformat() if package.created_at else None,
            'updated_at': package.updated_at.isoformat() if package.updated_at else None
        }
    }), 200


@packages.route('', methods=['POST'])
@jwt_required()
def create_package():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    data = request.get_json()
    
    if not data.get('name'):
        return jsonify({
            'success': False,
            'message': '套餐名称不能为空'
        }), 400
    
    items_data = data.get('items', [])
    if not items_data:
        return jsonify({
            'success': False,
            'message': '套餐至少需要包含一个服务项目'
        }), 400
    
    unavailable_services = []
    valid_items = []
    for item_data in items_data:
        service_type_id = item_data.get('service_type_id')
        if not service_type_id:
            continue
        
        service_type = ServiceType.query.get(service_type_id)
        if not service_type:
            unavailable_services.append(f"服务类型 ID:{service_type_id} 不存在")
        elif not service_type.is_active:
            unavailable_services.append(f"服务 '{service_type.name}' 已停用")
        else:
            valid_items.append(item_data)
    
    if unavailable_services:
        return jsonify({
            'success': False,
            'message': '包含已停用或不存在的服务类型',
            'data': {
                'unavailable_services': unavailable_services
            }
        }), 400
    
    if not valid_items:
        return jsonify({
            'success': False,
            'message': '套餐至少需要包含一个有效的服务项目'
        }), 400
    
    try:
        package = ServicePackage(
            user_id=user.id,
            name=data['name'],
            description=data.get('description', ''),
            icon=data.get('icon'),
            sort_order=data.get('sort_order', 0)
        )
        db.session.add(package)
        db.session.flush()
        
        for item_data in valid_items:
            service_type_id = item_data.get('service_type_id')
            if not service_type_id:
                continue
            
            service_type = ServiceType.query.get(service_type_id)
            if not service_type:
                continue
            
            item = PackageItem(
                package_id=package.id,
                service_type_id=service_type_id,
                quantity=item_data.get('quantity', 1),
                duration_hours=item_data.get('duration_hours', 1.0),
                custom_price=item_data.get('custom_price'),
                notes=item_data.get('notes', '')
            )
            db.session.add(item)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '套餐创建成功',
            'data': {
                'id': package.id,
                'name': package.name,
                'total_price': package.calculate_total_price()
            }
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'message': f'创建套餐失败: {str(e)}'
        }), 500


@packages.route('/<int:package_id>', methods=['PUT'])
@jwt_required()
def update_package(package_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    package = ServicePackage.query.get(package_id)
    
    if not package:
        return jsonify({
            'success': False,
            'message': '套餐不存在'
        }), 404
    
    if package.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限修改此套餐'
        }), 403
    
    data = request.get_json()
    
    try:
        if 'name' in data:
            package.name = data['name']
        if 'description' in data:
            package.description = data['description']
        if 'icon' in data:
            package.icon = data['icon']
        if 'is_active' in data:
            package.is_active = data['is_active']
        if 'sort_order' in data:
            package.sort_order = data['sort_order']
        
        if 'items' in data:
            items_data = data['items']
            
            existing_items = {item.id: item for item in package.items}
            updated_item_ids = set()
            
            new_items_to_add = []
            unavailable_services = []
            
            for item_data in items_data:
                item_id = item_data.get('id')
                
                if item_id and item_id in existing_items:
                    item = existing_items[item_id]
                    updated_item_ids.add(item_id)
                    
                    if 'quantity' in item_data:
                        item.quantity = item_data['quantity']
                    if 'duration_hours' in item_data:
                        item.duration_hours = item_data['duration_hours']
                    if 'custom_price' in item_data:
                        item.custom_price = item_data['custom_price']
                    if 'notes' in item_data:
                        item.notes = item_data['notes']
                else:
                    service_type_id = item_data.get('service_type_id')
                    if service_type_id:
                        service_type = ServiceType.query.get(service_type_id)
                        if not service_type:
                            unavailable_services.append(f"服务类型 ID:{service_type_id} 不存在")
                        elif not service_type.is_active:
                            unavailable_services.append(f"服务 '{service_type.name}' 已停用")
                        else:
                            new_items_to_add.append(item_data)
            
            if unavailable_services:
                db.session.rollback()
                return jsonify({
                    'success': False,
                    'message': '包含已停用或不存在的服务类型',
                    'data': {
                        'unavailable_services': unavailable_services
                    }
                }), 400
            
            for item_data in new_items_to_add:
                service_type_id = item_data.get('service_type_id')
                if service_type_id:
                    service_type = ServiceType.query.get(service_type_id)
                    if service_type:
                        item = PackageItem(
                            package_id=package.id,
                            service_type_id=service_type_id,
                            quantity=item_data.get('quantity', 1),
                            duration_hours=item_data.get('duration_hours', 1.0),
                            custom_price=item_data.get('custom_price'),
                            notes=item_data.get('notes', '')
                        )
                        db.session.add(item)
            
            for item_id, item in existing_items.items():
                if item_id not in updated_item_ids:
                    db.session.delete(item)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '套餐更新成功',
            'data': {
                'id': package.id,
                'name': package.name,
                'total_price': package.calculate_total_price()
            }
        }), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'message': f'更新套餐失败: {str(e)}'
        }), 500


@packages.route('/<int:package_id>', methods=['DELETE'])
@jwt_required()
def delete_package(package_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    package = ServicePackage.query.get(package_id)
    
    if not package:
        return jsonify({
            'success': False,
            'message': '套餐不存在'
        }), 404
    
    if package.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限删除此套餐'
        }), 403
    
    db.session.delete(package)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '套餐已删除'
    }), 200


@packages.route('/<int:package_id>/create-order', methods=['POST'])
@jwt_required()
def create_order_from_package(package_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    package = ServicePackage.query.get(package_id)
    
    if not package:
        return jsonify({
            'success': False,
            'message': '套餐不存在'
        }), 404
    
    if package.user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限使用此套餐'
        }), 403
    
    if not package.is_active:
        return jsonify({
            'success': False,
            'message': '套餐已停用'
        }), 400
    
    items = list(package.items)
    if not items:
        return jsonify({
            'success': False,
            'message': '套餐没有包含任何服务项目'
        }), 400
    
    unavailable_services = []
    for item in items:
        service_type = item.service_type
        if not service_type:
            unavailable_services.append(f"服务项 ID:{item.id} 关联的服务类型不存在")
        elif not service_type.is_active:
            unavailable_services.append(f"服务 '{service_type.name}' 已停用")
    
    if unavailable_services:
        return jsonify({
            'success': False,
            'message': '套餐中包含已停用的服务',
            'data': {
                'unavailable_services': unavailable_services
            }
        }), 400
    
    data = request.get_json()
    
    required_fields = ['service_address', 'expected_start_time']
    if not all(k in data for k in required_fields):
        return jsonify({
            'success': False,
            'message': '缺少必要的订单信息（服务地址、期望时间）'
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
        from app.utils import validate_coordinates
        is_valid, error_msg = validate_coordinates(latitude, longitude)
        if not is_valid:
            return jsonify({
                'success': False,
                'message': f'坐标参数错误: {error_msg}'
            }), 400
    
    service_area_id = data.get('service_area_id')
    
    total_duration = sum(item.duration_hours for item in items)
    total_price = package.calculate_total_price()
    
    first_service_type = items[0].service_type if items else None
    
    order_no = generate_order_no()
    
    items_description = []
    for item in items:
        st = item.service_type
        if st:
            items_description.append(f"{st.name} x{item.quantity}")
    
    description = f"套餐: {package.name}\n包含服务: {', '.join(items_description)}\n{package.description or ''}"
    
    order = Order(
        order_no=order_no,
        user_id=user.id,
        service_type_id=first_service_type.id if first_service_type else None,
        service_area_id=service_area_id,
        title=f"套餐服务: {package.name}",
        description=description,
        service_address=data['service_address'],
        service_latitude=latitude,
        service_longitude=longitude,
        expected_start_time=expected_start_time,
        expected_duration=int(total_duration) if total_duration >= 1 else 1,
        budget=data.get('budget', total_price),
        total_amount=total_price,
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
            'status': order.status,
            'total_amount': order.total_amount,
            'expected_duration': order.expected_duration
        }
    }), 201
