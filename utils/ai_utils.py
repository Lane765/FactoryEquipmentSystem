"""
大模型API集成工具 - 百度文心一言 (硬编码版)
"""
import requests
import json
from datetime import datetime, date
from database.models import db, SystemConfig, KnowledgeArticle
from flask import current_app

API_KEY = "8yav5PANKOISc6sFLO02RfNr"
SECRET_KEY = "OqM5A2qrUKpBYiwxexkbPrfJMYlLLmXA"

def get_rep(history):
    try:
        token = get_access_token()
        if not token or token == 'None':
            return "API authentication failed. Please verify the network connection and credentials."
            
        url = "https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/ernie-speed-pro-128k?access_token=" + token

        payload = json.dumps({
            "messages": history
        }, ensure_ascii=False)
        headers = {
            'Content-Type': 'application/json'
        }

        response = requests.request("POST", url, headers=headers, data=payload.encode("utf-8"), timeout=30)

        # print(response.text) # 调试用
        
        # 将响应的文本解析为 JSON 字典
        data = json.loads(response.text)
        
        # 如果有错误码，返回错误信息
        if 'error_code' in data or 'error_msg' in data:
            return f"API error: {data.get('error_msg', 'Unknown error')}"
            
        # 从字典中获取 "result" 键对应的值
        result = data.get("result")
        if result:
            return result.replace('\n', '<br>')
        return "API returned an empty response"
            
    except requests.exceptions.Timeout:
        return "The request timed out. Please try again later."
    except json.JSONDecodeError:
        print("Response was not valid JSON")
        return "I could not generate a valid answer."
    except Exception as e:
        print(f"Request failed: {str(e)}")
        return "The AI service is temporarily unavailable."


def get_access_token():
    """
    使用 AK，SK 生成鉴权签名（Access Token）
    :return: access_token，或是None(如果错误)
    """
    try:
        url = "https://aip.baidubce.com/oauth/2.0/token"
        params = {"grant_type": "client_credentials", "client_id": API_KEY, "client_secret": SECRET_KEY}
        return str(requests.post(url, params=params, timeout=10).json().get("access_token"))
    except Exception as e:
        print(f"Failed to obtain access token: {str(e)}")
        return None

# 保持原有类结构以兼容其他代码调用，但内部使用新逻辑
class AIModelClient:
    def __init__(self):
        pass

    def check_daily_limit(self, user):
        limits = {}
        rows = SystemConfig.query.filter(SystemConfig.config_key.in_([
            'ai_limit_operator', 'ai_limit_maintenance', 'ai_limit_admin'
        ])).all()
        for r in rows:
            try:
                limits[r.config_key.split('_')[-1]] = int(r.config_value)
            except Exception:
                pass
        if not limits and current_app:
            cfg = current_app.config.get('AI_DAILY_CALL_LIMIT', {})
            limits = {
                'operator': cfg.get('operator', 20),
                'maintenance': cfg.get('maintenance', 50),
                'admin': cfg.get('admin', 100)
            }
        user_limit = limits.get(user.role, 20)

        today = date.today()
        if user.ai_calls_reset_date != today:
            user.ai_calls_today = 0
            user.ai_calls_reset_date = today
            db.session.commit()

        if user.ai_calls_today >= user_limit:
            return False, f"Daily AI usage limit reached ({user_limit} calls)"

        return True, "Allowed"

    def increment_call_count(self, user):
        user.ai_calls_today += 1
        db.session.commit()

    def chat(self, messages, temperature=0.7):
        # 转换messages格式适配get_rep
        # get_rep期望的是 [{"role": "user", "content": "..."}] 格式，这与chat参数一致
        response_text = get_rep(messages)
        
        # 构造兼容旧接口的返回格式
        error_markers = [
            "API error:",
            "I could not generate a valid answer.",
            "The AI service is temporarily unavailable.",
            "API authentication failed."
        ]
        success = not any(marker in response_text for marker in error_markers)
        
        return {
            'success': success,
            'response': response_text,
            'usage': {}
        }

    def diagnose_fault(self, equipment_info, fault_description, monitoring_data=None):
        prompt = f"""You are an experienced equipment maintenance specialist. Diagnose the equipment issue using the information below.

Equipment information:
- Name: {equipment_info.get('name', 'Unknown')}
- Model: {equipment_info.get('model', 'Unknown')}
- Category: {equipment_info.get('category', 'Unknown')}

Fault description:
{fault_description}
"""
        if monitoring_data:
            prompt += "\nLatest monitoring data:\n"
            for key, value in monitoring_data.items():
                prompt += f"- {key}: {value}\n"

        prompt += """
Please provide:
1. The most likely causes, ranked by probability
2. A detailed troubleshooting procedure
3. Preventive recommendations
4. Immediate mitigation steps if the issue is urgent

Reply in clear professional English."""

        messages = [{'role': 'user', 'content': prompt}]
        return self.chat(messages)

    def explain_sop(self, equipment_type, operation_step):
        prompt = f"""You are a professional equipment operations trainer. Explain the operation below in detail.

Equipment type: {equipment_type}
Operation step: {operation_step}

Please explain:
1. The purpose and importance of this step
2. The correct operating method
3. Precautions and safety requirements
4. Common mistakes and how to avoid them

Reply in clear, easy-to-understand English."""

        messages = [{'role': 'user', 'content': prompt}]
        return self.chat(messages)

    def answer_question(self, question, context=None, user_role=None):
        role_desc = {
            'admin': 'system administrator',
            'maintenance': 'maintenance technician',
            'operator': 'equipment operator'
        }
        system_context = "You are the AI assistant for a smart factory equipment management system. Focus on equipment operation, maintenance, diagnostics, and process questions."
        if user_role:
            system_context += f" The current user is a {role_desc.get(user_role, 'user')}."

        if context:
            user_prompt = f"{system_context}\n\nContext:\n{context}\n\nQuestion: {question}"
        else:
            user_prompt = f"{system_context}\n\nQuestion: {question}"

        messages = [{'role': 'user', 'content': user_prompt}]
        return self.chat(messages)

    def sync_knowledge_base(self):
        approved = KnowledgeArticle.query.filter_by(status='approved').all()
        count = len(approved)
        return {'success': True, 'synced_count': count, 'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

def get_ai_client():
    if not hasattr(get_ai_client, 'instance'):
        get_ai_client.instance = AIModelClient()
    return get_ai_client.instance
