#!/usr/bin/env python3
"""
批量更新模板文件，添加 Material You 样式引用
"""

import os
import re

# 需要更新的模板文件列表（排除 base.html 和 login.html）
TEMPLATE_FILES = [
    # Admin
    'templates/admin/dashboard.html',
    'templates/admin/users.html',
    'templates/admin/user_form.html',
    'templates/admin/equipment.html',
    'templates/admin/equipment_form.html',
    'templates/admin/reports.html',
    'templates/admin/ml.html',
    'templates/admin/system.html',

    # Operator
    'templates/operator/dashboard.html',
    'templates/operator/equipment.html',
    'templates/operator/report_anomaly.html',
    'templates/operator/anomalies.html',
    'templates/operator/sop.html',

    # Maintenance
    'templates/maintenance/dashboard.html',
    'templates/maintenance/tasks.html',
    'templates/maintenance/task_form.html',
    'templates/maintenance/task_execute.html',
    'templates/maintenance/faults.html',
    'templates/maintenance/fault_handle.html',
    'templates/maintenance/monitor.html',

    # Knowledge & Forum
    'templates/knowledge/index.html',
    'templates/knowledge/category.html',
    'templates/knowledge/article.html',
    'templates/forum/index.html',
    'templates/forum/section.html',
    'templates/forum/post.html',
    'templates/forum/create_post.html',
    'templates/forum/admin_posts.html',

    # AI
    'templates/ai/assistant.html',
]

CSS_LINK = '''<link rel="stylesheet" href="{{ url_for('static', filename='css/dashboard-components.css') }}">'''

def update_template(file_path):
    """更新单个模板文件"""
    if not os.path.exists(file_path):
        print(f"[SKIP] File not found: {file_path}")
        return False

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # 检查是否已经包含了 dashboard-components.css
    if 'dashboard-components.css' in content:
        print(f"[OK] Already updated: {file_path}")
        return True

    # 查找 {% block extra_css %} 或 {% block content %}
    # 在 {% block content %} 之前添加 {% block extra_css %}

    if '{% block extra_css %}' in content:
        # 已有 extra_css block，在其中添加
        pattern = r'({% block extra_css %})'
        replacement = r'\1\n' + CSS_LINK
        new_content = re.sub(pattern, replacement, content, count=1)
    elif '{% block content %}' in content:
        # 没有 extra_css block，在 content block 之前添加
        pattern = r'({% block content %})'
        replacement = f'{{%  block extra_css %}}\n{CSS_LINK}\n{{%  endblock %}}\n\n\\1'
        new_content = re.sub(pattern, replacement, content, count=1)
    else:
        print(f"[ERROR] Cannot find insertion point: {file_path}")
        return False

    # 写回文件
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(new_content)

    print(f"[SUCCESS] Updated: {file_path}")
    return True

def main():
    """主函数"""
    print("=" * 60)
    print("Batch updating template files...")
    print("=" * 60)

    success_count = 0
    fail_count = 0

    for template_file in TEMPLATE_FILES:
        if update_template(template_file):
            success_count += 1
        else:
            fail_count += 1

    print("\n" + "=" * 60)
    print(f"Update complete! Success: {success_count}, Failed: {fail_count}")
    print("=" * 60)

if __name__ == '__main__':
    main()
