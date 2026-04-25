from flask import request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.reviews import reviews
from app import db
from app.models import User, WorkerProfile, Order, Review
from sqlalchemy import func


@reviews.route('/orders/<int:order_id>/can-review', methods=['GET'])
@jwt_required()
def can_review(order_id):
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
    
    if order.status != 'completed':
        return jsonify({
            'success': True,
            'data': {
                'can_review': False,
                'reason': '订单尚未完成'
            }
        }), 200
    
    existing_review = Review.query.filter_by(
        order_id=order.id,
        from_user_id=user.id
    ).first()
    
    if existing_review:
        return jsonify({
            'success': True,
            'data': {
                'can_review': False,
                'reason': '您已评价过此订单'
            }
        }), 200
    
    review_type = None
    target_user_id = None
    if order.user_id == user.id:
        review_type = 'to_worker'
        if order.assigned_worker_id:
            worker = WorkerProfile.query.get(order.assigned_worker_id)
            target_user_id = worker.user_id if worker else None
    else:
        review_type = 'to_employer'
        target_user_id = order.user_id
    
    return jsonify({
        'success': True,
        'data': {
            'can_review': True,
            'review_type': review_type,
            'target_user_id': target_user_id
        }
    }), 200


@reviews.route('/orders/<int:order_id>', methods=['POST'])
@jwt_required()
def create_review(order_id):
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
    
    if order.status != 'completed':
        return jsonify({
            'success': False,
            'message': '只能评价已完成的订单'
        }), 400
    
    existing_review = Review.query.filter_by(
        order_id=order.id,
        from_user_id=user.id
    ).first()
    
    if existing_review:
        return jsonify({
            'success': False,
            'message': '您已评价过此订单'
        }), 400
    
    data = request.get_json()
    
    rating = data.get('rating')
    if rating is None:
        return jsonify({
            'success': False,
            'message': '请提供评分'
        }), 400
    
    try:
        rating = int(rating)
        if rating < 1 or rating > 5:
            raise ValueError()
    except (TypeError, ValueError):
        return jsonify({
            'success': False,
            'message': '评分必须是1-5之间的整数'
        }), 400
    
    review_type = None
    to_user_id = None
    
    if order.user_id == user.id:
        if not order.assigned_worker_id:
            return jsonify({
                'success': False,
                'message': '该订单没有服务人员，无法评价'
            }), 400
        worker = WorkerProfile.query.get(order.assigned_worker_id)
        if not worker:
            return jsonify({
                'success': False,
                'message': '服务人员不存在'
            }), 404
        review_type = 'to_worker'
        to_user_id = worker.user_id
    elif user.is_worker() and user.worker_profile:
        if order.assigned_worker_id != user.worker_profile.id:
            return jsonify({
                'success': False,
                'message': '无权限评价此订单'
            }), 403
        review_type = 'to_employer'
        to_user_id = order.user_id
    else:
        return jsonify({
            'success': False,
            'message': '无权限评价此订单'
        }), 403
    
    review = Review(
        order_id=order.id,
        from_user_id=user.id,
        to_user_id=to_user_id,
        review_type=review_type,
        rating=rating,
        content=data.get('content', ''),
        tags=data.get('tags'),
        is_anonymous=data.get('is_anonymous', False)
    )
    
    db.session.add(review)
    db.session.commit()
    
    if review_type == 'to_worker' and order.assigned_worker_id:
        worker = WorkerProfile.query.get(order.assigned_worker_id)
        if worker:
            avg_rating = db.session.query(
                func.avg(Review.rating)
            ).filter(
                Review.to_user_id == worker.user_id,
                Review.review_type == 'to_worker',
                Review.is_hidden == False
            ).scalar()
            worker.avg_rating = round(float(avg_rating) if avg_rating else 0.0, 2)
            db.session.commit()
    elif review_type == 'to_employer':
        employer = User.query.get(to_user_id)
        if employer:
            avg_rating = db.session.query(
                func.avg(Review.rating)
            ).filter(
                Review.to_user_id == to_user_id,
                Review.review_type == 'to_employer',
                Review.is_hidden == False
            ).scalar()
            review_count = db.session.query(
                func.count(Review.id)
            ).filter(
                Review.to_user_id == to_user_id,
                Review.review_type == 'to_employer',
                Review.is_hidden == False
            ).scalar()
            employer.avg_employer_rating = round(float(avg_rating) if avg_rating else 0.0, 2)
            employer.employer_review_count = int(review_count) if review_count else 0
            db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '评价成功',
        'data': {
            'id': review.id,
            'rating': review.rating,
            'content': review.content,
            'review_type': review.review_type,
            'created_at': review.created_at.isoformat() if review.created_at else None
        }
    }), 201


@reviews.route('/orders/<int:order_id>', methods=['GET'])
@jwt_required()
def get_order_reviews(order_id):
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
    
    reviews = Review.query.filter_by(
        order_id=order.id,
        is_hidden=False
    ).order_by(Review.created_at.desc()).all()
    
    result = []
    for review in reviews:
        from_user = review.from_user
        result.append({
            'id': review.id,
            'order_id': review.order_id,
            'from_user_id': review.from_user_id,
            'from_user_name': '匿名用户' if review.is_anonymous else (from_user.real_name or from_user.username),
            'to_user_id': review.to_user_id,
            'review_type': review.review_type,
            'rating': review.rating,
            'content': review.content,
            'tags': review.tags,
            'is_anonymous': review.is_anonymous,
            'reply_content': review.reply_content,
            'replied_at': review.replied_at.isoformat() if review.replied_at else None,
            'created_at': review.created_at.isoformat() if review.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': result,
        'total': len(result)
    }), 200


@reviews.route('/user/<int:user_id>', methods=['GET'])
@jwt_required()
def get_user_reviews(user_id):
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    review_type = request.args.get('type', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    query = Review.query.filter_by(
        to_user_id=user.id,
        is_hidden=False
    )
    
    if review_type in ['to_worker', 'to_employer']:
        query = query.filter_by(review_type=review_type)
    
    pagination = query.order_by(Review.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    avg_rating = db.session.query(
        func.avg(Review.rating)
    ).filter(
        Review.to_user_id == user.id,
        Review.is_hidden == False
    ).scalar()
    
    rating_distribution = db.session.query(
        Review.rating,
        func.count(Review.id)
    ).filter(
        Review.to_user_id == user.id,
        Review.is_hidden == False
    ).group_by(Review.rating).all()
    
    rating_counts = {str(r): c for r, c in rating_distribution}
    for i in range(1, 6):
        if str(i) not in rating_counts:
            rating_counts[str(i)] = 0
    
    result = []
    for review in pagination.items:
        from_user = review.from_user
        result.append({
            'id': review.id,
            'order_id': review.order_id,
            'from_user_id': review.from_user_id,
            'from_user_name': '匿名用户' if review.is_anonymous else (from_user.real_name or from_user.username),
            'review_type': review.review_type,
            'rating': review.rating,
            'content': review.content,
            'tags': review.tags,
            'is_anonymous': review.is_anonymous,
            'reply_content': review.reply_content,
            'replied_at': review.replied_at.isoformat() if review.replied_at else None,
            'created_at': review.created_at.isoformat() if review.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': {
            'reviews': result,
            'pagination': {
                'page': pagination.page,
                'per_page': pagination.per_page,
                'total': pagination.total,
                'pages': pagination.pages
            },
            'summary': {
                'avg_rating': round(float(avg_rating) if avg_rating else 0.0, 2),
                'total_reviews': pagination.total,
                'rating_distribution': rating_counts
            }
        }
    }), 200


@reviews.route('/<int:review_id>/reply', methods=['POST'])
@jwt_required()
def reply_review(review_id):
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    review = Review.query.get(review_id)
    
    if not review:
        return jsonify({
            'success': False,
            'message': '评价不存在'
        }), 404
    
    if review.to_user_id != user.id:
        return jsonify({
            'success': False,
            'message': '无权限回复此评价'
        }), 403
    
    if review.reply_content:
        return jsonify({
            'success': False,
            'message': '已回复过此评价'
        }), 400
    
    data = request.get_json()
    reply_content = data.get('content', '').strip()
    
    if not reply_content:
        return jsonify({
            'success': False,
            'message': '回复内容不能为空'
        }), 400
    
    review.reply_content = reply_content
    review.replied_at = db.func.now()
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '回复成功',
        'data': {
            'id': review.id,
            'reply_content': review.reply_content,
            'replied_at': review.replied_at.isoformat() if review.replied_at else None
        }
    }), 200


@reviews.route('/my-reviews', methods=['GET'])
@jwt_required()
def get_my_reviews():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    review_direction = request.args.get('direction', 'received')
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    if review_direction == 'sent':
        query = Review.query.filter_by(from_user_id=user.id)
    else:
        query = Review.query.filter_by(to_user_id=user.id, is_hidden=False)
    
    pagination = query.order_by(Review.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    result = []
    for review in pagination.items:
        from_user = review.from_user
        to_user = review.to_user
        result.append({
            'id': review.id,
            'order_id': review.order_id,
            'from_user_id': review.from_user_id,
            'from_user_name': '匿名用户' if review.is_anonymous else (from_user.real_name or from_user.username),
            'to_user_id': review.to_user_id,
            'to_user_name': to_user.real_name or to_user.username,
            'review_type': review.review_type,
            'rating': review.rating,
            'content': review.content,
            'tags': review.tags,
            'is_anonymous': review.is_anonymous,
            'reply_content': review.reply_content,
            'replied_at': review.replied_at.isoformat() if review.replied_at else None,
            'created_at': review.created_at.isoformat() if review.created_at else None
        })
    
    return jsonify({
        'success': True,
        'data': {
            'reviews': result,
            'pagination': {
                'page': pagination.page,
                'per_page': pagination.per_page,
                'total': pagination.total,
                'pages': pagination.pages
            }
        }
    }), 200


@reviews.route('/pending-to-review', methods=['GET'])
@jwt_required()
def get_pending_to_review():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    is_worker = user.is_worker()
    worker_profile = user.worker_profile if is_worker else None
    
    if is_worker and not worker_profile:
        return jsonify({
            'success': False,
            'message': '家政人员资料不存在'
        }), 404
    
    from sqlalchemy import and_
    
    if is_worker:
        orders = Order.query.filter(
            Order.assigned_worker_id == worker_profile.id,
            Order.status == 'completed'
        ).all()
    else:
        orders = Order.query.filter(
            Order.user_id == user.id,
            Order.status == 'completed'
        ).all()
    
    pending_orders = []
    for order in orders:
        has_reviewed = Review.query.filter_by(
            order_id=order.id,
            from_user_id=user.id
        ).first()
        
        if not has_reviewed:
            service_type = order.service_type
            if is_worker:
                employer = order.user
                other_user_info = {
                    'user_id': employer.id,
                    'user_name': employer.real_name or employer.username,
                    'user_phone': employer.phone,
                    'avg_rating': employer.avg_employer_rating,
                    'review_count': employer.employer_review_count
                }
                review_type = 'to_employer'
            else:
                worker = None
                if order.assigned_worker_id:
                    worker = WorkerProfile.query.get(order.assigned_worker_id)
                other_user_info = {
                    'worker_id': worker.id if worker else None,
                    'user_name': worker.user.real_name or worker.user.username if worker and worker.user else None,
                    'user_phone': worker.user.phone if worker and worker.user else None,
                    'avg_rating': worker.avg_rating if worker else 0.0,
                    'review_count': worker.review_count if worker else 0
                }
                review_type = 'to_worker'
            
            pending_orders.append({
                'order_id': order.id,
                'order_no': order.order_no,
                'title': order.title,
                'service_type_name': service_type.name if service_type else None,
                'service_address': order.service_address,
                'actual_start_time': order.actual_start_time.isoformat() if order.actual_start_time else None,
                'actual_end_time': order.actual_end_time.isoformat() if order.actual_end_time else None,
                'total_amount': order.total_amount,
                'other_user_info': other_user_info,
                'review_type': review_type,
                'can_review': True
            })
    
    return jsonify({
        'success': True,
        'data': {
            'pending_orders': pending_orders,
            'total': len(pending_orders)
        }
    }), 200


@reviews.route('/tags', methods=['GET'])
@jwt_required()
def get_review_tags():
    review_type = request.args.get('type', 'to_worker')
    
    worker_tags = [
        {'id': 'punctual', 'name': '准时到达', 'category': 'timeliness'},
        {'id': 'clean', 'name': '打扫干净', 'category': 'quality'},
        {'id': 'professional', 'name': '专业高效', 'category': 'quality'},
        {'id': 'friendly', 'name': '态度友好', 'category': 'attitude'},
        {'id': 'careful', 'name': '细致周到', 'category': 'quality'},
        {'id': 'fast', 'name': '速度快', 'category': 'efficiency'},
        {'id': 'recommend', 'name': '值得推荐', 'category': 'overall'}
    ]
    
    employer_tags = [
        {'id': 'friendly', 'name': '雇主友好', 'category': 'attitude'},
        {'id': 'clear_requirements', 'name': '要求明确', 'category': 'communication'},
        {'id': 'respectful', 'name': '尊重他人', 'category': 'attitude'},
        {'id': 'timely_payment', 'name': '及时付款', 'category': 'payment'},
        {'id': 'good_environment', 'name': '环境良好', 'category': 'environment'},
        {'id': 'easy_communication', 'name': '沟通顺畅', 'category': 'communication'},
        {'id': 'recommend', 'name': '值得合作', 'category': 'overall'}
    ]
    
    if review_type == 'to_employer':
        tags = employer_tags
    else:
        tags = worker_tags
    
    return jsonify({
        'success': True,
        'data': {
            'review_type': review_type,
            'tags': tags
        }
    }), 200


@reviews.route('/employer/<int:user_id>/credit', methods=['GET'])
@jwt_required()
def get_employer_credit(user_id):
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({
            'success': False,
            'message': '用户不存在'
        }), 404
    
    reviews = Review.query.filter_by(
        to_user_id=user.id,
        review_type='to_employer',
        is_hidden=False
    ).order_by(Review.created_at.desc()).limit(10).all()
    
    review_stats = db.session.query(
        func.avg(Review.rating).label('avg_rating'),
        func.count(Review.id).label('total_count'),
        func.sum(func.case((Review.rating == 5, 1), else_=0)).label('five_star_count'),
        func.sum(func.case((Review.rating == 4, 1), else_=0)).label('four_star_count'),
        func.sum(func.case((Review.rating == 3, 1), else_=0)).label('three_star_count'),
        func.sum(func.case((Review.rating == 2, 1), else_=0)).label('two_star_count'),
        func.sum(func.case((Review.rating == 1, 1), else_=0)).label('one_star_count')
    ).filter(
        Review.to_user_id == user.id,
        Review.review_type == 'to_employer',
        Review.is_hidden == False
    ).first()
    
    result_reviews = []
    for review in reviews:
        from_user = review.from_user
        result_reviews.append({
            'id': review.id,
            'order_id': review.order_id,
            'from_user_id': review.from_user_id,
            'from_user_name': from_user.real_name or from_user.username if from_user else None,
            'rating': review.rating,
            'content': review.content,
            'tags': review.tags,
            'reply_content': review.reply_content,
            'replied_at': review.replied_at.isoformat() if review.replied_at else None,
            'created_at': review.created_at.isoformat() if review.created_at else None
        })
    
    stats = review_stats._asdict() if review_stats else {}
    
    return jsonify({
        'success': True,
        'data': {
            'user_id': user.id,
            'user_name': user.real_name or user.username,
            'avg_employer_rating': user.avg_employer_rating,
            'employer_review_count': user.employer_review_count,
            'rating_distribution': {
                '5': int(stats.get('five_star_count', 0)),
                '4': int(stats.get('four_star_count', 0)),
                '3': int(stats.get('three_star_count', 0)),
                '2': int(stats.get('two_star_count', 0)),
                '1': int(stats.get('one_star_count', 0))
            },
            'recent_reviews': result_reviews
        }
    }), 200
