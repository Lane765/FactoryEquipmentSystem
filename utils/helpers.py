"""
辅助函数模块
包含各种通用辅助函数
"""
import os
import hashlib
from datetime import datetime, date
from werkzeug.utils import secure_filename
from flask import current_app
import json


def allowed_file(filename):
    """检查文件扩展名是否允许"""
    if '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    return ext in current_app.config['ALLOWED_EXTENSIONS']


def save_uploaded_file(file, subfolder=''):
    """保存上传文件并返回文件路径

    Args:
        file: 上传的文件对象
        subfolder: 子文件夹名称（可选）

    Returns:
        str: 文件相对路径，如果保存失败返回None
    """
    if file and allowed_file(file.filename):
        # 生成安全的文件名
        filename = secure_filename(file.filename)

        # 添加时间戳避免重名
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        name, ext = os.path.splitext(filename)
        filename = f"{name}_{timestamp}{ext}"

        # 创建保存路径
        upload_folder = current_app.config['UPLOAD_FOLDER']
        if subfolder:
            upload_folder = os.path.join(upload_folder, subfolder)

        # 确保目录存在
        os.makedirs(upload_folder, exist_ok=True)

        # 保存文件
        filepath = os.path.join(upload_folder, filename)
        file.save(filepath)

        # 返回相对路径（用于存储在数据库中）
        relative_path = os.path.join(subfolder, filename) if subfolder else filename
        return relative_path

    return None


def get_file_hash(filepath):
    """计算文件MD5哈希值"""
    md5_hash = hashlib.md5()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            md5_hash.update(chunk)
    return md5_hash.hexdigest()


def format_datetime(dt, format_string='%Y-%m-%d %H:%M:%S'):
    """格式化日期时间"""
    if dt is None:
        return ''
    if isinstance(dt, str):
        return dt
    return dt.strftime(format_string)


def format_date(d, format_string='%Y-%m-%d'):
    """格式化日期"""
    if d is None:
        return ''
    if isinstance(d, str):
        return d
    return d.strftime(format_string)


def parse_datetime(datetime_str, format_string='%Y-%m-%d %H:%M:%S'):
    """解析日期时间字符串"""
    try:
        return datetime.strptime(datetime_str, format_string)
    except:
        return None


def parse_date(date_str, format_string='%Y-%m-%d'):
    """解析日期字符串"""
    try:
        return datetime.strptime(date_str, format_string).date()
    except:
        return None


def get_time_ago(dt):
    """获取相对时间描述（多久之前）"""
    if not dt:
        return ''

    now = datetime.now()
    diff = now - dt

    seconds = diff.total_seconds()
    if seconds < 60:
        return 'just now'
    elif seconds < 3600:
        minutes = int(seconds / 60)
        return f'{minutes} minute(s) ago'
    elif seconds < 86400:
        hours = int(seconds / 3600)
        return f'{hours} hour(s) ago'
    elif seconds < 2592000:  # 30天
        days = int(seconds / 86400)
        return f'{days} day(s) ago'
    elif seconds < 31536000:  # 365天
        months = int(seconds / 2592000)
        return f'{months} month(s) ago'
    else:
        years = int(seconds / 31536000)
        return f'{years} year(s) ago'


def paginate(query, page, per_page):
    """分页辅助函数

    Args:
        query: SQLAlchemy查询对象
        page: 当前页码
        per_page: 每页条数

    Returns:
        dict: 包含items, total, page, per_page, pages等信息
    """
    total = query.count()
    items = query.limit(per_page).offset((page - 1) * per_page).all()
    pages = (total + per_page - 1) // per_page

    return {
        'items': items,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': pages,
        'has_prev': page > 1,
        'has_next': page < pages,
        'prev_page': page - 1 if page > 1 else None,
        'next_page': page + 1 if page < pages else None
    }


def json_serial(obj):
    """JSON序列化辅助函数，处理datetime和date对象"""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Type {type(obj)} not serializable")


def safe_json_loads(json_str, default=None):
    """安全地解析JSON字符串"""
    try:
        return json.loads(json_str) if json_str else default
    except:
        return default


def safe_json_dumps(obj):
    """安全地转换为JSON字符串"""
    try:
        return json.dumps(obj, default=json_serial, ensure_ascii=False)
    except:
        return '{}'


def truncate_text(text, length=100, suffix='...'):
    """截断文本"""
    if not text:
        return ''
    if len(text) <= length:
        return text
    return text[:length] + suffix


def get_client_ip(request):
    """获取客户端IP地址"""
    if request.headers.get('X-Forwarded-For'):
        return request.headers.get('X-Forwarded-For').split(',')[0]
    elif request.headers.get('X-Real-IP'):
        return request.headers.get('X-Real-IP')
    else:
        return request.remote_addr


def calculate_percentage(part, total, decimal_places=2):
    """计算百分比"""
    if total == 0:
        return 0
    return round((part / total) * 100, decimal_places)


def generate_code(prefix, number, length=6):
    """生成编号

    Args:
        prefix: 前缀
        number: 数字
        length: 数字部分长度

    Returns:
        str: 如 'EQ-000001'
    """
    return f"{prefix}-{str(number).zfill(length)}"


def check_threshold(value, threshold, comparison='gt'):
    """检查阈值

    Args:
        value: 当前值
        threshold: 阈值
        comparison: 比较方式 ('gt', 'gte', 'lt', 'lte', 'eq')

    Returns:
        bool: 是否超过阈值
    """
    if value is None or threshold is None:
        return False

    if comparison == 'gt':
        return value > threshold
    elif comparison == 'gte':
        return value >= threshold
    elif comparison == 'lt':
        return value < threshold
    elif comparison == 'lte':
        return value <= threshold
    elif comparison == 'eq':
        return value == threshold
    return False


def bytes_to_human_readable(bytes_size):
    """将字节数转换为人类可读格式"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.2f} PB"


def sanitize_filename(filename):
    """清理文件名，移除非法字符"""
    import re
    # 移除非法字符
    filename = re.sub(r'[<>:"/\\|?*]', '', filename)
    # 限制长度
    if len(filename) > 200:
        name, ext = os.path.splitext(filename)
        filename = name[:200-len(ext)] + ext
    return filename


class DateTimeEncoder(json.JSONEncoder):
    """自定义JSON编码器，支持datetime和date"""
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.strftime('%Y-%m-%d %H:%M:%S')
        elif isinstance(obj, date):
            return obj.strftime('%Y-%m-%d')
        return super().default(obj)
