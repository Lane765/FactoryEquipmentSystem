#!/bin/bash

echo "========================================"
echo "智能工厂设备管理系统 - 快速启动脚本"
echo "========================================"
echo ""

# 检查Python是否安装
if ! command -v python3 &> /dev/null; then
    echo "[错误] 未检测到Python3，请先安装Python 3.8或更高版本"
    exit 1
fi

echo "[1/4] 检查虚拟环境..."
if [ ! -d "venv" ]; then
    echo "虚拟环境不存在，正在创建..."
    python3 -m venv venv
    echo "虚拟环境创建成功！"
fi

echo ""
echo "[2/4] 激活虚拟环境..."
source venv/bin/activate

echo ""
echo "[3/4] 检查依赖包..."
if ! python -c "import flask" &> /dev/null; then
    echo "依赖包未安装，正在安装..."
    pip install -r requirements.txt
    echo "依赖包安装完成！"
fi

echo ""
echo "[4/4] 检查数据库..."
if [ ! -f "database/factory.db" ]; then
    echo "数据库不存在，正在初始化..."
    python database/init_db.py
    echo ""
fi

echo ""
echo "========================================"
echo "启动系统..."
echo "========================================"
echo "访问地址: http://localhost:5000"
echo ""
echo "测试账号:"
echo "  管理员: admin / admin123"
echo "  维护员: maintenance1 / main123"
echo "  操作员: operator1 / oper123"
echo ""
echo "按 Ctrl+C 停止服务器"
echo "========================================"
echo ""

python app.py
