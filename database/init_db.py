"""
数据库初始化脚本
创建所有表并插入初始数据
"""
import sys
import os
from datetime import datetime, timedelta, date

# 添加父目录到路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask
from config import Config
from database.models import *
import numpy as np
from argparse import ArgumentParser


def create_app():
    """创建Flask应用实例"""
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    return app


def init_database(app):
    """初始化数据库"""
    with app.app_context():
        # 创建所有表
        print("正在创建数据库表...")
        db.create_all()
        print("数据库表创建成功！")

        # 插入初始数据
        insert_initial_data()
        print("初始数据插入成功！")


def insert_initial_data():
    """插入初始数据"""

    # 1. 创建默认用户
    print("创建默认用户...")

    # 管理员
    admin = User(
        username='admin',
        real_name='System Administrator',
        email='admin@factory.com',
        phone='13800000001',
        role='admin',
        department='Management Department'
    )
    admin.set_password('admin123')

    # 维护员
    maintenance1 = User(
        username='maintenance1',
        real_name='Mason Reed',
        email='zhang@factory.com',
        phone='13800000002',
        role='maintenance',
        department='Maintenance Department'
    )
    maintenance1.set_password('main123')

    maintenance2 = User(
        username='maintenance2',
        real_name='Liam Carter',
        email='li@factory.com',
        phone='13800000003',
        role='maintenance',
        department='Maintenance Department'
    )
    maintenance2.set_password('main123')

    # 操作员
    operator1 = User(
        username='operator1',
        real_name='Olivia Parker',
        email='wang@factory.com',
        phone='13800000004',
        role='operator',
        department='Workshop 1'
    )
    operator1.set_password('oper123')

    operator2 = User(
        username='operator2',
        real_name='Ethan Brooks',
        email='zhao@factory.com',
        phone='13800000005',
        role='operator',
        department='Workshop 1'
    )
    operator2.set_password('oper123')

    operator3 = User(
        username='operator3',
        real_name='Noah Bennett',
        email='liu@factory.com',
        phone='13800000006',
        role='operator',
        department='Workshop 2'
    )
    operator3.set_password('oper123')

    db.session.add_all([admin, maintenance1, maintenance2, operator1, operator2, operator3])
    db.session.commit()

    # 2. 创建论坛分区
    print("创建论坛分区...")
    sections = [
        ForumSection(
            section_id='fault',
            name='Equipment Fault Discussion',
            description='Discuss equipment failures and share troubleshooting experience',
            icon='fa-wrench',
            sort_order=1
        ),
        ForumSection(
            section_id='operation',
            name='Operations Experience Sharing',
            description='Share equipment operation tips and practical experience',
            icon='fa-user-cog',
            sort_order=2
        ),
        ForumSection(
            section_id='maintenance',
            name='Maintenance Skills Exchange',
            description='Share maintenance methods, techniques, and lessons learned',
            icon='fa-tools',
            sort_order=3
        ),
        ForumSection(
            section_id='feedback',
            name='Suggestions and Feedback',
            description='Submit suggestions for the system and factory workflows',
            icon='fa-comment-dots',
            sort_order=4
        )
    ]
    db.session.add_all(sections)
    db.session.commit()

    # 3. 创建知识库分类
    print("创建知识库分类...")
    categories = [
        KnowledgeCategory(
            category_id='sop',
            name='Equipment Operation SOP',
            description='Standard operating procedures',
            icon='fa-book',
            sort_order=1,
            view_roles=['admin', 'maintenance', 'operator']
        ),
        KnowledgeCategory(
            category_id='fault_cases',
            name='Fault Case Library',
            description='Historical fault cases and proven resolutions',
            icon='fa-database',
            sort_order=2,
            view_roles=['admin', 'maintenance']
        ),
        KnowledgeCategory(
            category_id='maintenance_guide',
            name='Maintenance Guide',
            description='Equipment maintenance and servicing guidance',
            icon='fa-file-alt',
            sort_order=3,
            view_roles=['admin', 'maintenance']
        ),
        KnowledgeCategory(
            category_id='safety',
            name='Safety Standards',
            description='Safety procedures, rules, and critical precautions',
            icon='fa-shield-alt',
            sort_order=4,
            view_roles=['admin', 'maintenance', 'operator']
        )
    ]
    db.session.add_all(categories)
    db.session.commit()

    # 4. 创建示例设备
    print("创建示例设备...")
    equipment_list = [
        Equipment(
            code='CNC-001',
            name='CNC Lathe 1',
            category='Machine Tools',
            model='CK6140',
            manufacturer='Shenyang Machine Tool',
            workshop='Workshop 1',
            department='Machining Department',
            equipment_type='core',
            standard_params={
                'temperature_max': 60,
                'vibration_max': 5.0,
                'speed_max': 3000,
                'current_max': 15
            },
            warning_thresholds={
                'temperature': 55,
                'vibration': 4.5,
                'speed': 2800,
                'current': 14
            },
            purchase_date=date(2020, 6, 15),
            depreciation_years=10,
            original_value=350000,
            status='normal'
        ),
        Equipment(
            code='CNC-002',
            name='CNC Lathe 2',
            category='Machine Tools',
            model='CK6140',
            manufacturer='Shenyang Machine Tool',
            workshop='Workshop 1',
            department='Machining Department',
            equipment_type='core',
            standard_params={
                'temperature_max': 60,
                'vibration_max': 5.0,
                'speed_max': 3000,
                'current_max': 15
            },
            warning_thresholds={
                'temperature': 55,
                'vibration': 4.5,
                'speed': 2800,
                'current': 14
            },
            purchase_date=date(2021, 3, 20),
            depreciation_years=10,
            original_value=360000,
            status='normal'
        ),
        Equipment(
            code='PRESS-001',
            name='Hydraulic Press 1',
            category='Presses',
            model='Y32-500',
            manufacturer='Hefei Metalforming',
            workshop='Workshop 2',
            department='Stamping Department',
            equipment_type='core',
            standard_params={
                'temperature_max': 70,
                'pressure_max': 500,
                'current_max': 20
            },
            warning_thresholds={
                'temperature': 65,
                'pressure': 480,
                'current': 19
            },
            purchase_date=date(2019, 9, 10),
            depreciation_years=15,
            original_value=800000,
            status='normal'
        ),
        Equipment(
            code='CONV-001',
            name='Conveyor Belt 1',
            category='Conveying Equipment',
            model='DT-500',
            manufacturer='Yangtze Conveying',
            workshop='Workshop 1',
            department='Logistics Department',
            equipment_type='auxiliary',
            standard_params={
                'speed_max': 100,
                'current_max': 5
            },
            warning_thresholds={
                'speed': 95,
                'current': 4.5
            },
            purchase_date=date(2022, 1, 5),
            depreciation_years=8,
            original_value=50000,
            status='normal'
        )
    ]
    db.session.add_all(equipment_list)
    db.session.commit()

    # 5. 创建用户权限
    print("创建用户权限...")
    # 维护员1负责1车间设备
    perm1 = UserPermission(
        user_id=maintenance1.id,
        resource_type='workshop',
        resource_id=1,
        permission_type='maintain'
    )
    # 维护员2负责2车间设备
    perm2 = UserPermission(
        user_id=maintenance2.id,
        resource_type='workshop',
        resource_id=2,
        permission_type='maintain'
    )
    # 操作员1可操作1车间前2台设备
    perm3 = UserPermission(
        user_id=operator1.id,
        resource_type='equipment',
        resource_id=1,
        permission_type='operate'
    )
    perm4 = UserPermission(
        user_id=operator1.id,
        resource_type='equipment',
        resource_id=2,
        permission_type='operate'
    )

    db.session.add_all([perm1, perm2, perm3, perm4])
    db.session.commit()

    # 6. 创建示例物料
    print("创建示例物料...")
    materials = [
        Material(
            code='MAT-001',
            name='Spindle Bearing',
            category='Bearing',
            specification='7210AC',
            unit='pcs',
            stock_quantity=20,
            min_stock=5,
            max_stock=50,
            supplier='SKF Bearings',
            purchase_cycle=7,
            unit_price=450.00
        ),
        Material(
            code='MAT-002',
            name='Hydraulic Oil',
            category='Lubricant',
            specification='HM-46',
            unit='L',
            stock_quantity=200,
            min_stock=50,
            max_stock=500,
            supplier='Shell Lubricants',
            purchase_cycle=15,
            unit_price=35.00
        ),
        Material(
            code='MAT-003',
            name='Seal Ring',
            category='Seal',
            specification='O-Ring-50x3',
            unit='pcs',
            stock_quantity=100,
            min_stock=20,
            max_stock=200,
            supplier='Standard Parts Factory',
            purchase_cycle=5,
            unit_price=8.50
        )
    ]
    db.session.add_all(materials)
    db.session.commit()

    # 7. 插入一些示例监控数据
    print("创建示例监控数据...")
    now = datetime.now()
    for i in range(100):
        for eq in equipment_list:
            data = MonitoringData(
                equipment_id=eq.id,
                temperature=45 + (i % 10) * 0.5,
                vibration=2.0 + (i % 8) * 0.2,
                speed=1500 + (i % 5) * 100,
                current=8 + (i % 6) * 0.5,
                timestamp=now - timedelta(minutes=i*10)
            )
            db.session.add(data)

    db.session.commit()

    # 8. 创建示例知识文章
    print("创建示例知识文章...")
    sop_category = KnowledgeCategory.query.filter_by(category_id='sop').first()
    article1 = KnowledgeArticle(
        category_id=sop_category.id,
        equipment_type='Machine Tools',
        workshop='Workshop 1',
        title='CNC Lathe Standard Operating Procedure',
        content='''## Pre-Operation Checklist

1. Inspect the machine exterior for visible damage
2. Confirm the power supply is stable
3. Verify the cutting tool is mounted securely

## Operating Steps

1. Warm up the machine for 5 minutes
2. Clamp the workpiece
3. Set the machining parameters
4. Start the program
5. Monitor the machining process continuously

## Precautions

- Do not operate above the rated load
- Check coolant condition regularly
- Stop the machine immediately if an abnormal condition appears''',
        content_type='markdown',
        author_id=admin.id,
        reviewer_id=admin.id,
        status='approved',
        published_at=datetime.now()
    )

    safety_category = KnowledgeCategory.query.filter_by(category_id='safety').first()
    article2 = KnowledgeArticle(
        category_id=safety_category.id,
        title='Equipment Operation Safety Standard',
        content='''## Basic Safety Requirements

1. Operators must complete required training
2. Wear the required personal protective equipment
3. Never operate equipment under the influence of alcohol

## Emergency Response

- Know the location of the emergency stop button
- Know where the fire extinguishers are stored
- Know where the first-aid kit is located

## Incident Reporting Process

1. Stop the equipment immediately
2. Protect the scene
3. Report the issue to the supervisor
4. Complete the incident report''',
        content_type='markdown',
        author_id=admin.id,
        reviewer_id=admin.id,
        status='approved',
        published_at=datetime.now()
    )

    db.session.add_all([article1, article2])
    db.session.commit()

    # 9. 创建系统配置
    print("创建系统配置...")
    configs = [
        SystemConfig(
            config_key='data_collection_interval',
            config_value='10',
            config_type='int',
            description='Data collection interval (seconds)'
        ),
        SystemConfig(
            config_key='ai_model_enabled',
            config_value='true',
            config_type='bool',
            description='Whether the AI model is enabled'
        ),
        SystemConfig(
            config_key='auto_backup_time',
            config_value='03:00',
            config_type='string',
            description='Automatic backup time'
        )
    ]
    db.session.add_all(configs)
    db.session.commit()

    print("✓ 所有初始数据创建完成！")


def seed_monitoring_data(app, days=14, interval=10, clear=False):
    with app.app_context():
        eqs = Equipment.query.all()
        if not eqs:
            return
        if clear:
            MonitoringData.query.delete()
            db.session.commit()
        now = datetime.now()
        start = now - timedelta(days=days)
        for eq in eqs:
            rng = np.random.default_rng(eq.id * 9973 + int(start.timestamp()))
            base_temp = float(rng.normal(46.0, 3.0))
            base_vib = float(rng.normal(2.2, 0.5))
            base_speed = float(rng.normal(1600.0 if eq.equipment_type == 'core' else 900.0, 200.0))
            base_current = float(rng.normal(14.0 if eq.equipment_type == 'core' else 9.0, 2.0))
            base_voltage = 380.0 if eq.category != 'Conveying Equipment' else 220.0
            n = int((days * 24 * 60) // interval)
            m = max(2, int(0.03 * n))
            spans = []
            for _ in range(m):
                s = int(rng.integers(0, max(n - 120, 1)))
                l = int(rng.integers(30, 180))
                spans.append((s, l))
            batch = []
            for i in range(n):
                ts = start + timedelta(minutes=i * interval)
                temp = base_temp + float(rng.normal(0.0, 1.0))
                vib = base_vib + float(rng.normal(0.0, 0.3))
                speed = base_speed + float(rng.normal(0.0, 50.0))
                current = base_current + float(rng.normal(0.0, 0.6))
                voltage = base_voltage + float(rng.normal(0.0, 2.0))
                for s, l in spans:
                    if s <= i < s + l:
                        temp += float(rng.uniform(3.0, 8.0))
                        vib += float(rng.uniform(0.8, 1.8))
                        current += float(rng.uniform(1.2, 2.5))
                if eq.category == 'Presses':
                    pressure = float(max(0.0, float(rng.normal(420.0, 30.0))))
                else:
                    pressure = None
                temp = float(max(0.0, temp))
                vib = float(max(0.0, vib))
                speed = float(max(0.0, speed))
                current = float(max(0.0, current))
                voltage = float(max(0.0, voltage))
                batch.append(MonitoringData(equipment_id=eq.id, temperature=temp, vibration=vib, speed=speed, current=current, voltage=voltage, pressure=pressure, timestamp=ts))
                if len(batch) >= 2000:
                    db.session.add_all(batch)
                    db.session.commit()
                    batch = []
            if batch:
                db.session.add_all(batch)
                db.session.commit()
            latest = MonitoringData.query.filter_by(equipment_id=eq.id).order_by(MonitoringData.timestamp.desc()).first()
            if latest:
                eq.current_params = {
                    'temperature': latest.temperature,
                    'vibration': latest.vibration,
                    'speed': latest.speed,
                    'current': latest.current,
                    'voltage': latest.voltage
                }
        db.session.commit()


def print_initial_accounts():
    """打印初始账号信息"""
    print("\n" + "="*60)
    print("初始账号信息：")
    print("="*60)
    print("\n【管理员账号】")
    print("  用户名: admin")
    print("  密码: admin123")
    print("\n【维护员账号】")
    print("  用户名: maintenance1  密码: main123  (负责一车间)")
    print("  用户名: maintenance2  密码: main123  (负责二车间)")
    print("\n【操作员账号】")
    print("  用户名: operator1  密码: oper123  (一车间)")
    print("  用户名: operator2  密码: oper123  (一车间)")
    print("  用户名: operator3  密码: oper123  (二车间)")
    print("\n" + "="*60)


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('--seed-monitoring', action='store_true')
    parser.add_argument('--days', type=int, default=14)
    parser.add_argument('--interval', type=int, default=10)
    parser.add_argument('--clear', action='store_true')
    args = parser.parse_args()
    app = create_app()
    if args.seed_monitoring:
        print("插入监控数据...")
        seed_monitoring_data(app, days=args.days, interval=args.interval, clear=args.clear)
        print("✓ 监控数据插入完成！")
    else:
        init_database(app)
        print_initial_accounts()
        print("\n数据库初始化完成！")
