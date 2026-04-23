import os
from datetime import timedelta

class Config:
    """应用配置类"""

    # 基础配置
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

    # 数据库配置
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(BASE_DIR, 'database', 'factory.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = False  # 设为True可查看SQL语句

    # 会话配置
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_SECURE = False  # 生产环境设为True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    # 文件上传配置
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
    MAX_CONTENT_LENGTH = 512 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'doc', 'docx', 'mp4', 'avi'}

    # 机器学习模型配置
    ML_MODEL_FOLDER = os.path.join(BASE_DIR, 'models', 'predictive')
    MODEL_UPDATE_THRESHOLD = 0.8  # 准确率低于80%时触发提醒

    # 数据采集配置
    DATA_COLLECTION_INTERVAL = 10  # 秒

    # 预警配置
    ALERT_METHODS = ['popup', 'sms']  # 弹窗和短信

    # 预测频率配置（小时）
    PREDICTION_FREQUENCY = {
        'core': 1,      # 核心设备每小时预测一次
        'auxiliary': 4  # 辅助设备每4小时预测一次
    }

    # 日志配置
    LOG_RETENTION_DAYS = 365

    # 备份配置
    BACKUP_TIME = '03:00'  # 凌晨3点自动备份
    BACKUP_FOLDER = os.path.join(BASE_DIR, 'backups')

    # 大模型API配置
    AI_MODEL_API_KEY = os.environ.get('AI_MODEL_API_KEY') or "8yav5PANKOISc6sFLO02RfNr"
    AI_MODEL_API_URL = os.environ.get('AI_MODEL_API_URL') or 'https://api.openai.com/v1/chat/completions'
    AI_MODEL_NAME = 'gpt-3.5-turbo'
    ERNIE_API_KEY = os.environ.get('ERNIE_API_KEY') or ''
    ERNIE_SECRET_KEY = os.environ.get('ERNIE_SECRET_KEY') or  "OqM5A2qrUKpBYiwxexkbPrfJMYlLLmXA"
    ERNIE_MODEL_NAME = os.environ.get('ERNIE_MODEL_NAME') or 'ernie-speed-pro-128k'
    AI_DAILY_CALL_LIMIT = {
        'operator': 20,      # 操作员每日20次
        'maintenance': 50,   # 维护员每日50次
        'admin': 100         # 管理员每日100次
    }

    # 安全配置
    PASSWORD_ERROR_LIMIT = 5  # 密码错误5次锁定账号
    PASSWORD_UPDATE_DAYS = 90  # 90天强制更新密码

    # 论坛配置
    FORUM_SECTIONS = [
        {'id': 'fault', 'name': 'Equipment Fault Discussion'},
        {'id': 'operation', 'name': 'Operations Experience Sharing'},
        {'id': 'maintenance', 'name': 'Maintenance Skills Exchange'},
        {'id': 'feedback', 'name': 'Suggestions and Feedback'}
    ]

    # 知识库分类
    KNOWLEDGE_CATEGORIES = [
        {'id': 'sop', 'name': 'Equipment Operation SOP'},
        {'id': 'fault_cases', 'name': 'Fault Case Library'},
        {'id': 'maintenance_guide', 'name': 'Maintenance Guide'},
        {'id': 'safety', 'name': 'Safety Standards'}
    ]

    # 分页配置
    ITEMS_PER_PAGE = 20
