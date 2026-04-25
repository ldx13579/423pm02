import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, db
from app.models import ServiceType, ServiceArea, User, WorkerProfile, utcnow
from app.utils import validate_coordinates

def init_service_types():
    service_types = [
        {'name': '日常保洁', 'description': '家庭日常清洁服务，包括客厅、卧室、厨房、卫生间等区域的清洁', 'base_price': 50.0, 'price_unit': 'hour', 'sort_order': 1},
        {'name': '深度保洁', 'description': '家庭深度清洁服务，包括日常清洁区域加上门窗、家电表面、踢脚线等深度清洁', 'base_price': 80.0, 'price_unit': 'hour', 'sort_order': 2},
        {'name': '开荒保洁', 'description': '新房装修后清洁服务，包括装修垃圾清理、墙面地面清洁、玻璃清洁等', 'base_price': 100.0, 'price_unit': 'hour', 'sort_order': 3},
        {'name': '月嫂服务', 'description': '专业月嫂护理服务，包括产妇护理、新生儿护理、月子餐制作等', 'base_price': 200.0, 'price_unit': 'day', 'sort_order': 4},
        {'name': '育婴师', 'description': '专业育婴师服务，包括婴幼儿日常护理、早教启蒙、辅食制作等', 'base_price': 150.0, 'price_unit': 'day', 'sort_order': 5},
        {'name': '老人护理', 'description': '老人日常护理服务，包括生活照料、健康监测、陪伴聊天等', 'base_price': 100.0, 'price_unit': 'day', 'sort_order': 6},
        {'name': '钟点工', 'description': '临时钟点工服务，可用于做饭、保洁、接送等临时性工作', 'base_price': 40.0, 'price_unit': 'hour', 'sort_order': 7},
        {'name': '家电清洗', 'description': '家电清洗服务，包括空调、洗衣机、冰箱、油烟机等家电的清洁', 'base_price': 80.0, 'price_unit': 'item', 'sort_order': 8},
    ]
    
    for st_data in service_types:
        existing = ServiceType.query.filter_by(name=st_data['name']).first()
        if not existing:
            st = ServiceType(**st_data)
            db.session.add(st)
            print(f'创建服务类型: {st_data["name"]}')
        else:
            print(f'服务类型已存在: {st_data["name"]}')
    
    db.session.commit()

def init_service_areas():
    areas = [
        {'province': '北京市', 'city': '北京市', 'district': '朝阳区', 'address': '北京市朝阳区', 'latitude': 39.92, 'longitude': 116.48},
        {'province': '北京市', 'city': '北京市', 'district': '海淀区', 'address': '北京市海淀区', 'latitude': 39.96, 'longitude': 116.30},
        {'province': '北京市', 'city': '北京市', 'district': '西城区', 'address': '北京市西城区', 'latitude': 39.94, 'longitude': 116.37},
        {'province': '北京市', 'city': '北京市', 'district': '东城区', 'address': '北京市东城区', 'latitude': 39.93, 'longitude': 116.42},
        {'province': '上海市', 'city': '上海市', 'district': '浦东新区', 'address': '上海市浦东新区', 'latitude': 31.23, 'longitude': 121.50},
        {'province': '上海市', 'city': '上海市', 'district': '黄浦区', 'address': '上海市黄浦区', 'latitude': 31.23, 'longitude': 121.48},
        {'province': '广东省', 'city': '广州市', 'district': '天河区', 'address': '广州市天河区', 'latitude': 23.13, 'longitude': 113.35},
        {'province': '广东省', 'city': '深圳市', 'district': '南山区', 'address': '深圳市南山区', 'latitude': 22.54, 'longitude': 113.93},
    ]
    
    valid_areas = []
    for area_data in areas:
        lat = area_data.get('latitude')
        lon = area_data.get('longitude')
        
        is_valid, error_msg = validate_coordinates(lat, lon)
        if not is_valid:
            print(f'[警告] 跳过无效区域 {area_data["province"]} {area_data["city"]} {area_data["district"]}: {error_msg}')
            continue
        
        valid_areas.append(area_data)
    
    for area_data in valid_areas:
        existing = ServiceArea.query.filter_by(
            province=area_data['province'],
            city=area_data['city'],
            district=area_data['district']
        ).first()
        if not existing:
            area = ServiceArea(**area_data)
            db.session.add(area)
            print(f'创建服务区域: {area_data["province"]} {area_data["city"]} {area_data["district"]}')
        else:
            print(f'服务区域已存在: {area_data["province"]} {area_data["city"]} {area_data["district"]}')
    
    db.session.commit()

def init_admin_user():
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@housekeeping.com',
            phone='13800138000',
            real_name='系统管理员',
            role='admin',
            status='active'
        )
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print('创建管理员账户: admin / admin123')
    else:
        print('管理员账户已存在')

def init_test_users():
    test_users = [
        {
            'username': 'test_user',
            'email': 'test@example.com',
            'phone': '13900139001',
            'real_name': '张三',
            'password': '123456',
            'role': 'user'
        },
        {
            'username': 'test_worker',
            'email': 'worker@example.com',
            'phone': '13900139002',
            'real_name': '李四',
            'password': '123456',
            'role': 'worker',
            'worker_profile': {
                'description': '从事家政服务5年，经验丰富，擅长日常保洁和深度保洁。',
                'experience_years': 5,
                'hourly_rate': 50.0,
                'service_areas': [1, 2],
                'service_types': [1, 2],
                'verification_status': 'approved'
            }
        }
    ]
    
    for user_data in test_users:
        existing = User.query.filter_by(username=user_data['username']).first()
        if not existing:
            try:
                user = User(
                    username=user_data['username'],
                    email=user_data['email'],
                    phone=user_data['phone'],
                    real_name=user_data['real_name'],
                    role=user_data['role'],
                    status='active'
                )
                user.set_password(user_data['password'])
                db.session.add(user)
                db.session.flush()
                
                if user_data['role'] == 'worker' and user_data.get('worker_profile'):
                    wp_data = user_data['worker_profile']
                    wp = WorkerProfile(
                        user_id=user.id,
                        description=wp_data['description'],
                        experience_years=wp_data['experience_years'],
                        hourly_rate=wp_data['hourly_rate'],
                        service_areas=wp_data['service_areas'],
                        service_types=wp_data['service_types'],
                        verification_status=wp_data['verification_status'],
                        verified_at=utcnow() if wp_data['verification_status'] == 'approved' else None,
                        is_available=True
                    )
                    db.session.add(wp)
                
                db.session.commit()
                print(f'创建测试用户: {user_data["username"]} / {user_data["password"]}')
            except Exception as e:
                db.session.rollback()
                print(f'[错误] 创建用户 {user_data["username"]} 失败: {str(e)}')
                raise
        else:
            print(f'测试用户已存在: {user_data["username"]}')

if __name__ == '__main__':
    app = create_app('development')
    
    with app.app_context():
        print('=' * 50)
        print('开始初始化数据...')
        print('=' * 50)
        
        print('\n1. 初始化服务类型...')
        init_service_types()
        
        print('\n2. 初始化服务区域...')
        init_service_areas()
        
        print('\n3. 初始化管理员账户...')
        init_admin_user()
        
        print('\n4. 初始化测试用户...')
        init_test_users()
        
        print('\n' + '=' * 50)
        print('数据初始化完成！')
        print('=' * 50)
        print('\n默认账户信息：')
        print('  管理员: admin / admin123')
        print('  普通用户: test_user / 123456')
        print('  家政人员: test_worker / 123456 (已审核)')
