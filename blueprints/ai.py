"""
AI助手蓝图
智能问答功能
"""
from flask import Blueprint, render_template, request, jsonify
from flask_login import current_user, login_required
from utils.ai_utils import get_ai_client
from datetime import date
from database.models import db, SystemConfig

ai_bp = Blueprint('ai', __name__, url_prefix='/ai')


@ai_bp.route('/assistant')
@login_required
def assistant():
    """AI助手页面"""
    return render_template('ai/assistant.html')


@ai_bp.route('/api/chat', methods=['POST'])
@login_required
def api_chat():
    """聊天API"""
    ai_client = get_ai_client()

    # 检查每日调用限制
    can_call, message = ai_client.check_daily_limit(current_user)
    if not can_call:
        return jsonify({
            'success': False,
            'error': message
        })

    # 获取用户消息
    data = request.get_json()
    user_message = data.get('message', '')

    if not user_message:
        return jsonify({
            'success': False,
            'error': 'Message cannot be empty'
        })

    # 构建对话消息
    messages = [
        {'role': 'user', 'content': user_message}
    ]

    # 调用AI模型
    result = ai_client.chat(messages)

    # 增加调用次数
    if result.get('success'):
        ai_client.increment_call_count(current_user)

    # 如果API调用失败，返回模拟回复
    if not result.get('success') and result.get('mock_response'):
        return jsonify({
            'success': True,
            'response': result['mock_response'],
            'is_mock': True,
            'error_message': result.get('error')
        })

    return jsonify(result)


@ai_bp.route('/api/diagnose', methods=['POST'])
@login_required
def api_diagnose():
    """故障诊断API"""
    if current_user.role not in ['admin', 'maintenance']:
        return jsonify({
            'success': False,
            'error': 'Insufficient permissions'
        })

    ai_client = get_ai_client()

    # 检查调用限制
    can_call, message = ai_client.check_daily_limit(current_user)
    if not can_call:
        return jsonify({
            'success': False,
            'error': message
        })

    # 获取参数
    data = request.get_json()
    equipment_info = data.get('equipment_info', {})
    fault_description = data.get('fault_description', '')
    monitoring_data = data.get('monitoring_data')

    if not fault_description:
        return jsonify({
            'success': False,
            'error': 'Fault description cannot be empty'
        })

    # 调用诊断功能
    result = ai_client.diagnose_fault(equipment_info, fault_description, monitoring_data)

    # 增加调用次数
    if result.get('success'):
        ai_client.increment_call_count(current_user)

    # 如果API调用失败，返回模拟回复
    if not result.get('success') and result.get('mock_response'):
        return jsonify({
            'success': True,
            'response': result['mock_response'],
            'is_mock': True
        })

    return jsonify(result)


@ai_bp.route('/api/explain-sop', methods=['POST'])
@login_required
def api_explain_sop():
    """SOP解释API"""
    ai_client = get_ai_client()

    # 检查调用限制
    can_call, message = ai_client.check_daily_limit(current_user)
    if not can_call:
        return jsonify({
            'success': False,
            'error': message
        })

    # 获取参数
    data = request.get_json()
    equipment_type = data.get('equipment_type', '')
    operation_step = data.get('operation_step', '')

    if not equipment_type or not operation_step:
        return jsonify({
            'success': False,
            'error': 'Required parameters are missing'
        })

    # 调用SOP解释功能
    result = ai_client.explain_sop(equipment_type, operation_step)

    # 增加调用次数
    if result.get('success'):
        ai_client.increment_call_count(current_user)

    # 如果API调用失败，返回模拟回复
    if not result.get('success') and result.get('mock_response'):
        return jsonify({
            'success': True,
            'response': result['mock_response'],
            'is_mock': True
        })

    return jsonify(result)


@ai_bp.route('/api/usage')
@login_required
def api_usage():
    """获取用户调用统计"""
    from flask import current_app

    if current_user.ai_calls_reset_date != date.today():
        current_user.ai_calls_today = 0
        current_user.ai_calls_reset_date = date.today()
        db.session.commit()

    limits = {}
    rows = SystemConfig.query.filter(SystemConfig.config_key.in_([
        'ai_limit_operator', 'ai_limit_maintenance', 'ai_limit_admin'
    ])).all()
    for row in rows:
        try:
            limits[row.config_key.split('_')[-1]] = int(row.config_value)
        except (TypeError, ValueError):
            pass

    if not limits:
        daily_limits = current_app.config.get('AI_DAILY_CALL_LIMIT', {})
        limits = {
            'operator': daily_limits.get('operator', 20),
            'maintenance': daily_limits.get('maintenance', 50),
            'admin': daily_limits.get('admin', 100)
        }

    user_limit = limits.get(current_user.role, 20)

    return jsonify({
        'success': True,
        'calls_today': current_user.ai_calls_today,
        'daily_limit': user_limit,
        'remaining': user_limit - current_user.ai_calls_today
    })
