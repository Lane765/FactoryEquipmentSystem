"""
管理员蓝图
管理员功能模块
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import current_user, login_required
from database.models import db, User, Equipment, MaintenanceTask, FaultRecord, KnowledgeArticle, ForumPost, MLModel, PredictionResult, SystemConfig
import os
import shutil
from werkzeug.utils import secure_filename
from utils.decorators import admin_required
from utils.system_config import apply_system_config
from datetime import datetime, timedelta
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


def _clean_form_value(value):
    if value is None:
        return None
    value = value.strip()
    return value or None


def _parse_optional_date(value):
    value = _clean_form_value(value)
    if not value:
        return None
    return datetime.strptime(value, '%Y-%m-%d').date()


def _recent_days(days=7):
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]


def _count_rows_by_day(model, date_field, days=7):
    labels = []
    counts = []
    for day_start in _recent_days(days):
        day_end = day_start + timedelta(days=1)
        labels.append(day_start.strftime('%m-%d'))
        counts.append(model.query.filter(date_field >= day_start, date_field < day_end).count())
    return labels, counts


@admin_bp.route('/dashboard')
@login_required
@admin_required
def dashboard():
    """管理员仪表板"""
    total_users = User.query.count()
    total_equipment = Equipment.query.count()
    total_tasks = MaintenanceTask.query.filter_by(status='pending').count()
    total_faults = FaultRecord.query.filter_by(status='reported').count()

    equipment_status = db.session.query(
        Equipment.status,
        func.count(Equipment.id).label('count')
    ).group_by(Equipment.status).all()

    status_stats = {status: count for status, count in equipment_status}
    recent_tasks = MaintenanceTask.query.order_by(
        MaintenanceTask.created_at.desc()
    ).limit(10).all()
    recent_faults = FaultRecord.query.order_by(
        FaultRecord.created_at.desc()
    ).limit(10).all()

    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_tasks = MaintenanceTask.query.filter(
        MaintenanceTask.created_at >= month_start
    ).count()
    month_faults = FaultRecord.query.filter(
        FaultRecord.created_at >= month_start
    ).count()

    prediction_window_start = datetime.now() - timedelta(days=7)
    prediction_rows = db.session.query(PredictionResult, Equipment).join(
        Equipment, PredictionResult.equipment_id == Equipment.id
    ).filter(
        PredictionResult.prediction_time >= prediction_window_start
    ).order_by(
        PredictionResult.prediction_time.desc()
    ).limit(8).all()

    high_risk_predictions = PredictionResult.query.filter(
        PredictionResult.prediction_time >= prediction_window_start,
        PredictionResult.fault_probability >= 60
    ).count()
    avg_prediction_risk = db.session.query(
        func.avg(PredictionResult.fault_probability)
    ).filter(
        PredictionResult.prediction_time >= prediction_window_start
    ).scalar() or 0

    latest_prediction = PredictionResult.query.order_by(
        PredictionResult.prediction_time.desc()
    ).first()

    return render_template('admin/dashboard.html',
                         total_users=total_users,
                         total_equipment=total_equipment,
                         total_tasks=total_tasks,
                         total_faults=total_faults,
                         status_stats=status_stats,
                         recent_tasks=recent_tasks,
                         recent_faults=recent_faults,
                         month_tasks=month_tasks,
                         month_faults=month_faults,
                         prediction_rows=prediction_rows,
                         high_risk_predictions=high_risk_predictions,
                         avg_prediction_risk=round(avg_prediction_risk, 1),
                         latest_model_version=latest_prediction.model_version if latest_prediction else 'N/A')


@admin_bp.route('/users')
@login_required
@admin_required
def users():
    """用户管理"""
    page = request.args.get('page', 1, type=int)
    per_page = 20

    # 支持按角色和状态筛选
    role_filter = request.args.get('role', '')
    status_filter = request.args.get('status', '')

    query = User.query
    if role_filter:
        query = query.filter_by(role=role_filter)
    if status_filter:
        query = query.filter_by(is_active=(status_filter == 'active'))

    users = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return render_template(
        'admin/users.html',
        users=users,
        role_filter=role_filter,
        status_filter=status_filter
    )


@admin_bp.route('/users/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_user():
    """创建用户"""
    if request.method == 'POST':
        username = _clean_form_value(request.form.get('username'))
        password = request.form.get('password') or ''
        real_name = _clean_form_value(request.form.get('real_name'))
        email = _clean_form_value(request.form.get('email'))
        phone = _clean_form_value(request.form.get('phone'))
        role = _clean_form_value(request.form.get('role'))
        department = _clean_form_value(request.form.get('department'))

        if not username or not real_name or role not in {'admin', 'maintenance', 'operator'}:
            flash('Please complete all required fields', 'danger')
            return redirect(url_for('admin.create_user'))

        if len(password) < 6:
            flash('Password must be at least 6 characters long', 'danger')
            return redirect(url_for('admin.create_user'))

        # 验证用户名是否已存在
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'danger')
            return redirect(url_for('admin.create_user'))

        if email and User.query.filter_by(email=email).first():
            flash('Email address is already in use', 'danger')
            return redirect(url_for('admin.create_user'))

        # 创建新用户
        user = User(
            username=username,
            real_name=real_name,
            email=email,
            phone=phone,
            role=role,
            department=department,
            is_active=True
        )
        user.set_password(password)

        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('User could not be created because the submitted data conflicts with an existing record', 'danger')
            return redirect(url_for('admin.create_user'))

        flash(f'User {real_name} was created successfully', 'success')
        return redirect(url_for('admin.users'))

    return render_template('admin/user_form.html', user=None)


@admin_bp.route('/users/<int:user_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_user(user_id):
    """编辑用户"""
    user = User.query.get_or_404(user_id)

    if request.method == 'POST':
        real_name = _clean_form_value(request.form.get('real_name'))
        email = _clean_form_value(request.form.get('email'))
        phone = _clean_form_value(request.form.get('phone'))
        role = _clean_form_value(request.form.get('role'))
        department = _clean_form_value(request.form.get('department'))

        if not real_name or role not in {'admin', 'maintenance', 'operator'}:
            flash('Please complete all required fields', 'danger')
            return redirect(url_for('admin.edit_user', user_id=user.id))

        if email and User.query.filter(User.email == email, User.id != user.id).first():
            flash('Email address is already in use', 'danger')
            return redirect(url_for('admin.edit_user', user_id=user.id))

        user.real_name = real_name
        user.email = email
        user.phone = phone
        user.role = role
        user.department = department

        # 如果提供了新密码，则更新密码
        new_password = request.form.get('new_password') or ''
        if new_password:
            if len(new_password) < 6:
                flash('Password must be at least 6 characters long', 'danger')
                return redirect(url_for('admin.edit_user', user_id=user.id))
            user.set_password(new_password)

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('User could not be updated because the submitted data conflicts with an existing record', 'danger')
            return redirect(url_for('admin.edit_user', user_id=user.id))

        flash(f'User {user.real_name} was updated successfully', 'success')
        return redirect(url_for('admin.users'))

    return render_template('admin/user_form.html', user=user)


@admin_bp.route('/users/<int:user_id>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_user(user_id):
    """启用/禁用用户"""
    user = User.query.get_or_404(user_id)

    # 不能禁用自己
    if user.id == current_user.id:
        return jsonify({'success': False, 'error': 'You cannot disable the currently signed-in user'})

    user.is_active = not user.is_active
    db.session.commit()

    status = 'enabled' if user.is_active else 'disabled'
    return jsonify({
        'success': True,
        'message': f'User {user.real_name} has been {status}',
        'is_active': user.is_active
    })


@admin_bp.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_user(user_id):
    """删除用户"""
    user = User.query.get_or_404(user_id)

    # 不能删除自己
    if user.id == current_user.id:
        return jsonify({'success': False, 'error': 'You cannot delete the currently signed-in user'})

    db.session.delete(user)
    db.session.commit()

    return jsonify({'success': True, 'message': f'User {user.real_name} has been deleted'})


@admin_bp.route('/equipment')
@login_required
@admin_required
def equipment():
    """设备管理"""
    page = request.args.get('page', 1, type=int)
    per_page = 20

    # 支持按状态和类别筛选
    status_filter = request.args.get('status', '')
    category_filter = request.args.get('category', '')

    query = Equipment.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    if category_filter:
        query = query.filter_by(category=category_filter)

    equipment = query.order_by(Equipment.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    category_values = [
        row[0] for row in db.session.query(Equipment.category)
        .filter(Equipment.category.isnot(None), Equipment.category != '')
        .distinct()
        .order_by(Equipment.category)
        .all()
    ]
    category_labels = {
        'Production Equipment': 'Production Equipment',
        'Inspection Equipment': 'Inspection Equipment',
        'Auxiliary Equipment': 'Auxiliary Equipment',
        'Transport Equipment': 'Transport Equipment',
        'Machine Tools': 'Machine Tools',
        'Presses': 'Presses',
        'Conveying Equipment': 'Conveying Equipment'
    }
    category_options = [
        (category, category_labels.get(category, category))
        for category in category_values
    ]

    return render_template(
        'admin/equipment.html',
        equipment=equipment,
        status_filter=status_filter,
        category_filter=category_filter,
        category_options=category_options,
        category_labels=category_labels
    )


@admin_bp.route('/equipment/create', methods=['GET', 'POST'])
@login_required
@admin_required
def create_equipment():
    """创建设备"""
    if request.method == 'POST':
        name = _clean_form_value(request.form.get('name'))
        code = _clean_form_value(request.form.get('code'))
        category = _clean_form_value(request.form.get('category'))
        model = _clean_form_value(request.form.get('model'))
        manufacturer = _clean_form_value(request.form.get('manufacturer'))
        location = _clean_form_value(request.form.get('location'))
        responsible_user_id = _clean_form_value(request.form.get('responsible_user_id'))
        description = _clean_form_value(request.form.get('description'))

        if not name or not code or not category or not location:
            flash('Please complete all required fields', 'danger')
            return redirect(url_for('admin.create_equipment'))

        try:
            purchase_date = _parse_optional_date(request.form.get('purchase_date'))
        except ValueError:
            flash('Purchase date format is invalid', 'danger')
            return redirect(url_for('admin.create_equipment'))

        if responsible_user_id:
            try:
                responsible_user_id = int(responsible_user_id)
            except ValueError:
                flash('Responsible person selection is invalid', 'danger')
                return redirect(url_for('admin.create_equipment'))
            responsible_user = User.query.filter_by(id=responsible_user_id, role='maintenance').first()
            if not responsible_user:
                flash('Responsible person must be an existing maintenance user', 'danger')
                return redirect(url_for('admin.create_equipment'))

        # 验证设备编号是否已存在
        if Equipment.query.filter_by(code=code).first():
            flash('Equipment code already exists', 'danger')
            return redirect(url_for('admin.create_equipment'))

        # 创建新设备
        equipment = Equipment(
            name=name,
            code=code,
            category=category,
            model=model,
            manufacturer=manufacturer,
            purchase_date=purchase_date,
            location=location,
            responsible_user_id=responsible_user_id,
            description=description,
            status='normal'
        )

        db.session.add(equipment)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('Equipment could not be created because the submitted data conflicts with an existing record', 'danger')
            return redirect(url_for('admin.create_equipment'))

        flash(f'Equipment {name} was created successfully', 'success')
        return redirect(url_for('admin.equipment'))

    # 获取所有维护员用于选择负责人
    maintenance_users = User.query.filter_by(role='maintenance').all()
    return render_template('admin/equipment_form.html', equipment=None, maintenance_users=maintenance_users)


@admin_bp.route('/equipment/<int:equipment_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_equipment(equipment_id):
    """编辑设备"""
    equipment = Equipment.query.get_or_404(equipment_id)

    if request.method == 'POST':
        name = _clean_form_value(request.form.get('name'))
        category = _clean_form_value(request.form.get('category'))
        model = _clean_form_value(request.form.get('model'))
        manufacturer = _clean_form_value(request.form.get('manufacturer'))
        location = _clean_form_value(request.form.get('location'))
        responsible_user_id = _clean_form_value(request.form.get('responsible_user_id'))
        description = _clean_form_value(request.form.get('description'))
        status = _clean_form_value(request.form.get('status'))

        if not name or not category or not location or status not in {'normal', 'warning', 'fault', 'maintenance', 'offline'}:
            flash('Please complete all required fields', 'danger')
            return redirect(url_for('admin.edit_equipment', equipment_id=equipment.id))

        try:
            purchase_date = _parse_optional_date(request.form.get('purchase_date'))
        except ValueError:
            flash('Purchase date format is invalid', 'danger')
            return redirect(url_for('admin.edit_equipment', equipment_id=equipment.id))

        if responsible_user_id:
            try:
                responsible_user_id = int(responsible_user_id)
            except ValueError:
                flash('Responsible person selection is invalid', 'danger')
                return redirect(url_for('admin.edit_equipment', equipment_id=equipment.id))
            responsible_user = User.query.filter_by(id=responsible_user_id, role='maintenance').first()
            if not responsible_user:
                flash('Responsible person must be an existing maintenance user', 'danger')
                return redirect(url_for('admin.edit_equipment', equipment_id=equipment.id))

        equipment.name = name
        equipment.category = category
        equipment.model = model
        equipment.manufacturer = manufacturer
        equipment.purchase_date = purchase_date
        equipment.location = location
        equipment.responsible_user_id = responsible_user_id
        equipment.description = description
        equipment.status = status

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('Equipment could not be updated because the submitted data conflicts with an existing record', 'danger')
            return redirect(url_for('admin.edit_equipment', equipment_id=equipment.id))

        flash(f'Equipment {equipment.name} was updated successfully', 'success')
        return redirect(url_for('admin.equipment'))

    maintenance_users = User.query.filter_by(role='maintenance').all()
    return render_template('admin/equipment_form.html', equipment=equipment, maintenance_users=maintenance_users)


@admin_bp.route('/equipment/<int:equipment_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_equipment(equipment_id):
    """删除设备"""
    equipment = Equipment.query.get_or_404(equipment_id)

    # 检查是否有关联的维保任务或故障记录
    if equipment.maintenance_tasks or equipment.fault_records:
        return jsonify({
            'success': False,
            'error': 'This equipment cannot be deleted because related maintenance tasks or fault records exist'
        })

    db.session.delete(equipment)
    db.session.commit()

    return jsonify({'success': True, 'message': f'Equipment {equipment.name} has been deleted'})


@admin_bp.route('/reports')
@login_required
@admin_required
def reports():
    """数据报表"""
    total_users = User.query.count()
    total_equipment = Equipment.query.count()
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_tasks = MaintenanceTask.query.filter(MaintenanceTask.created_at >= month_start).count()
    month_faults = FaultRecord.query.filter(FaultRecord.created_at >= month_start).count()

    equipment_status = db.session.query(
        Equipment.status,
        func.count(Equipment.id).label('count')
    ).group_by(Equipment.status).all()
    equipment_status_labels = [row[0] or 'unknown' for row in equipment_status]
    equipment_status_data = [row[1] for row in equipment_status]

    prediction_total = PredictionResult.query.count()
    prediction_high_risk = PredictionResult.query.filter(PredictionResult.fault_probability >= 60).count()
    prediction_avg_risk = db.session.query(func.avg(PredictionResult.fault_probability)).scalar() or 0

    risk_distribution = {
        'low': PredictionResult.query.filter(PredictionResult.fault_probability < 30).count(),
        'medium': PredictionResult.query.filter(
            PredictionResult.fault_probability >= 30,
            PredictionResult.fault_probability < 60
        ).count(),
        'high': PredictionResult.query.filter(PredictionResult.fault_probability >= 60).count(),
    }

    trend_labels, task_trend = _count_rows_by_day(MaintenanceTask, MaintenanceTask.created_at, days=7)
    _, fault_trend = _count_rows_by_day(FaultRecord, FaultRecord.created_at, days=7)
    _, prediction_trend = _count_rows_by_day(PredictionResult, PredictionResult.prediction_time, days=7)

    recent_predictions = db.session.query(PredictionResult, Equipment).join(
        Equipment, PredictionResult.equipment_id == Equipment.id
    ).order_by(
        PredictionResult.prediction_time.desc()
    ).limit(10).all()

    top_risk_predictions = db.session.query(PredictionResult, Equipment).join(
        Equipment, PredictionResult.equipment_id == Equipment.id
    ).order_by(
        PredictionResult.fault_probability.desc(),
        PredictionResult.prediction_time.desc()
    ).limit(10).all()

    return render_template(
        'admin/reports.html',
        total_users=total_users,
        total_equipment=total_equipment,
        month_tasks=month_tasks,
        month_faults=month_faults,
        prediction_total=prediction_total,
        prediction_high_risk=prediction_high_risk,
        prediction_avg_risk=round(prediction_avg_risk, 1),
        equipment_status_labels=equipment_status_labels,
        equipment_status_data=equipment_status_data,
        trend_labels=trend_labels,
        task_trend=task_trend,
        fault_trend=fault_trend,
        prediction_trend=prediction_trend,
        risk_distribution=risk_distribution,
        recent_predictions=recent_predictions,
        top_risk_predictions=top_risk_predictions
    )


@admin_bp.route('/ml')
@login_required
@admin_required
def ml():
    return render_template('admin/ml.html')


@admin_bp.route('/system')
@login_required
@admin_required
def system():
    return render_template('admin/system.html')


@admin_bp.route('/api/ml/models')
@login_required
@admin_required
def api_ml_models():
    rows = MLModel.query.order_by(MLModel.updated_at.desc()).all()
    return jsonify({'success': True, 'models': [
        {
            'id': r.id,
            'model_name': r.model_name,
            'model_type': r.model_type,
            'version': r.version,
            'file_path': r.file_path,
            'accuracy': r.accuracy,
            'precision': r.precision,
            'recall': r.recall,
            'f1_score': r.f1_score,
            'prediction_frequency': r.prediction_frequency,
            'is_active': r.is_active,
            'training_date': r.training_date.strftime('%Y-%m-%d %H:%M:%S') if r.training_date else None,
            'created_at': r.created_at.strftime('%Y-%m-%d %H:%M:%S') if r.created_at else None,
            'updated_at': r.updated_at.strftime('%Y-%m-%d %H:%M:%S') if r.updated_at else None
        } for r in rows
    ]})


@admin_bp.route('/api/ml/models/upload', methods=['POST'])
@login_required
@admin_required
def api_ml_upload():
    f = request.files.get('model_file')
    if not f:
        return jsonify({'success': False, 'error': 'Model file is required'})
    name = request.form.get('model_name') or 'predict_model'
    mtype = request.form.get('model_type') or 'Unknown'
    version = request.form.get('version') or 'v1'
    freq = request.form.get('prediction_frequency', type=int) or None
    accuracy = request.form.get('accuracy', type=float)
    precision = request.form.get('precision', type=float)
    recall = request.form.get('recall', type=float)
    f1 = request.form.get('f1_score', type=float)

    folder = current_app.config.get('ML_MODEL_FOLDER')
    os.makedirs(folder, exist_ok=True)
    filename = secure_filename(f.filename)
    ext = os.path.splitext(filename)[1].lower()
    allowed = {'.pt', '.pth', '.pkl', '.joblib'}
    if ext not in allowed:
        return jsonify({'success': False, 'error': 'Unsupported model file format'})
    save_path = os.path.join(folder, filename)
    f.save(save_path)

    rel_path = filename
    row = MLModel(
        model_name=name,
        model_type=mtype,
        version=version,
        file_path=rel_path,
        prediction_frequency=freq,
        accuracy=accuracy,
        precision=precision,
        recall=recall,
        f1_score=f1,
        is_active=False
    )
    db.session.add(row)
    db.session.commit()
    return jsonify({'success': True, 'model_id': row.id})


@admin_bp.route('/api/ml/models/<int:model_id>/activate', methods=['POST'])
@login_required
@admin_required
def api_ml_activate(model_id):
    row = MLModel.query.get_or_404(model_id)
    others = MLModel.query.filter(MLModel.id != row.id).all()
    for o in others:
        o.is_active = False
    row.is_active = True
    db.session.commit()
    return jsonify({'success': True})


@admin_bp.route('/api/ml/models/<int:model_id>/rollback', methods=['POST'])
@login_required
@admin_required
def api_ml_rollback(model_id):
    current = MLModel.query.get_or_404(model_id)
    base_model = current
    if not current.is_active:
        active_model = MLModel.query.filter_by(
            model_name=current.model_name,
            is_active=True
        ).order_by(MLModel.updated_at.desc()).first()
        if active_model:
            base_model = active_model
    threshold = current_app.config.get('MODEL_UPDATE_THRESHOLD', 0.8)
    candidates = MLModel.query.filter(
        MLModel.model_name == base_model.model_name,
        MLModel.id != base_model.id,
        MLModel.created_at < base_model.created_at
    ).order_by(MLModel.created_at.desc()).all()
    target = None
    for candidate in candidates:
        if candidate.accuracy is not None and candidate.accuracy >= threshold:
            target = candidate
            break
    if not target and candidates:
        target = candidates[0]
    if not target:
        return jsonify({'success': False, 'error': 'No earlier model version is available for rollback'})
    others = MLModel.query.filter(MLModel.id != target.id).all()
    for o in others:
        o.is_active = False
    target.is_active = True
    db.session.commit()
    return jsonify({
        'success': True,
        'from_version': {'id': base_model.id, 'version': base_model.version, 'accuracy': base_model.accuracy},
        'rolled_back_to': {'id': target.id, 'version': target.version, 'accuracy': target.accuracy}
    })
    return jsonify({'success': True, 'rolled_back_to': {'id': target.id, 'version': target.version, 'accuracy': target.accuracy}})


@admin_bp.route('/api/system/config', methods=['GET', 'POST'])
@login_required
@admin_required
def api_system_config():
    keys = [
        'data_collection_interval',
        'alert_methods',
        'log_retention_days',
        'auto_backup_time',
        'ai_limit_operator',
        'ai_limit_maintenance',
        'ai_limit_admin',
        'prediction_frequency_core',
        'prediction_frequency_auxiliary'
    ]
    if request.method == 'GET':
        rows = SystemConfig.query.filter(SystemConfig.config_key.in_(keys)).all()
        cfg = {r.config_key: r.config_value for r in rows}
        return jsonify({'success': True, 'config': cfg})
    data = request.get_json() or {}
    for k in keys:
        if k in data:
            row = SystemConfig.query.filter_by(config_key=k).first()
            if not row:
                row = SystemConfig(config_key=k, config_type='string', config_value=str(data[k]))
                db.session.add(row)
            else:
                row.config_value = str(data[k])
    db.session.commit()
    apply_system_config(current_app)
    return jsonify({'success': True})


@admin_bp.route('/api/system/backup', methods=['POST'])
@login_required
@admin_required
def api_system_backup():
    db_uri = current_app.config.get('SQLALCHEMY_DATABASE_URI', '')
    folder = current_app.config.get('BACKUP_FOLDER')
    os.makedirs(folder, exist_ok=True)
    if db_uri.startswith('sqlite:///'):
        src = db_uri.replace('sqlite:///', '')
        if not os.path.exists(src):
            return jsonify({'success': False, 'error': 'Database file does not exist'})
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        dst = os.path.join(folder, f'factory_{stamp}.db')
        shutil.copy2(src, dst)
        return jsonify({'success': True, 'backup_file': os.path.basename(dst)})
    return jsonify({'success': False, 'error': 'Only SQLite backups are supported'})


@admin_bp.route('/api/system/restore', methods=['POST'])
@login_required
@admin_required
def api_system_restore():
    filename = request.json.get('backup_file') if request.is_json else request.form.get('backup_file')
    if not filename:
        return jsonify({'success': False, 'error': 'Backup file name is required'})
    folder = current_app.config.get('BACKUP_FOLDER')
    src = os.path.join(folder, filename)
    db_uri = current_app.config.get('SQLALCHEMY_DATABASE_URI', '')
    if not os.path.exists(src):
        return jsonify({'success': False, 'error': 'Backup file does not exist'})
    if db_uri.startswith('sqlite:///'):
        dst = db_uri.replace('sqlite:///', '')
        shutil.copy2(src, dst)
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': 'Only SQLite restores are supported'})


@admin_bp.route('/api/ai/sync-knowledge', methods=['POST'])
@login_required
@admin_required
def api_ai_sync():
    from utils.ai_utils import get_ai_client
    client = get_ai_client()
    res = client.sync_knowledge_base()
    return jsonify(res)
