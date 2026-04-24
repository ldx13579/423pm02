from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.services import services
from app import db
from app.models import ServiceType, ServiceArea, WorkerProfile
from sqlalchemy import or_

@services.route('/types', methods=['GET'])
def get_service_types():
    service_types = ServiceType.query.filter_by(is_active=True).order_by(ServiceType.sort_order).all()
    
    return jsonify({
        'success': True,
        'data': [{
            'id': st.id,
            'name': st.name,
            'description': st.description,
            'icon': st.icon,
            'base_price': st.base_price,
            'price_unit': st.price_unit
        } for st in service_types]
    }), 200

@services.route('/types/<int:type_id>', methods=['GET'])
def get_service_type(type_id):
    service_type = ServiceType.query.get(type_id)
    
    if not service_type or not service_type.is_active:
        return jsonify({
            'success': False,
            'message': '服务类型不存在'
        }), 404
    
    return jsonify({
        'success': True,
        'data': {
            'id': service_type.id,
            'name': service_type.name,
            'description': service_type.description,
            'icon': service_type.icon,
            'base_price': service_type.base_price,
            'price_unit': service_type.price_unit
        }
    }), 200

@services.route('/areas', methods=['GET'])
def get_service_areas():
    province = request.args.get('province')
    city = request.args.get('city')
    district = request.args.get('district')
    
    query = ServiceArea.query.filter_by(is_active=True)
    
    if province:
        query = query.filter(ServiceArea.province.like(f'%{province}%'))
    if city:
        query = query.filter(ServiceArea.city.like(f'%{city}%'))
    if district:
        query = query.filter(ServiceArea.district.like(f'%{district}%'))
    
    areas = query.all()
    
    return jsonify({
        'success': True,
        'data': [{
            'id': area.id,
            'province': area.province,
            'city': area.city,
            'district': area.district,
            'address': area.address,
            'latitude': area.latitude,
            'longitude': area.longitude,
            'full_name': area.full_name()
        } for area in areas]
    }), 200

@services.route('/search-workers', methods=['GET'])
def search_workers():
    service_type_id = request.args.get('service_type_id', type=int)
    area = request.args.get('area')
    latitude = request.args.get('latitude', type=float)
    longitude = request.args.get('longitude', type=float)
    expected_time = request.args.get('expected_time')
    
    query = WorkerProfile.query.filter_by(
        verification_status='approved',
        is_available=True
    )
    
    if service_type_id:
        query = query.filter(WorkerProfile.service_types.contains([service_type_id]))
    
    if area:
        query = query.filter(WorkerProfile.service_areas.contains([area]))
    
    workers = query.all()
    
    result = []
    for worker in workers:
        user = worker.user
        result.append({
            'id': worker.id,
            'user_id': user.id,
            'username': user.username,
            'real_name': user.real_name,
            'phone': user.phone,
            'description': worker.description,
            'experience_years': worker.experience_years,
            'hourly_rate': worker.hourly_rate,
            'service_areas': worker.service_areas,
            'service_types': worker.service_types,
            'avg_rating': worker.avg_rating,
            'total_orders': worker.total_orders,
            'completed_orders': worker.completed_orders,
            'is_available': worker.is_available
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200

@services.route('/workers/<int:worker_id>', methods=['GET'])
def get_worker_detail(worker_id):
    worker = WorkerProfile.query.get(worker_id)
    
    if not worker:
        return jsonify({
            'success': False,
            'message': '家政人员不存在'
        }), 404
    
    user = worker.user
    
    return jsonify({
        'success': True,
        'data': {
            'id': worker.id,
            'user_id': user.id,
            'username': user.username,
            'real_name': user.real_name,
            'phone': user.phone,
            'description': worker.description,
            'experience_years': worker.experience_years,
            'hourly_rate': worker.hourly_rate,
            'service_areas': worker.service_areas,
            'service_types': worker.service_types,
            'avg_rating': worker.avg_rating,
            'total_orders': worker.total_orders,
            'completed_orders': worker.completed_orders,
            'is_available': worker.is_available,
            'is_verified': worker.is_verified()
        }
    }), 200
