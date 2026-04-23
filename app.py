"""
Flask应用主入口
"""
import os
import secrets
from flask import Flask, render_template, redirect, url_for, abort, request, session
from flask_login import LoginManager, current_user
from config import Config
from database.models import db, User
from datetime import datetime
from utils.system_config import apply_system_config

# 导入蓝图
from blueprints.auth import auth_bp
from blueprints.admin import admin_bp
from blueprints.maintenance import maintenance_bp
from blueprints.operator import operator_bp
from blueprints.knowledge import knowledge_bp
from blueprints.forum import forum_bp
from blueprints.ai import ai_bp


def create_app(config_class=Config):
    """应用工厂函数"""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # 确保必要的目录存在
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['ML_MODEL_FOLDER'], exist_ok=True)
    if 'BACKUP_FOLDER' in app.config:
        os.makedirs(app.config['BACKUP_FOLDER'], exist_ok=True)

    # 初始化数据库
    db.init_app(app)

    # 初始化登录管理器
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please sign in to continue'
    login_manager.login_message_category = 'warning'

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # 注册蓝图
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(maintenance_bp)
    app.register_blueprint(operator_bp)
    app.register_blueprint(knowledge_bp)
    app.register_blueprint(forum_bp)
    app.register_blueprint(ai_bp)

    # 注册模板过滤器
    register_template_filters(app)

    # 注册错误处理器
    register_error_handlers(app)

    with app.app_context():
        apply_system_config(app)

    register_csrf(app)

    # 主页路由
    @app.route('/')
    def index():
        """首页"""
        if current_user.is_authenticated:
            # 根据用户角色跳转到对应的仪表板
            if current_user.role == 'admin':
                return redirect(url_for('admin.dashboard'))
            elif current_user.role == 'maintenance':
                return redirect(url_for('maintenance.dashboard'))
            elif current_user.role == 'operator':
                return redirect(url_for('operator.dashboard'))

        return redirect(url_for('auth.login'))

    return app


def register_csrf(app):
    safe_methods = {'GET', 'HEAD', 'OPTIONS', 'TRACE'}

    def _get_csrf_token():
        token = session.get('_csrf_token')
        if not token:
            token = secrets.token_urlsafe(32)
            session['_csrf_token'] = token
        return token

    @app.before_request
    def protect_csrf():
        if request.method in safe_methods:
            return
        if request.endpoint == 'static':
            return

        expected_token = session.get('_csrf_token')
        provided_token = request.headers.get('X-CSRFToken') or request.form.get('csrf_token')
        if not provided_token and request.is_json:
            payload = request.get_json(silent=True) or {}
            provided_token = payload.get('csrf_token')

        if not expected_token or not provided_token or not secrets.compare_digest(str(expected_token), str(provided_token)):
            abort(400)

    @app.context_processor
    def inject_csrf_token():
        return {'csrf_token': _get_csrf_token}


def register_template_filters(app):
    """注册模板过滤器"""
    from utils.helpers import format_datetime, format_date, get_time_ago, truncate_text

    @app.template_filter('datetime')
    def datetime_filter(dt, format_string='%Y-%m-%d %H:%M:%S'):
        return format_datetime(dt, format_string)

    @app.template_filter('date')
    def date_filter(d, format_string='%Y-%m-%d'):
        return format_date(d, format_string)

    @app.template_filter('timeago')
    def timeago_filter(dt):
        return get_time_ago(dt)

    @app.template_filter('truncate')
    def truncate_filter(text, length=100, suffix='...'):
        return truncate_text(text, length, suffix)

    @app.context_processor
    def inject_now():
        """注入当前时间到模板"""
        return {'now': datetime.now()}


def register_error_handlers(app):
    """注册错误处理器"""

    @app.errorhandler(404)
    def page_not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403

    @app.errorhandler(500)
    def internal_server_error(e):
        db.session.rollback()
        return render_template('errors/500.html'), 500


# 创建应用实例
app = create_app()


if __name__ == '__main__':
    with app.app_context():
        # 如果数据库不存在，创建数据库
        if not os.path.exists(os.path.join('database', 'factory.db')):
            print("Database not found. Initializing...")
            from database.init_db import init_database
            init_database(app)

    # 运行应用
    app.run(debug=True, host='0.0.0.0', port=5011)
