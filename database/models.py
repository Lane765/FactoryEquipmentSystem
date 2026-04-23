from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


# ==================== 用户与权限模型 ====================

class User(UserMixin, db.Model):
    """用户表"""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    real_name = db.Column(db.String(100))
    email = db.Column(db.String(120), unique=True)
    phone = db.Column(db.String(20))
    role = db.Column(db.String(20), nullable=False)  # admin, maintenance, operator
    department = db.Column(db.String(100))
    is_active = db.Column(db.Boolean, default=True)
    is_locked = db.Column(db.Boolean, default=False)
    login_attempts = db.Column(db.Integer, default=0)
    last_login = db.Column(db.DateTime)
    last_password_change = db.Column(db.DateTime, default=datetime.now)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    # AI调用次数统计
    ai_calls_today = db.Column(db.Integer, default=0)
    ai_calls_reset_date = db.Column(db.Date, default=datetime.now().date)

    # 关联关系
    permissions = db.relationship('UserPermission', back_populates='user', cascade='all, delete-orphan')
    login_logs = db.relationship('LoginLog', back_populates='user', cascade='all, delete-orphan')
    operation_logs = db.relationship('OperationLog', back_populates='user', cascade='all, delete-orphan')

    def set_password(self, password):
        """设置密码"""
        self.password_hash = generate_password_hash(password)
        self.last_password_change = datetime.now()

    def check_password(self, password):
        """验证密码"""
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username} ({self.role})>'


class UserPermission(db.Model):
    """用户权限表"""
    __tablename__ = 'user_permissions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    resource_type = db.Column(db.String(50), nullable=False)  # equipment, department, workshop
    resource_id = db.Column(db.Integer)
    permission_type = db.Column(db.String(50), nullable=False)  # view, edit, operate, maintain
    created_at = db.Column(db.DateTime, default=datetime.now)

    # 关联关系
    user = db.relationship('User', back_populates='permissions')


class LoginLog(db.Model):
    """登录日志表"""
    __tablename__ = 'login_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.String(255))
    login_time = db.Column(db.DateTime, default=datetime.now)
    success = db.Column(db.Boolean, default=True)

    # 关联关系
    user = db.relationship('User', back_populates='login_logs')


# ==================== 设备管理模型 ====================

class Equipment(db.Model):
    """设备台账表"""
    __tablename__ = 'equipment'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False, index=True)  # 设备编号
    name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100))  # 设备类型：机床类、压力机类等
    model = db.Column(db.String(100))  # 型号
    manufacturer = db.Column(db.String(200))  # 制造商
    workshop = db.Column(db.String(100))  # 车间
    department = db.Column(db.String(100))  # 部门
    equipment_type = db.Column(db.String(20))  # core核心设备, auxiliary辅助设备

    # 技术参数
    standard_params = db.Column(db.JSON)  # 标准参数（JSON格式存储）
    purchase_date = db.Column(db.Date)  # 购置日期
    depreciation_years = db.Column(db.Integer)  # 折旧年限
    original_value = db.Column(db.Float)  # 原值

    # 状态
    status = db.Column(db.String(20), default='normal')  # normal正常, warning预警, fault故障, maintaining维保中
    current_params = db.Column(db.JSON)  # 当前参数

    # 预警阈值
    warning_thresholds = db.Column(db.JSON)  # 预警阈值配置

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    location = db.Column(db.Text)
    responsible_user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    description = db.Column(db.Text)

    # 关联关系
    monitoring_data = db.relationship('MonitoringData', back_populates='equipment', cascade='all, delete-orphan')
    maintenance_tasks = db.relationship('MaintenanceTask', back_populates='equipment', cascade='all, delete-orphan')
    fault_records = db.relationship('FaultRecord', back_populates='equipment', cascade='all, delete-orphan')
    operation_records = db.relationship('OperationRecord', back_populates='equipment', cascade='all, delete-orphan')
    responsible_user = db.relationship('User', foreign_keys=[responsible_user_id])


class MonitoringData(db.Model):
    """设备监控数据表"""
    __tablename__ = 'monitoring_data'

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipment.id'), nullable=False, index=True)
    temperature = db.Column(db.Float)  # 温度
    vibration = db.Column(db.Float)  # 振动
    speed = db.Column(db.Float)  # 转速
    pressure = db.Column(db.Float)  # 压力
    current = db.Column(db.Float)  # 电流
    voltage = db.Column(db.Float)  # 电压
    other_params = db.Column(db.JSON)  # 其他参数
    timestamp = db.Column(db.DateTime, default=datetime.now, index=True)

    # 关联关系
    equipment = db.relationship('Equipment', back_populates='monitoring_data')


class PredictionResult(db.Model):
    """故障预测结果表"""
    __tablename__ = 'prediction_results'

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipment.id'), nullable=False)
    prediction_time = db.Column(db.DateTime, default=datetime.now, index=True)
    model_version = db.Column(db.String(50))  # 模型版本
    fault_probability = db.Column(db.Float)  # 故障概率
    remaining_life = db.Column(db.Float)  # 剩余寿命（小时）
    suspected_component = db.Column(db.String(200))  # 可疑部件
    confidence = db.Column(db.Float)  # 置信度
    recommendation = db.Column(db.Text)  # 建议措施

    # 实际结果（用于模型评估）
    actual_fault = db.Column(db.Boolean)  # 是否实际发生故障
    actual_fault_time = db.Column(db.DateTime)  # 实际故障时间


# ==================== 维护管理模型 ====================

class MaintenanceTask(db.Model):
    """维保任务表"""
    __tablename__ = 'maintenance_tasks'

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipment.id'), nullable=False, index=True)
    task_type = db.Column(db.String(50), nullable=False)  # preventive预防性, predictive预测性, corrective纠正性
    priority = db.Column(db.String(20))  # low, medium, high, urgent
    status = db.Column(db.String(20), default='pending')  # pending待分配, assigned已分配, in_progress执行中, completed已完成, overdue逾期

    # 任务信息
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    scheduled_date = db.Column(db.DateTime)  # 计划时间
    deadline = db.Column(db.DateTime)  # 截止时间

    # 人员分配
    assigned_to = db.Column(db.Integer, db.ForeignKey('users.id'))  # 负责人
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))  # 创建人

    # 执行记录
    start_time = db.Column(db.DateTime)  # 实际开始时间
    complete_time = db.Column(db.DateTime)  # 实际完成时间
    work_hours = db.Column(db.Float)  # 工时
    replaced_parts = db.Column(db.JSON)  # 更换部件清单
    materials_used = db.Column(db.JSON)  # 使用物料清单
    maintenance_notes = db.Column(db.Text)  # 维保记录
    post_params = db.Column(db.JSON)  # 维保后参数

    # 跟踪期
    follow_up_days = db.Column(db.Integer, default=7)  # 跟踪天数
    is_recurring = db.Column(db.Boolean, default=False)  # 是否复发

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    # 关联关系
    equipment = db.relationship('Equipment', back_populates='maintenance_tasks')
    assigned_user = db.relationship('User', foreign_keys=[assigned_to])
    creator = db.relationship('User', foreign_keys=[created_by])


class FaultRecord(db.Model):
    """故障记录表"""
    __tablename__ = 'fault_records'

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipment.id'), nullable=False, index=True)
    fault_type = db.Column(db.String(100))  # 故障类型
    severity = db.Column(db.String(20))  # low, medium, high, critical

    # 报告信息
    reported_by = db.Column(db.Integer, db.ForeignKey('users.id'))  # 报告人
    reported_time = db.Column(db.DateTime, default=datetime.now)
    description = db.Column(db.Text)  # 故障描述
    symptoms = db.Column(db.Text)  # 故障现象
    attachments = db.Column(db.JSON)  # 附件（照片、视频）

    # 处理信息
    handled_by = db.Column(db.Integer, db.ForeignKey('users.id'))  # 处理人
    handle_time = db.Column(db.DateTime)  # 处理时间
    root_cause = db.Column(db.Text)  # 根本原因
    solution = db.Column(db.Text)  # 解决方案
    parts_replaced = db.Column(db.JSON)  # 更换部件

    # 状态
    status = db.Column(db.String(20), default='reported')  # reported已报告, assigned已分配, in_progress处理中, resolved已解决, recurred已复发

    # 评分
    report_quality_score = db.Column(db.Integer)  # 报告质量评分（1-5分）

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    # 关联关系
    equipment = db.relationship('Equipment', back_populates='fault_records')
    reporter = db.relationship('User', foreign_keys=[reported_by])
    handler = db.relationship('User', foreign_keys=[handled_by])


class Material(db.Model):
    """维保物料库表"""
    __tablename__ = 'materials'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False)  # 物料编号
    name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100))  # 类别：轴承、密封件、润滑油等
    specification = db.Column(db.String(200))  # 规格
    unit = db.Column(db.String(20))  # 单位

    # 库存信息
    stock_quantity = db.Column(db.Integer, default=0)  # 库存数量
    min_stock = db.Column(db.Integer)  # 最小库存
    max_stock = db.Column(db.Integer)  # 最大库存

    # 采购信息
    supplier = db.Column(db.String(200))  # 供应商
    purchase_cycle = db.Column(db.Integer)  # 采购周期（天）
    unit_price = db.Column(db.Float)  # 单价

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)


# ==================== 操作记录模型 ====================

class OperationRecord(db.Model):
    """设备操作记录表"""
    __tablename__ = 'operation_records'

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipment.id'), nullable=False, index=True)
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    operation_type = db.Column(db.String(50))  # startup启动, shutdown停机, parameter_adjust参数调整
    operation_time = db.Column(db.DateTime, default=datetime.now)

    # 操作详情
    operation_content = db.Column(db.Text)  # 操作内容
    parameters_before = db.Column(db.JSON)  # 操作前参数
    parameters_after = db.Column(db.JSON)  # 操作后参数
    notes = db.Column(db.Text)  # 备注

    # SOP确认
    sop_confirmed = db.Column(db.Boolean, default=False)  # 是否确认SOP

    # 关联关系
    equipment = db.relationship('Equipment', back_populates='operation_records')
    operator = db.relationship('User', foreign_keys=[operator_id], backref='operation_records')


class AnomalyReport(db.Model):
    """异常上报表"""
    __tablename__ = 'anomaly_reports'

    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.Integer, db.ForeignKey('equipment.id'), nullable=False)
    reporter_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # 异常信息
    anomaly_type = db.Column(db.String(100))  # 异常类型：异响、漏油、参数超标等
    severity = db.Column(db.String(20))  # low, medium, high
    description = db.Column(db.Text)  # 描述
    attachments = db.Column(db.JSON)  # 附件（照片、视频）

    # 处理状态
    status = db.Column(db.String(20), default='pending')  # pending待受理, processing处理中, resolved已解决
    handler_id = db.Column(db.Integer, db.ForeignKey('users.id'))  # 处理人

    # 评分
    report_score = db.Column(db.Integer)  # 上报质量评分

    # 时间戳
    reported_time = db.Column(db.DateTime, default=datetime.now)
    handled_time = db.Column(db.DateTime)
    resolved_time = db.Column(db.DateTime)
    equipment = db.relationship('Equipment', foreign_keys=[equipment_id])
    reporter = db.relationship('User', foreign_keys=[reporter_id], backref='reported_anomalies')
    handler = db.relationship('User', foreign_keys=[handler_id], backref='handled_anomalies')


# ==================== 论坛模型 ====================

class ForumSection(db.Model):
    """论坛分区表"""
    __tablename__ = 'forum_sections'

    id = db.Column(db.Integer, primary_key=True)
    section_id = db.Column(db.String(50), unique=True, nullable=False)  # fault, operation, maintenance, feedback
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    icon = db.Column(db.String(100))
    sort_order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.now)

    # 关联关系
    posts = db.relationship('ForumPost', back_populates='section', cascade='all, delete-orphan')


class ForumPost(db.Model):
    """论坛帖子表"""
    __tablename__ = 'forum_posts'

    id = db.Column(db.Integer, primary_key=True)
    section_id = db.Column(db.Integer, db.ForeignKey('forum_sections.id'), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # 帖子内容
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    attachments = db.Column(db.JSON)  # 附件列表

    # 关联设备
    related_equipment_id = db.Column(db.Integer, db.ForeignKey('equipment.id'))  # 关联设备

    # 状态
    is_pinned = db.Column(db.Boolean, default=False)  # 是否置顶
    is_featured = db.Column(db.Boolean, default=False)  # 是否精华
    is_locked = db.Column(db.Boolean, default=False)  # 是否锁定
    is_approved = db.Column(db.Boolean, default=True)  # 是否审核通过

    # 统计
    view_count = db.Column(db.Integer, default=0)
    like_count = db.Column(db.Integer, default=0)
    reply_count = db.Column(db.Integer, default=0)

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    last_reply_at = db.Column(db.DateTime)

    # 关联关系
    section = db.relationship('ForumSection', back_populates='posts')
    replies = db.relationship('ForumReply', back_populates='post', cascade='all, delete-orphan')
    author = db.relationship('User', foreign_keys=[author_id], backref='posts')
    related_equipment = db.relationship('Equipment', foreign_keys=[related_equipment_id])


class ForumReply(db.Model):
    """论坛回复表"""
    __tablename__ = 'forum_replies'

    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('forum_posts.id'), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    parent_reply_id = db.Column(db.Integer, db.ForeignKey('forum_replies.id'))  # 父回复ID（支持楼中楼）

    # 回复内容
    content = db.Column(db.Text, nullable=False)
    attachments = db.Column(db.JSON)

    # 状态
    is_approved = db.Column(db.Boolean, default=True)
    like_count = db.Column(db.Integer, default=0)

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    # 关联关系
    post = db.relationship('ForumPost', back_populates='replies')
    author = db.relationship('User', foreign_keys=[author_id], backref='replies')


# ==================== 知识库模型 ====================

class KnowledgeCategory(db.Model):
    """知识库分类表"""
    __tablename__ = 'knowledge_categories'

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.String(50), unique=True, nullable=False)  # sop, fault_cases, maintenance_guide, safety
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    icon = db.Column(db.String(100))
    sort_order = db.Column(db.Integer, default=0)

    # 权限控制
    view_roles = db.Column(db.JSON)  # 允许查看的角色列表

    created_at = db.Column(db.DateTime, default=datetime.now)

    # 关联关系
    articles = db.relationship('KnowledgeArticle', back_populates='category', cascade='all, delete-orphan')


class KnowledgeArticle(db.Model):
    """知识库文章表"""
    __tablename__ = 'knowledge_articles'

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('knowledge_categories.id'), nullable=False, index=True)

    # 分类标签
    equipment_type = db.Column(db.String(100))  # 设备类型
    workshop = db.Column(db.String(100))  # 车间
    tags = db.Column(db.JSON)  # 标签列表

    # 文章内容
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    content_type = db.Column(db.String(20), default='markdown')  # markdown, html
    attachments = db.Column(db.JSON)  # 附件（图片、视频、PDF等）

    # 作者与审核
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'))

    # 状态
    status = db.Column(db.String(20), default='draft')  # draft草稿, pending_review待审核, approved已发布, archived已归档
    is_featured = db.Column(db.Boolean, default=False)  # 是否推荐

    # 版本控制
    version = db.Column(db.Integer, default=1)

    # 统计
    view_count = db.Column(db.Integer, default=0)
    helpful_count = db.Column(db.Integer, default=0)

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    published_at = db.Column(db.DateTime)

    # 关联关系
    category = db.relationship('KnowledgeCategory', back_populates='articles')
    feedback = db.relationship('KnowledgeFeedback', back_populates='article', cascade='all, delete-orphan')
    author = db.relationship('User', foreign_keys=[author_id])
    reviewer = db.relationship('User', foreign_keys=[reviewer_id])


class KnowledgeFeedback(db.Model):
    """知识库反馈表"""
    __tablename__ = 'knowledge_feedback'

    id = db.Column(db.Integer, primary_key=True)
    article_id = db.Column(db.Integer, db.ForeignKey('knowledge_articles.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # 反馈类型
    feedback_type = db.Column(db.String(50))  # suggestion修改建议, correction错误纠正, addition补充内容
    content = db.Column(db.Text, nullable=False)

    # 状态
    status = db.Column(db.String(20), default='pending')  # pending待处理, approved已采纳, rejected已拒绝
    admin_response = db.Column(db.Text)  # 管理员回复

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now)
    processed_at = db.Column(db.DateTime)

    # 关联关系
    article = db.relationship('KnowledgeArticle', back_populates='feedback')
    user = db.relationship('User', foreign_keys=[user_id], backref='knowledge_feedback')


# ==================== 系统模型 ====================

class MLModel(db.Model):
    """机器学习模型管理表"""
    __tablename__ = 'ml_models'

    id = db.Column(db.Integer, primary_key=True)
    model_name = db.Column(db.String(100), nullable=False)
    model_type = db.Column(db.String(50))  # LSTM, RandomForest, etc.
    version = db.Column(db.String(50), nullable=False)
    file_path = db.Column(db.String(255))

    # 性能指标
    accuracy = db.Column(db.Float)
    precision = db.Column(db.Float)
    recall = db.Column(db.Float)
    f1_score = db.Column(db.Float)

    # 配置
    prediction_frequency = db.Column(db.Integer)  # 预测频率（小时）
    is_active = db.Column(db.Boolean, default=False)  # 是否启用

    # 训练信息
    training_date = db.Column(db.DateTime)
    training_samples = db.Column(db.Integer)  # 训练样本数

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)


class OperationLog(db.Model):
    """操作日志表"""
    __tablename__ = 'operation_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    operation_type = db.Column(db.String(100))  # 操作类型
    operation_module = db.Column(db.String(100))  # 操作模块
    operation_content = db.Column(db.Text)  # 操作内容
    ip_address = db.Column(db.String(45))
    timestamp = db.Column(db.DateTime, default=datetime.now, index=True)

    # 关联关系
    user = db.relationship('User', back_populates='operation_logs')


class SystemConfig(db.Model):
    """系统配置表"""
    __tablename__ = 'system_config'

    id = db.Column(db.Integer, primary_key=True)
    config_key = db.Column(db.String(100), unique=True, nullable=False)
    config_value = db.Column(db.Text)
    config_type = db.Column(db.String(20))  # string, int, float, json, bool
    description = db.Column(db.String(255))
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
