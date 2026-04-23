"""
操作员蓝图
操作员功能模块
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import current_user, login_required
from database.models import db, Equipment, OperationRecord, AnomalyReport, UserPermission, MonitoringData, KnowledgeArticle, FaultRecord, MaintenanceTask, User
from datetime import datetime, timedelta

operator_bp = Blueprint('operator', __name__, url_prefix='/operator')


@operator_bp.route('/dashboard')
@login_required
def dashboard():
    """操作员仪表板"""
    # 获取我负责的设备
    my_permissions = UserPermission.query.filter_by(
        user_id=current_user.id,
        resource_type='equipment',
        permission_type='operate'
    ).all()

    equipment_ids = [p.resource_id for p in my_permissions]
    my_equipment = Equipment.query.filter(Equipment.id.in_(equipment_ids)).all() if equipment_ids else []

    # 今日操作记录
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_operations = OperationRecord.query.filter(
        OperationRecord.operator_id == current_user.id,
        OperationRecord.operation_time >= today_start
    ).count()

    # 待处理异常
    pending_anomalies = AnomalyReport.query.filter_by(
        reporter_id=current_user.id,
        status='pending'
    ).count()

    # 近期操作记录
    recent_operations = OperationRecord.query.filter_by(
        operator_id=current_user.id
    ).order_by(OperationRecord.operation_time.desc()).limit(10).all()

    announcements = KnowledgeArticle.query.filter(
        KnowledgeArticle.title.ilike('%announcement%') |
        KnowledgeArticle.title.ilike('%notice%') |
        KnowledgeArticle.tags.ilike('%announcement%') |
        KnowledgeArticle.tags.ilike('%notice%')
    ).filter_by(status='approved').order_by(KnowledgeArticle.created_at.desc()).limit(5).all()

    return render_template('operator/dashboard.html',
                         my_equipment=my_equipment,
                         today_operations=today_operations,
                         pending_anomalies=pending_anomalies,
                         recent_operations=recent_operations,
                         announcements=announcements)


@operator_bp.route('/equipment')
@login_required
def equipment():
    """我的设备"""
    my_permissions = UserPermission.query.filter_by(
        user_id=current_user.id,
        resource_type='equipment',
        permission_type='operate'
    ).all()

    equipment_ids = [p.resource_id for p in my_permissions]
    equipment_list = Equipment.query.filter(Equipment.id.in_(equipment_ids)).all() if equipment_ids else []

    # 获取每个设备的最新监控数据
    for eq in equipment_list:
        latest = MonitoringData.query.filter_by(
            equipment_id=eq.id
        ).order_by(MonitoringData.timestamp.desc()).first()

        if latest:
            # 动态属性供模板使用
            eq.latest_data = {
                'temperature': latest.temperature,
                'vibration': latest.vibration,
                'speed': latest.speed,
                'current': latest.current,
                'voltage': latest.voltage,
                'timestamp': latest.timestamp.strftime('%Y-%m-%d %H:%M:%S')
            }
        else:
            eq.latest_data = None

    # AJAX请求返回JSON
    if request.args.get('ajax') == '1':
        payload = []
        for eq in equipment_list:
            reason = None
            if eq.status in ('fault',):
                fr = FaultRecord.query.filter_by(equipment_id=eq.id).order_by(FaultRecord.reported_time.desc()).first()
                if fr:
                    if fr.status in ('reported', 'assigned', 'in_progress', 'recurred'):
                        reason = 'Fault is being handled'
                    elif fr.status == 'resolved':
                        reason = 'Fault has been resolved'
                    else:
                        reason = 'Fault detected'
                else:
                    reason = 'Fault detected'
            elif eq.status in ('maintenance', 'maintaining'):
                task = MaintenanceTask.query.filter_by(equipment_id=eq.id).order_by(MaintenanceTask.start_time.desc()).first()
                if not task:
                    task = MaintenanceTask.query.filter_by(equipment_id=eq.id).order_by(MaintenanceTask.scheduled_date.desc()).first()
                if task:
                    if task.status in ('in_progress',):
                        reason = 'Maintenance is in progress'
                    elif task.status in ('pending', 'assigned', 'overdue'):
                        reason = 'Maintenance is pending'
                    elif task.status in ('completed', 'cancelled'):
                        reason = 'Maintenance has been completed'
                    else:
                        reason = 'Maintenance'
                else:
                    reason = 'Maintenance'
            elif eq.status in ('warning',):
                reason = 'Threshold alert triggered'
            elif eq.status in ('offline', 'stopped'):
                reason = 'Equipment is offline'
            else:
                reason = 'Normal'
            item = {
                'id': eq.id,
                'name': eq.name,
                'code': eq.code,
                'status': eq.status,
                'equipment_type': eq.equipment_type,
                'location': getattr(eq, 'location', None),
                'latest_data': eq.latest_data,
                'status_reason': reason
            }
            payload.append(item)
        return jsonify({'success': True, 'equipment': payload})

    return render_template('operator/equipment.html', equipment=equipment_list, equipment_list=equipment_list)


@operator_bp.route('/report-anomaly', methods=['GET', 'POST'])
@login_required
def report_anomaly():
    """异常上报"""
    if request.method == 'POST':
        equipment_id = request.form.get('equipment_id')
        anomaly_type = request.form.get('anomaly_type')
        severity = request.form.get('severity')
        description = request.form.get('description')

        anomaly = AnomalyReport(
            equipment_id=equipment_id,
            reporter_id=current_user.id,
            anomaly_type=anomaly_type,
            severity=severity,
            description=description
        )

        db.session.add(anomaly)
        db.session.commit()

        flash('Anomaly report submitted successfully', 'success')
        return redirect(url_for('operator.dashboard'))

    # 获取我负责的设备
    my_permissions = UserPermission.query.filter_by(
        user_id=current_user.id,
        resource_type='equipment',
        permission_type='operate'
    ).all()

    equipment_ids = [p.resource_id for p in my_permissions]
    equipment_list = Equipment.query.filter(Equipment.id.in_(equipment_ids)).all() if equipment_ids else []

    return render_template('operator/report_anomaly.html', equipment=equipment_list)


@operator_bp.route('/operations')
@login_required
def operations():
    """操作记录"""
    page = request.args.get('page', 1, type=int)
    per_page = 20

    operations = OperationRecord.query.filter_by(
        operator_id=current_user.id
    ).order_by(OperationRecord.operation_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return render_template('operator/operations.html', operations=operations)


@operator_bp.route('/anomalies')
@login_required
def anomalies():
    """异常上报历史"""
    status_filter = request.args.get('status', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    if status_filter not in {'all', 'pending', 'processing', 'resolved'}:
        status_filter = 'all'

    query = AnomalyReport.query.filter_by(reporter_id=current_user.id)

    if status_filter != 'all':
        query = query.filter_by(status=status_filter)

    all_anomalies = AnomalyReport.query.filter_by(reporter_id=current_user.id).all()
    status_counts = {
        'total': len(all_anomalies),
        'pending': sum(1 for item in all_anomalies if item.status == 'pending'),
        'processing': sum(1 for item in all_anomalies if item.status == 'processing'),
        'resolved': sum(1 for item in all_anomalies if item.status == 'resolved'),
    }

    anomalies = query.order_by(AnomalyReport.reported_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return render_template(
        'operator/anomalies.html',
        anomalies=anomalies,
        status_filter=status_filter,
        current_status=status_filter,
        status_counts=status_counts
    )


@operator_bp.route('/sop')
@login_required
def sop():
    """SOP操作指引"""
    # 获取SOP相关的知识库文章
    sop_articles = KnowledgeArticle.query.filter(
        KnowledgeArticle.title.ilike('%sop%') |
        KnowledgeArticle.tags.ilike('%sop%') |
        KnowledgeArticle.title.ilike('%operating procedure%') |
        KnowledgeArticle.title.ilike('%standard operating procedure%')
    ).filter_by(status='approved').order_by(KnowledgeArticle.created_at.desc()).all()

    # 获取安全相关文章
    safety_articles = KnowledgeArticle.query.filter(
        KnowledgeArticle.title.ilike('%safety%') |
        KnowledgeArticle.tags.ilike('%safety%')
    ).filter_by(status='approved').order_by(KnowledgeArticle.created_at.desc()).limit(10).all()

    return render_template('operator/sop.html', sop_articles=sop_articles, safety_articles=safety_articles)


@operator_bp.route('/anomaly_detail/<int:anomaly_id>')
@login_required
def anomaly_detail(anomaly_id):
    """获取异常详情"""
    anomaly = AnomalyReport.query.get_or_404(anomaly_id)

    # 验证权限 - 只能查看自己上报的异常
    if anomaly.reporter_id != current_user.id:
        return jsonify({'success': False, 'message': 'You do not have permission to view this anomaly'}), 403

    # 获取设备信息
    equipment = anomaly.equipment or Equipment.query.get(anomaly.equipment_id)

    # 获取上报者信息
    reporter = anomaly.reporter or User.query.get(anomaly.reporter_id)
    updated_at = anomaly.resolved_time or anomaly.handled_time or anomaly.reported_time

    data = {
        'success': True,
        'anomaly': {
            'id': anomaly.id,
            'equipment_name': equipment.name if equipment else 'Unknown',
            'equipment_id': equipment.code if equipment else 'Unknown',
            'anomaly_type': anomaly.anomaly_type,
            'severity': anomaly.severity,
            'status': anomaly.status,
            'reported_by': anomaly.reporter.username if anomaly.reporter else current_user.username,
            'description': anomaly.description,
            'notes': getattr(anomaly, 'notes', ''),
            'reported_at': anomaly.reported_time.strftime('%Y-%m-%d %H:%M:%S') if anomaly.reported_time else '',
            'updated_at': updated_at.strftime('%Y-%m-%d %H:%M:%S') if updated_at else '',
            'operator_name': reporter.username if reporter else 'Unknown'
        }
    }

    return jsonify(data)


@operator_bp.route('/equipment-history')
@login_required
def equipment_history():
    """设备历史记录"""
    page = request.args.get('page', 1, type=int)
    equipment_id = request.args.get('equipment_id')
    event_type = request.args.get('type')
    per_page = 20

    # 获取我有权限的设备
    my_permissions = UserPermission.query.filter_by(
        user_id=current_user.id,
        resource_type='equipment',
        permission_type='operate'
    ).all()

    equipment_ids = [p.resource_id for p in my_permissions]

    # 构建查询 - 这里需要根据实际数据库结构调整
    history_items = []

    # 1. 获取异常记录
    anomaly_query = AnomalyReport.query.filter(
        AnomalyReport.equipment_id.in_(equipment_ids)
    )

    if equipment_id:
        anomaly_query = anomaly_query.filter_by(equipment_id=equipment_id)

    anomalies = anomaly_query.order_by(AnomalyReport.reported_time.desc()).limit(50).all()

    for anomaly in anomalies:
        equipment = anomaly.equipment or Equipment.query.get(anomaly.equipment_id)
        history_items.append({
            'id': anomaly.id,
            'type': 'anomaly',
            'timestamp': anomaly.reported_time,
            'equipment_name': equipment.name if equipment else 'Unknown',
            'equipment_code': equipment.code if equipment else 'Unknown',
            'description': anomaly.description,
            'severity': anomaly.severity,
            'status': anomaly.status,
            'reported_by': current_user.username  # 简化处理
        })

    # 2. 获取维护记录（如果有权限）
    maintenance_tasks = MaintenanceTask.query.filter(
        MaintenanceTask.equipment_id.in_(equipment_ids)
    )

    if equipment_id:
        maintenance_tasks = maintenance_tasks.filter_by(equipment_id=equipment_id)

    tasks = maintenance_tasks.order_by(MaintenanceTask.start_time.desc()).limit(50).all()

    for task in tasks:
        equipment = Equipment.query.get(task.equipment_id)
        task_timestamp = task.start_time or task.complete_time or task.scheduled_date or task.created_at
        history_items.append({
            'id': task.id,
            'type': 'maintenance',
            'timestamp': task_timestamp,
            'equipment_name': equipment.name if equipment else 'Unknown',
            'equipment_code': equipment.code if equipment else 'Unknown',
            'description': task.description or 'Scheduled maintenance',
            'technician': task.assigned_user.username if getattr(task, 'assigned_user', None) else getattr(task, 'assigned_to', None)
        })

    # 3. 获取参数告警记录（如果有）
    from datetime import datetime, timedelta
    seven_days_ago = datetime.now() - timedelta(days=7)

    monitoring_data = MonitoringData.query.filter(
        MonitoringData.equipment_id.in_(equipment_ids),
        MonitoringData.timestamp >= seven_days_ago
    )

    if equipment_id:
        monitoring_data = monitoring_data.filter_by(equipment_id=equipment_id)

    # 这里需要根据实际的告警逻辑来过滤
    # 暂时获取最近的数据作为示例
    recent_data = monitoring_data.order_by(MonitoringData.timestamp.desc()).limit(50).all()

    for data in recent_data:
        equipment = Equipment.query.get(data.equipment_id)

        # 检查是否有异常参数（这里需要根据实际阈值逻辑判断）
        alerts = []
        if data.temperature and data.temperature > 80:  # 示例阈值
            alerts.append(('temperature', data.temperature, '°C'))
        if data.vibration and data.vibration > 10:  # 示例阈值
            alerts.append(('vibration', data.vibration, 'mm/s'))

        for param_name, param_value, unit in alerts:
            history_items.append({
                'id': data.id,
                'type': 'parameter',
                'timestamp': data.timestamp,
                'equipment_name': equipment.name if equipment else 'Unknown',
                'equipment_code': equipment.code if equipment else 'Unknown',
                'parameter_name': param_name.title(),
                'parameter_value': param_value,
                'unit': unit,
                'alert_message': f'Parameter {param_name} exceeded threshold'
            })

    # 按时间排序
    history_items.sort(key=lambda x: x['timestamp'] or datetime.min, reverse=True)

    # 过滤类型
    if event_type:
        history_items = [item for item in history_items if item['type'] == event_type]

    # 手动分页
    start = (page - 1) * per_page
    end = start + per_page
    paginated_items = history_items[start:end]

    from math import ceil
    total_pages = ceil(len(history_items) / per_page)

    # 构建分页对象（模拟Flask-SQLAlchemy的分页对象）
    class Pagination:
        def __init__(self, page, per_page, total, items):
            self.page = page
            self.per_page = per_page
            self.total = total
            self.items = items
            self.pages = total_pages
            self.has_prev = page > 1
            self.has_next = page < total_pages
            self.prev_num = page - 1 if self.has_prev else None
            self.next_num = page + 1 if self.has_next else None

        def iter_pages(self, left_edge=2, left_current=2, right_current=3, right_edge=2):
            last = 0
            for num in range(1, self.pages + 1):
                if num <= left_edge or \
                   (num > self.page - left_current - 1 and num < self.page + right_current) or \
                   num > self.pages - right_edge:
                    if last + 1 != num:
                        yield None
                    yield num
                    last = num

    pagination = Pagination(page, per_page, len(history_items), paginated_items)

    # 获取设备列表用于筛选
    equipment_list = Equipment.query.filter(Equipment.id.in_(equipment_ids)).all() if equipment_ids else []

    return render_template('operator/equipment_history.html',
                         history_items=paginated_items,
                         pagination=pagination,
                         equipment_list=equipment_list)


@operator_bp.route('/api/equipment/<int:equipment_id>/params')
@login_required
def api_equipment_params(equipment_id):
    """获取设备实时参数API"""
    # 验证权限
    permission = UserPermission.query.filter_by(
        user_id=current_user.id,
        resource_type='equipment',
        resource_id=equipment_id,
        permission_type='operate'
    ).first()

    if not permission:
        return jsonify({'success': False, 'error': 'You do not have permission to access this equipment'}), 403

    equipment = Equipment.query.get_or_404(equipment_id)
    latest_data = MonitoringData.query.filter_by(
        equipment_id=equipment_id
    ).order_by(MonitoringData.timestamp.desc()).first()

    if latest_data:
        return jsonify({
            'success': True,
            'equipment_id': equipment_id,
            'equipment_name': equipment.name,
            'status': equipment.status,
            'params': {
                'temperature': latest_data.temperature,
                'vibration': latest_data.vibration,
                'speed': latest_data.speed,
                'current': latest_data.current,
                'voltage': latest_data.voltage
            },
            'timestamp': latest_data.timestamp.strftime('%Y-%m-%d %H:%M:%S')
        })
    else:
        return jsonify({
            'success': False,
            'error': 'No monitoring data is available'
        })
