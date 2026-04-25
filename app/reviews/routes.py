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
