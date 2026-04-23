#!/usr/bin/env python3
"""
验证 Material You 升级是否成功
"""

import os
import re

def check_file_exists(file_path):
    """检查文件是否存在"""
    return os.path.exists(file_path)

def check_css_in_template(file_path, css_name):
    """检查模板是否包含指定的 CSS"""
    if not os.path.exists(file_path):
        return False

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
        return css_name in content

def main():
    print("=" * 70)
    print("Material You Upgrade Verification")
    print("=" * 70)

    # 检查 CSS 文件
    print("\n[1] Checking CSS files...")
    css_files = [
        'static/css/material-you.css',
        'static/css/dashboard-components.css'
    ]

    for css_file in css_files:
        if check_file_exists(css_file):
            size = os.path.getsize(css_file) / 1024
            print(f"  [OK] {css_file} ({size:.1f} KB)")
        else:
            print(f"  [ERROR] {css_file} NOT FOUND")

    # 检查 base.html
    print("\n[2] Checking base.html...")
    base_html = 'templates/base.html'
    if check_css_in_template(base_html, 'material-you.css'):
        print(f"  [OK] {base_html} includes material-you.css")
    else:
        print(f"  [ERROR] {base_html} missing material-you.css")

    if check_css_in_template(base_html, 'data-role'):
        print(f"  [OK] {base_html} has dynamic theme support")
    else:
        print(f"  [ERROR] {base_html} missing data-role attribute")

    # 检查登录页面
    print("\n[3] Checking login page...")
    login_html = 'templates/auth/login.html'
    if check_css_in_template(login_html, 'md-input-login'):
        print(f"  [OK] {login_html} upgraded to Material You")
    else:
        print(f"  [ERROR] {login_html} not upgraded")

    # 检查所有模板
    print("\n[4] Checking all templates...")
    template_dirs = [
        'templates/admin',
        'templates/operator',
        'templates/maintenance',
        'templates/knowledge',
        'templates/forum',
        'templates/ai'
    ]

    total_templates = 0
    upgraded_templates = 0

    for template_dir in template_dirs:
        if not os.path.exists(template_dir):
            continue

        for filename in os.listdir(template_dir):
            if filename.endswith('.html'):
                total_templates += 1
                file_path = os.path.join(template_dir, filename)

                if check_css_in_template(file_path, 'dashboard-components.css'):
                    upgraded_templates += 1
                    print(f"  [OK] {file_path}")
                else:
                    print(f"  [SKIP] {file_path} (no dashboard-components.css)")

    # 统计
    print("\n" + "=" * 70)
    print(f"Summary:")
    print(f"  Total templates checked: {total_templates}")
    print(f"  Upgraded templates: {upgraded_templates}")
    print(f"  Success rate: {upgraded_templates/total_templates*100:.1f}%")
    print("=" * 70)

    # 检查文档
    print("\n[5] Checking documentation...")
    if check_file_exists('MATERIAL_YOU_UPGRADE.md'):
        print(f"  [OK] MATERIAL_YOU_UPGRADE.md exists")
    else:
        print(f"  [ERROR] MATERIAL_YOU_UPGRADE.md NOT FOUND")

    print("\n" + "=" * 70)
    if upgraded_templates == total_templates:
        print("✓ All checks passed! Material You upgrade successful!")
    else:
        print("⚠ Some templates may need manual review")
    print("=" * 70)

if __name__ == '__main__':
    main()
