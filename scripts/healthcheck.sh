#!/bin/bash
# Hermes XMPP Gateway — 健康检查脚本
# 返回 0=正常, 1=异常

IPC_DIR="${1:-/tmp/xmpp_gateway}"
PID_FILE="/tmp/xmpp_gateway.pid"
GATEWAY_SCRIPT="${2:-$HOME/.local/bin/hermes-xmpp-gateway}"
CONF_PATH="${3:-$HOME/.hermes-xmpp.conf}"

echo "=== Hermes XMPP Gateway 健康检查 ==="
echo ""

# 1. 检查 PID
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        echo "✅ 进程运行中 (PID: $PID)"
    else
        echo "❌ 进程已停止 (PID: $PID 不存在)"
        exit 1
    fi
else
    # 回退: 搜索进程
    GATEWAY_PID=$(pgrep -f "hermes-xmpp-gateway.py" | head -1)
    if [ -n "$GATEWAY_PID" ]; then
        echo "✅ 进程运行中 (PID: $GATEWAY_PID)"
    else
        echo "❌ 未找到网关进程"
        exit 1
    fi
fi

# 2. 检查日志
LOG_FILE="$IPC_DIR/daemon.log"
if [ -f "$LOG_FILE" ]; then
    LAST_LINE=$(tail -1 "$LOG_FILE")
    echo "📋 最新日志: $LAST_LINE"
else
    echo "⚠️  日志文件不存在"
fi

# 3. 检查 API Server
API_BASE="http://127.0.0.1:8642"
if command -v curl &>/dev/null; then
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" "$API_BASE/v1/models" 2>/dev/null || echo "000")
    if [ "$HTTP_CODE" != "000" ]; then
        echo "✅ Hermes API Server 可达 (HTTP $HTTP_CODE)"
    else
        echo "⚠️  Hermes API Server 不可达"
    fi
fi

# 4. 检查 XMPP 服务器
XMPP_HOST=$(grep -oP 'server_host\s*=\s*\K\S+' "$CONF_PATH" 2>/dev/null || echo "")
if [ -n "$XMPP_HOST" ]; then
    if nc -z -w3 "$XMPP_HOST" 5222 2>/dev/null; then
        echo "✅ XMPP 服务器 $XMPP_HOST:5222 可达"
    else
        echo "⚠️  XMPP 服务器 $XMPP_HOST:5222 不可达"
    fi
fi

echo ""
echo "✅ 检查完成"
exit 0
