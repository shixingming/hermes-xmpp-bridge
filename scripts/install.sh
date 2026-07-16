#!/bin/bash
# Hermes XMPP Gateway — 一键安装脚本
# 用法: bash install.sh [venv_path] [config_path]
# 默认 venv 路径: ~/xmpp
# 默认配置路径: ~/.hermes-xmpp.conf

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"

VENV_DIR="${1:-$HOME/xmpp}"
CONF_PATH="${2:-$HOME/.hermes-xmpp.conf}"
GATEWAY_SCRIPT="$HOME/.local/bin/hermes-xmpp-gateway"
SERVICE_NAME="hermes-xmpp-gateway.service"

echo "=========================================="
echo " Hermes XMPP Gateway 安装"
echo "=========================================="
echo "虚拟环境: $VENV_DIR"
echo "配置文件: $CONF_PATH"
echo ""

# 1. 检查 Python3
echo "[1/5] 🔍 检查 Python3..."
PYTHON=$(command -v python3 || command -v python)
if [ -z "$PYTHON" ]; then
    echo "❌ 未找到 Python3"
    exit 1
fi
echo "  ✅ Python: $($PYTHON --version)"

# 2. 创建虚拟环境
echo "[2/5] 📦 创建虚拟环境..."
if [ ! -d "$VENV_DIR" ]; then
    $PYTHON -m venv "$VENV_DIR"
    echo "  ✅ 虚拟环境已创建"
else
    echo "  ⚠️  虚拟环境已存在，跳过"
fi

source "$VENV_DIR/bin/activate"

# 3. 安装依赖
echo "[3/5] 📥 安装依赖..."
pip install -U pip -q
pip install slixmpp -q
echo "  ✅ slixmpp 安装完成"

# 4. 安装网关脚本
echo "[4/5] 🔗 安装网关脚本..."
mkdir -p "$HOME/.local/bin"
cat > "$GATEWAY_SCRIPT" << 'WRAPPER'
#!/bin/bash
# Hermes XMPP Gateway 启动包装器
VENV="__VENV_DIR__"
SCRIPT="__REPO_DIR__/src/hermes-xmpp-gateway.py"
if [ ! -f "$VENV/bin/activate" ]; then
    echo "❌ venv 不存在: $VENV"
    echo "请重新运行 install.sh"
    exit 1
fi
source "$VENV/bin/activate"
exec python3 "$SCRIPT" "$@"
WRAPPER
sed -i "s|__VENV_DIR__|$VENV_DIR|g" "$GATEWAY_SCRIPT"
sed -i "s|__REPO_DIR__|$REPO_DIR|g" "$GATEWAY_SCRIPT"
chmod +x "$GATEWAY_SCRIPT"
echo "  ✅ 网关脚本: $GATEWAY_SCRIPT"

# 5. 配置文件
echo "[5/5] ⚙️  配置文件..."
if [ ! -f "$CONF_PATH" ]; then
    cp "$REPO_DIR/config/hermes-xmpp.conf.example" "$CONF_PATH"
    echo "  ⚠️  请编辑 $CONF_PATH 填入你的 XMPP 账号和 API Key"
else
    echo "  ✅ 配置文件已存在: $CONF_PATH"
fi

echo ""
echo "=========================================="
echo " ✅ 安装完成！"
echo "=========================================="
echo ""
echo "下一步:"
echo "  1. 编辑配置文件: nano $CONF_PATH"
echo "  2. 启动网关: $GATEWAY_SCRIPT"
echo "  3. 设为系统服务:"
echo "     cp $REPO_DIR/config/hermes-xmpp-gateway.service \\"
echo "        ~/.config/systemd/user/"
echo "     systemctl --user daemon-reload"
echo "     systemctl --user enable --now hermes-xmpp-gateway.service"
echo ""
