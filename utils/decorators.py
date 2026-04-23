"""
装饰器模块
包含权限检查、日志记录等装饰器
"""
from functools import wraps
from flask import session, redirect, url_for, flash, request
from flask_login import current_user
from database.models import db, OperationLog
from datetime import datetime


def login_required(f):
    """登录验证装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please sign in first', 'warning')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function


def role_required(*roles):
    """角色验证装饰器

    用法:
        @role_required('admin')
        @role_required('admin', 'maintenance')
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                flash('Please sign in first', 'warning')
                return redirect(url_for('auth.login'))

            if current_user.role not in roles:
                flash('You do not have permission to access this page', 'danger')
                return redirect(url_for('index'))

            return f(*args, **kwargs)
        return decorated_function
    return decorator


def admin_required(f):
    """管理员权限装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please sign in first', 'warning')
            return redirect(url_for('auth.login'))

        if current_user.role != 'admin':
            flash('Administrator access only', 'danger')
            return redirect(url_for('index'))

        return f(*args, **kwargs)
    return decorated_function


def maintenance_required(f):
    """维护员权限装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please sign in first', 'warning')
            return redirect(url_for('auth.login'))

        if current_user.role not in ['admin', 'maintenance']:
            flash('Maintenance access only', 'danger')
            return redirect(url_for('index'))

        return f(*args, **kwargs)
    return decorated_function


def log_operation(operation_type, module_name):
    """操作日志装饰器

    用法:
        @log_operation('create_user', 'user_management')
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # 执行原函数
            result = f(*args, **kwargs)

            # 记录操作日志
            try:
                if current_user.is_authenticated:
                    log = OperationLog(
                        user_id=current_user.id,
                        operation_type=operation_type,
                        operation_module=module_name,
                        operation_content=f"{current_user.username} executed {operation_type}",
                        ip_address=request.remote_addr
                    )
                    db.session.add(log)
                    db.session.commit()
            except Exception as e:
                print(f"Failed to record operation log: {e}")
                # 不影响主功能执行

            return result
        return decorated_function
    return decorator


def check_account_status(f):
    """检查账号状态装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for('auth.login'))

        # 检查账号是否激活
        if not current_user.is_active:
            flash('This account has been disabled. Please contact an administrator.', 'danger')
            return redirect(url_for('auth.logout'))

        # 检查账号是否锁定
        if current_user.is_locked:
            flash('This account is locked. Please contact an administrator.', 'danger')
            return redirect(url_for('auth.logout'))

        # 检查密码是否需要更新
        if current_user.last_password_change:
            days_since_change = (datetime.now() - current_user.last_password_change).days
            if days_since_change > 90:
                flash('Your password is older than 90 days. Please update it.', 'warning')
                # 可选：强制跳转到修改密码页面
                # return redirect(url_for('auth.change_password'))

        return f(*args, **kwargs)
    return decorated_function


def permission_required(resource_type, permission_type):
    """资源权限验证装饰器

    用法:
        @permission_required('equipment', 'operate')
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                flash('Please sign in first', 'warning')
                return redirect(url_for('auth.login'))

            # 管理员拥有所有权限
            if current_user.role == 'admin':
                return f(*args, **kwargs)

            # 检查用户是否有对应权限
            from database.models import UserPermission
            has_permission = UserPermission.query.filter_by(
                user_id=current_user.id,
                resource_type=resource_type,
                permission_type=permission_type
            ).first()

            if not has_permission:
                flash('You do not have permission to perform this action', 'danger')
                return redirect(url_for('index'))

            return f(*args, **kwargs)
        return decorated_function
    return decorator
