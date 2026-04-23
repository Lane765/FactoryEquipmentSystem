"""
维护员蓝图
维护员功能模块
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask import Response
from flask_login import current_user, login_required
from database.models import db, Equipment, MaintenanceTask, FaultRecord, MonitoringData
from utils.decorators import maintenance_required
from utils.ml_utils import get_model_instance, check_equipment_status
from utils.ai_utils import get_ai_client
from datetime import datetime, timedelta

maintenance_bp = Blueprint('maintenance', __name__, url_prefix='/maintenance')
OPEN_TASK_STATUSES = {'pending', 'assigned', 'in_progress', 'overdue'}
FAULT_FILTER_STATUSES = {'reported', 'assigned', 'in_progress', 'resolved', 'recurred'}


def _clean_form_value(value):
    if value is None:
        return None
    value = value.strip()
    return value or None


def _parse_task_date(value):
    value = _clean_form_value(value)
    if not value:
        return None
    return datetime.strptime(value, '%Y-%m-%d')


def _build_task_title(equipment, task_type):
    equipment_label = equipment.code if equipment else 'Unknown'
    task_label = task_type or 'Maintenance Task'
    return f'{task_label} - {equipment_label}'


def _task_reference_time(task):
    return task.start_time or task.scheduled_date or task.created_at or datetime.min


def _is_open_task(task):
    return task.status in OPEN_TASK_STATUSES


def _select_preferred_open_task(task_group):
    return sorted(
        task_group,
        key=lambda task: (
            task.status == 'in_progress',
            task.status == 'pending',
            task.status == 'assigned',
            task.status == 'overdue',
            _task_reference_time(task),
            task.id or 0,
        ),
        reverse=True
    )[0]


def _collapse_task_rows(task_rows):
    grouped_open_tasks = {}
    for task in task_rows:
        if _is_open_task(task):
            grouped_open_tasks.setdefault((task.equipment_id, task.assigned_to), []).append(task)

    preferred_ids = {
        _select_preferred_open_task(task_group).id
        for task_group in grouped_open_tasks.values()
    }

    return [
        task for task in task_rows
        if not _is_open_task(task) or task.id in preferred_ids
    ]


def _paginate_task_rows(task_rows, page, per_page):
    total = len(task_rows)
    start = max(page - 1, 0) * per_page
    end = start + per_page
    items = task_rows[start:end]
    total_pages = (total + per_page - 1) // per_page if total else 0

    class Pagination:
        def __init__(self, page, per_page, total, items, pages):
            self.page = page
            self.per_page = per_page
            self.total = total
            self.items = items
            self.pages = pages
            self.has_prev = page > 1
            self.has_next = page < pages
            self.prev_num = page - 1 if self.has_prev else None
            self.next_num = page + 1 if self.has_next else None

        def iter_pages(self, left_edge=2, left_current=2, right_current=3, right_edge=2):
            if self.pages <= 0:
                return

            last = 0
            for num in range(1, self.pages + 1):
                if (
                    num <= left_edge
                    or (num > self.page - left_current - 1 and num < self.page + right_current)
                    or num > self.pages - right_edge
                ):
                    if last + 1 != num:
                        yield None
                    yield num
                    last = num

    return Pagination(page, per_page, total, items, total_pages)


def _find_open_task(equipment_id, assigned_to):
    open_tasks = MaintenanceTask.query.filter(
        MaintenanceTask.equipment_id == equipment_id,
        MaintenanceTask.assigned_to == assigned_to,
        MaintenanceTask.status.in_(OPEN_TASK_STATUSES)
    ).all()
    if not open_tasks:
        return None
    return _select_preferred_open_task(open_tasks)


def _equipment_query(workshop=None, equipment_type=None):
    query = Equipment.query
    workshop = _clean_form_value(workshop)
    equipment_type = _clean_form_value(equipment_type)

    if workshop and workshop != 'all':
        query = query.filter(Equipment.workshop == workshop)
    if equipment_type and equipment_type != 'all':
        query = query.filter(Equipment.equipment_type == equipment_type)
    return query


def _update_equipment_live_state(equipment):
    latest_data = MonitoringData.query.filter_by(
        equipment_id=equipment.id
    ).order_by(MonitoringData.timestamp.desc()).first()

    if latest_data:
        equipment.current_params = {
            'temperature': latest_data.temperature,
            'vibration': latest_data.vibration,
            'speed': latest_data.speed,
            'current': latest_data.current,
            'voltage': latest_data.voltage
        }
        status_check = check_equipment_status(equipment)
        if status_check['status'] == 'normal':
            equipment.status = 'normal'
        elif status_check['status'] not in {'unknown', None}:
            equipment.status = status_check['status']

    default_keys = ['temperature', 'vibration', 'speed', 'current', 'voltage']
    if not equipment.current_params:
        equipment.current_params = {}
    for key in default_keys:
        equipment.current_params.setdefault(key, None)
    if not equipment.warning_thresholds:
        equipment.warning_thresholds = {}


def _refresh_equipment_snapshots(equipment_list):
    for equipment in equipment_list:
        _update_equipment_live_state(equipment)
    db.session.commit()
    return equipment_list


def _equipment_status_reason(equipment):
    if equipment.status == 'fault':
        return 'Fault confirmed on this equipment'
    if equipment.status == 'warning':
        return 'One or more monitored parameters exceeded warning thresholds'
    if equipment.status == 'maintenance':
        return 'Equipment is currently under maintenance'
    return 'Operating within expected limits'


def _serialize_equipment_snapshot(equipment):
    return {
        'id': equipment.id,
        'name': equipment.name,
        'code': equipment.code,
        'status': equipment.status,
        'workshop': equipment.workshop,
        'equipment_type': equipment.equipment_type or 'unknown',
        'current_params': equipment.current_params or {},
        'warning_thresholds': equipment.warning_thresholds or {},
        'status_reason': _equipment_status_reason(equipment)
    }


@maintenance_bp.route('/dashboard')
@login_required
@maintenance_required
def dashboard():
    """维护员仪表板"""
    # 我的待办任务
    my_tasks = MaintenanceTask.query.filter_by(
        assigned_to=current_user.id,
        status='in_progress'
    ).order_by(MaintenanceTask.scheduled_date).all()

    # 待处理故障
    pending_faults = FaultRecord.query.filter_by(
        handled_by=current_user.id,
        status='assigned'
    ).order_by(FaultRecord.reported_time.desc()).all()

    # 预警设备
    warning_equipment = Equipment.query.filter_by(status='warning').all()

    # 本周完成任务数
    week_start = datetime.now() - timedelta(days=7)
    week_completed = MaintenanceTask.query.filter(
        MaintenanceTask.assigned_to == current_user.id,
        MaintenanceTask.status == 'completed',
        MaintenanceTask.complete_time >= week_start
    ).count()

    return render_template('maintenance/dashboard.html',
                         my_tasks=my_tasks,
                         pending_faults=pending_faults,
                         warning_equipment=warning_equipment,
                         week_completed=week_completed)


@maintenance_bp.route('/tasks')
@login_required
@maintenance_required
def tasks():
    """维保任务列表"""
    status = request.args.get('status', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    query = MaintenanceTask.query.filter_by(assigned_to=current_user.id)

    if status != 'all':
        query = query.filter_by(status=status)

    task_rows = query.order_by(
        MaintenanceTask.scheduled_date.desc(),
        MaintenanceTask.created_at.desc(),
        MaintenanceTask.id.desc()
    ).all()
    visible_tasks = _collapse_task_rows(task_rows)
    tasks = _paginate_task_rows(
        visible_tasks,
        page=page,
        per_page=per_page
    )

    return render_template('maintenance/tasks.html', tasks=tasks, status=status)


@maintenance_bp.route('/tasks/create', methods=['GET', 'POST'])
@login_required
@maintenance_required
def create_task():
    """创建维保任务"""
    if request.method == 'POST':
        if request.is_json:
            data = request.get_json() or {}
            equipment_id = data.get('equipment_id')
            try:
                equipment_id = int(equipment_id) if equipment_id is not None else None
            except (TypeError, ValueError):
                equipment_id = None
            task_type = _clean_form_value(data.get('task_type')) or 'Preventive Maintenance'
            priority = _clean_form_value(data.get('priority')) or 'high'
            description = _clean_form_value(data.get('description')) or 'Created from predictive maintenance recommendation'

            equipment = Equipment.query.get(equipment_id) if equipment_id else None
            if not equipment:
                return jsonify({'success': False, 'error': 'Equipment not found'})

            try:
                scheduled_date = _parse_task_date(data.get('scheduled_date')) or datetime.now()
            except ValueError:
                return jsonify({'success': False, 'error': 'Scheduled date is invalid'})

            existing_task = _find_open_task(equipment_id, current_user.id)
            if existing_task:
                return jsonify({'success': True, 'task_id': existing_task.id, 'existing': True})

            task = MaintenanceTask(
                equipment_id=equipment_id,
                task_type=task_type,
                priority=priority,
                scheduled_date=scheduled_date,
                assigned_to=current_user.id,
                created_by=current_user.id,
                status='pending',
                title=_build_task_title(equipment, task_type),
                description=description
            )

            db.session.add(task)
            db.session.commit()

            return jsonify({'success': True, 'task_id': task.id})

        equipment_id = request.form.get('equipment_id', type=int)
        task_type = _clean_form_value(request.form.get('task_type'))
        priority = _clean_form_value(request.form.get('priority'))
        description = _clean_form_value(request.form.get('description'))

        equipment = Equipment.query.get(equipment_id) if equipment_id else None
        if not equipment or not task_type or not priority:
            flash('Please complete all required fields', 'danger')
            return redirect(url_for('maintenance.create_task', equipment_id=equipment_id))

        try:
            scheduled_date = _parse_task_date(request.form.get('scheduled_date'))
        except ValueError:
            flash('Scheduled date is invalid', 'danger')
            return redirect(url_for('maintenance.create_task', equipment_id=equipment_id))

        if not scheduled_date:
            flash('Scheduled date is required', 'danger')
            return redirect(url_for('maintenance.create_task', equipment_id=equipment_id))

        existing_task = _find_open_task(equipment_id, current_user.id)
        if existing_task:
            flash('An open task for this equipment already exists', 'warning')
            return redirect(url_for('maintenance.execute_task', task_id=existing_task.id))

        task = MaintenanceTask(
            equipment_id=equipment_id,
            task_type=task_type,
            priority=priority,
            scheduled_date=scheduled_date,
            assigned_to=current_user.id,
            created_by=current_user.id,
            status='pending',
            title=_build_task_title(equipment, task_type),
            description=description
        )

        db.session.add(task)
        db.session.commit()

        flash('Maintenance task created successfully', 'success')
        return redirect(url_for('maintenance.tasks'))

    equipment_list = Equipment.query.order_by(Equipment.code).all()
    selected_equipment_id = request.args.get('equipment_id', type=int)
    return render_template(
        'maintenance/task_form.html',
        task=None,
        equipment_list=equipment_list,
        selected_equipment_id=selected_equipment_id
    )


@maintenance_bp.route('/tasks/<int:task_id>/edit', methods=['GET', 'POST'])
@login_required
@maintenance_required
def edit_task(task_id):
    """编辑维保任务"""
    task = MaintenanceTask.query.get_or_404(task_id)

    # 验证任务是否分配给当前用户
    if task.assigned_to != current_user.id:
        flash('You do not have permission to edit this task', 'danger')
        return redirect(url_for('maintenance.tasks'))

    if task.status in ['in_progress', 'completed']:
        flash('Tasks that are in progress or completed cannot be edited', 'warning')
        return redirect(url_for('maintenance.tasks'))

    if request.method == 'POST':
        equipment_id = request.form.get('equipment_id', type=int)
        task_type = _clean_form_value(request.form.get('task_type'))
        priority = _clean_form_value(request.form.get('priority'))
        description = _clean_form_value(request.form.get('description'))
        equipment = Equipment.query.get(equipment_id) if equipment_id else None

        if not equipment or not task_type or not priority:
            flash('Please complete all required fields', 'danger')
            return redirect(url_for('maintenance.edit_task', task_id=task.id))

        task.equipment_id = equipment_id
        task.task_type = task_type
        task.priority = priority
        try:
            parsed_date = _parse_task_date(request.form.get('scheduled_date'))
            if parsed_date:
                task.scheduled_date = parsed_date
            else:
                flash('Scheduled date is required', 'danger')
                return redirect(url_for('maintenance.edit_task', task_id=task.id))
        except ValueError:
            flash('Scheduled date is invalid', 'danger')
            return redirect(url_for('maintenance.edit_task', task_id=task.id))
        task.description = description
        task.title = _build_task_title(equipment, task_type)

        db.session.commit()

        flash('Maintenance task updated successfully', 'success')
        return redirect(url_for('maintenance.tasks'))

    equipment_list = Equipment.query.order_by(Equipment.code).all()
    return render_template(
        'maintenance/task_form.html',
        task=task,
        equipment_list=equipment_list,
        selected_equipment_id=task.equipment_id
    )


@maintenance_bp.route('/tasks/<int:task_id>/execute', methods=['GET', 'POST'])
@login_required
@maintenance_required
def execute_task(task_id):
    """执行维保任务"""
    task = MaintenanceTask.query.get_or_404(task_id)

    # 验证任务是否分配给当前用户
    if task.assigned_to != current_user.id:
        flash('You do not have permission to execute this task', 'danger')
        return redirect(url_for('maintenance.tasks'))

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'start':
            task.status = 'in_progress'
            task.start_time = datetime.now()
            flash('Task execution has started', 'info')

        elif action == 'complete':
            task.status = 'completed'
            task.complete_time = datetime.now()
            task.work_hours = request.form.get('work_hours', type=float)
            task.maintenance_notes = _clean_form_value(request.form.get('maintenance_notes'))
            task.materials_used = _clean_form_value(request.form.get('materials_used'))
            flash('Task completed successfully', 'success')

        elif action == 'cancel':
            task.status = 'cancelled'
            task.maintenance_notes = _clean_form_value(request.form.get('cancel_reason'))
            flash('Task was cancelled', 'warning')

        db.session.commit()
        return redirect(url_for('maintenance.tasks'))

    return render_template('maintenance/task_execute.html', task=task)


@maintenance_bp.route('/tasks/<int:task_id>/delete', methods=['POST'])
@login_required
@maintenance_required
def delete_task(task_id):
    """删除维保任务"""
    task = MaintenanceTask.query.get_or_404(task_id)

    if task.assigned_to != current_user.id:
        return jsonify({'success': False, 'error': 'You do not have permission to delete this task'})

    if task.status in ['in_progress', 'completed']:
        return jsonify({'success': False, 'error': 'Tasks that are in progress or completed cannot be deleted'})

    db.session.delete(task)
    db.session.commit()

    return jsonify({'success': True, 'message': 'Task deleted successfully'})


@maintenance_bp.route('/faults')
@login_required
@maintenance_required
def faults():
    """故障处理"""
    status_filter = request.args.get('status', 'all')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    query = FaultRecord.query.filter_by(handled_by=current_user.id)

    if status_filter not in FAULT_FILTER_STATUSES and status_filter != 'all':
        status_filter = 'all'

    if status_filter != 'all':
        query = query.filter_by(status=status_filter)

    faults = query.order_by(
        FaultRecord.reported_time.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)

    return render_template('maintenance/faults.html', faults=faults, status_filter=status_filter)


@maintenance_bp.route('/faults/<int:fault_id>/handle', methods=['GET', 'POST'])
@login_required
@maintenance_required
def handle_fault(fault_id):
    """处理故障"""
    fault = FaultRecord.query.get_or_404(fault_id)

    # 验证故障是否分配给当前用户
    if fault.handled_by != current_user.id:
        flash('You do not have permission to handle this fault', 'danger')
        return redirect(url_for('maintenance.faults'))

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'start':
            fault.status = 'in_progress'
            fault.handle_time = fault.handle_time or datetime.now()
            flash('Fault handling has started', 'info')

        elif action == 'resolve':
            solution = _clean_form_value(request.form.get('solution'))
            if not solution:
                flash('Solution details are required to resolve a fault', 'danger')
                return redirect(url_for('maintenance.handle_fault', fault_id=fault.id))

            repair_cost = request.form.get('cost', type=float)
            parts_replaced = _clean_form_value(request.form.get('parts_replaced'))
            fault.status = 'resolved'
            fault.handle_time = fault.handle_time or datetime.now()
            if repair_cost is not None:
                solution = f'{solution}\n\nEstimated repair cost: {repair_cost:.2f} USD'
            fault.solution = solution
            fault.parts_replaced = parts_replaced

            if fault.equipment:
                fault.equipment.status = 'normal'

            flash('Fault resolved successfully', 'success')

        elif action == 'recur':
            fault.status = 'recurred'
            if fault.equipment:
                fault.equipment.status = 'fault'
            flash('Fault has been marked as recurred', 'warning')
        else:
            flash('Unsupported fault action', 'danger')
            return redirect(url_for('maintenance.handle_fault', fault_id=fault.id))

        db.session.commit()
        return redirect(url_for('maintenance.faults'))

    return render_template('maintenance/fault_handle.html', fault=fault)


@maintenance_bp.route('/monitor')
@login_required
@maintenance_required
def monitor():
    """设备监控"""
    equipment_list = Equipment.query.order_by(Equipment.code).all()
    _refresh_equipment_snapshots(equipment_list)

    workshops = sorted({item.workshop for item in equipment_list if item.workshop})
    equipment_types = sorted({item.equipment_type for item in equipment_list if item.equipment_type})

    return render_template(
        'maintenance/monitor.html',
        equipment=equipment_list,
        workshops=workshops,
        equipment_types=equipment_types
    )


@maintenance_bp.route('/api/monitor/summary')
@login_required
@maintenance_required
def api_monitor_summary():
    workshop = request.args.get('workshop')
    equipment_type = request.args.get('equipment_type', 'all')
    equipment_list = _equipment_query(workshop=workshop, equipment_type=equipment_type).order_by(Equipment.code).all()
    _refresh_equipment_snapshots(equipment_list)
    return jsonify({
        'success': True,
        'equipment': [_serialize_equipment_snapshot(item) for item in equipment_list],
        'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    })


# API路由
@maintenance_bp.route('/api/predict/<int:equipment_id>')
@login_required
@maintenance_required
def api_predict(equipment_id):
    """故障预测API"""
    equipment = Equipment.query.get_or_404(equipment_id)

    # 使用机器学习模型进行预测
    model = get_model_instance()
    prediction = model.predict_fault(equipment_id)

    if 'error' not in prediction:
        prediction['equipment_name'] = equipment.name
        prediction['equipment_code'] = equipment.code
        model.save_prediction_result(
            equipment_id,
            prediction,
            model_version=prediction.get('model_version') or model.model_version
        )
        prediction['equipment_id'] = equipment_id

    return jsonify(prediction)


@maintenance_bp.route('/api/predict/batch')
@login_required
@maintenance_required
def api_batch_predict():
    workshop = request.args.get('workshop')
    equipment_type = request.args.get('equipment_type', 'all')
    query = _equipment_query(workshop=workshop, equipment_type=equipment_type)
    equipment_list = query.all()
    model = get_model_instance()
    results = []
    for equipment in equipment_list:
        r = model.predict_fault(equipment.id)
        r['equipment_id'] = equipment.id
        r['equipment_name'] = equipment.name
        r['equipment_code'] = equipment.code
        if 'error' not in r:
            model.save_prediction_result(
                equipment.id,
                r,
                model_version=r.get('model_version') or model.model_version
            )
        results.append(r)

    sorted_results = sorted(results, key=lambda x: x.get('fault_probability', 0), reverse=True)
    threshold = 60.0
    high_risk = [r for r in sorted_results if r.get('fault_probability', 0) >= threshold]

    return jsonify({
        'workshop': workshop or 'all',
        'equipment_type': equipment_type,
        'total': len(results),
        'high_risk_threshold': threshold,
        'high_risk_count': len(high_risk),
        'priority_order': sorted_results
    })


@maintenance_bp.route('/api/predict/batch/report')
@login_required
@maintenance_required
def api_batch_predict_report():
    workshop = request.args.get('workshop')
    equipment_type = request.args.get('equipment_type', 'all')
    query = _equipment_query(workshop=workshop, equipment_type=equipment_type)
    model = get_model_instance()
    rows = []
    for equipment in query.all():
        r = model.predict_fault(equipment.id)
        r['equipment_id'] = equipment.id
        r['equipment_name'] = equipment.name
        r['equipment_code'] = equipment.code
        rows.append(r)
    import pandas as pd
    df = pd.DataFrame(rows)
    if 'fault_probability' in df.columns:
        df = df.sort_values('fault_probability', ascending=False)
    csv = df.to_csv(index=False)
    filename = f"predict_report_{workshop or 'all'}_{equipment_type}.csv"
    headers = {
        'Content-Disposition': f'attachment; filename={filename}',
        'Content-Type': 'text/csv; charset=utf-8'
    }
    return Response(csv, headers=headers)


@maintenance_bp.route('/api/diagnose/<int:equipment_id>', methods=['POST'])
@login_required
@maintenance_required
def api_diagnose(equipment_id):
    description = request.form.get('description')
    equipment = Equipment.query.get_or_404(equipment_id)
    latest = MonitoringData.query.filter_by(equipment_id=equipment_id).order_by(MonitoringData.timestamp.desc()).first()
    monitoring = None
    if latest:
        monitoring = {
            'temperature': latest.temperature,
            'vibration': latest.vibration,
            'speed': latest.speed,
            'current': latest.current,
            'voltage': latest.voltage,
            'timestamp': latest.timestamp.strftime('%Y-%m-%d %H:%M:%S')
        }
    client = get_ai_client()
    info = {
        'name': equipment.name,
        'model': equipment.model,
        'category': equipment.category
    }
    res = client.diagnose_fault(info, description or '', monitoring)
    return jsonify(res)


@maintenance_bp.route('/api/equipment/<int:equipment_id>/history')
@login_required
@maintenance_required
def api_equipment_history(equipment_id):
    """设备历史数据API"""
    hours = request.args.get('hours', 24, type=int)
    cutoff_time = datetime.now() - timedelta(hours=hours)

    data = MonitoringData.query.filter(
        MonitoringData.equipment_id == equipment_id,
        MonitoringData.timestamp >= cutoff_time
    ).order_by(MonitoringData.timestamp).all()

    fallback_used = False
    if not data:
        data = MonitoringData.query.filter(
            MonitoringData.equipment_id == equipment_id
        ).order_by(MonitoringData.timestamp.desc()).limit(50).all()
        data = list(reversed(data))
        fallback_used = bool(data)

    result = {
        'equipment_id': equipment_id,
        'requested_hours': hours,
        'fallback_used': fallback_used,
        'data_points': len(data),
        'data': [
            {
                'timestamp': d.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                'temperature': d.temperature,
                'vibration': d.vibration,
                'speed': d.speed,
                'current': d.current,
                'voltage': d.voltage
            } for d in data
        ]
    }

    return jsonify(result)
