"""
用户认证蓝图
处理登录、登出、注册等认证相关功能
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, current_user
from database.models import db, User, LoginLog
from datetime import datetime
from utils.helpers import get_client_ip

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """登录页面"""
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = request.form.get('remember', False)

        if not username or not password:
            flash('Please enter both username and password', 'warning')
            return render_template('auth/login.html')

        user = User.query.filter_by(username=username).first()

        # 检查用户是否存在
        if not user:
            flash('Invalid username or password', 'danger')
            # 记录失败的登录尝试
            log_login_attempt(None, False, request)
            return render_template('auth/login.html')

        # 检查账号是否被锁定
        if user.is_locked:
            flash('This account is locked. Please contact an administrator.', 'danger')
            return render_template('auth/login.html')

        # 检查账号是否激活
        if not user.is_active:
            flash('This account is inactive. Please contact an administrator.', 'danger')
            return render_template('auth/login.html')

        # 验证密码
        if not user.check_password(password):
            # 密码错误，增加尝试次数
            user.login_attempts += 1

            # 检查是否达到锁定阈值
            from flask import current_app
            max_attempts = current_app.config.get('PASSWORD_ERROR_LIMIT', 5)
            if user.login_attempts >= max_attempts:
                user.is_locked = True
                db.session.commit()
                flash('Too many failed password attempts. This account has been locked.', 'danger')
            else:
                remaining = max_attempts - user.login_attempts
                flash(f'Incorrect password. {remaining} attempt(s) remaining.', 'danger')

            db.session.commit()
            log_login_attempt(user.id, False, request)
            return render_template('auth/login.html')

        # 登录成功
        user.login_attempts = 0  # 重置失败次数
        user.last_login = datetime.now()
        db.session.commit()

        login_user(user, remember=remember)
        log_login_attempt(user.id, True, request)

        flash(f'Welcome back, {user.real_name or user.username}.', 'success')

        # 跳转到对应角色的首页
        next_page = request.args.get('next')
        if next_page:
            return redirect(next_page)
        else:
            return redirect(get_dashboard_url(user.role))

    return render_template('auth/login.html')


@auth_bp.route('/logout')
def logout():
    """登出"""
    logout_user()
    flash('You have been signed out', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/change-password', methods=['GET', 'POST'])
def change_password():
    """修改密码"""
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        old_password = request.form.get('old_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        # 验证旧密码
        if not current_user.check_password(old_password):
            flash('Current password is incorrect', 'danger')
            return render_template('auth/change_password.html')

        # 验证新密码
        if len(new_password) < 6:
            flash('New password must be at least 6 characters long', 'warning')
            return render_template('auth/change_password.html')

        if new_password != confirm_password:
            flash('The new password entries do not match', 'warning')
            return render_template('auth/change_password.html')

        # 更新密码
        current_user.set_password(new_password)
        db.session.commit()

        flash('Password updated successfully. Please sign in again.', 'success')
        logout_user()
        return redirect(url_for('auth.login'))

    return render_template('auth/change_password.html')


def log_login_attempt(user_id, success, request):
    """记录登录尝试"""
    try:
        log = LoginLog(
            user_id=user_id,
            ip_address=get_client_ip(request),
            user_agent=request.headers.get('User-Agent', '')[:255],
            success=success
        )
        db.session.add(log)
        db.session.commit()
    except Exception as e:
        print(f"Failed to record login log: {e}")


def get_dashboard_url(role):
    """根据角色获取仪表板URL"""
    if role == 'admin':
        return url_for('admin.dashboard')
    elif role == 'maintenance':
        return url_for('maintenance.dashboard')
    elif role == 'operator':
        return url_for('operator.dashboard')
    else:
        return url_for('index')
