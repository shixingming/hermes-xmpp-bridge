# 部署指南

## 前置要求

- Python 3.10+
- XMPP 服务器（Openfire / Prosody / ejabberd）— 已有账号
- Hermes Agent 已安装并启用 API Server

## 快速安装（推荐）

```bash
# 1. 克隆本仓库
git clone https://gitee.com/GeorgeBrown/hermes-xmpp-bridge.git
cd hermes-xmpp-bridge

# 2. 一键安装
bash scripts/install.sh

# 3. 编辑配置
nano ~/.hermes-xmpp.conf
```

配置文件模板如下：
```ini
[gateway]
jid = your-account@your-server.com
password = your-password
server_host = your-server.com
server_port = 5222
api_base = http://127.0.0.1:8642
api_key = your-hermes-api-key
```

## 手动安装

```bash
# 1. 创建虚拟环境
VENV_DIR="$HOME/xmpp"
python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"

# 2. 安装依赖
pip install slixmpp

# 3. 复制配置文件
cp config/hermes-xmpp.conf.example ~/.hermes-xmpp.conf
nano ~/.hermes-xmpp.conf

# 4. 启动
source "$VENV_DIR/bin/activate"
python3 src/hermes-xmpp-gateway.py
```

## 配置 Hermes API Server

在 Hermes 的 `.env` 文件中启用 API Server：

```bash
# ~/.hermes/.env
API_SERVER_ENABLED=true
API_SERVER_KEY=your-strong-secret-key-min-16-chars
API_SERVER_HOST=127.0.0.1
API_SERVER_PORT=8642
```

重启 Hermes gateway：
```bash
hermes gateway restart
```

## 设为系统服务（开机自启）

```bash
# 1. 复制 service 文件（先编辑路径）
cp config/hermes-xmpp-gateway.service ~/.config/systemd/user/

# 2. 编辑 service 文件中的 ExecStart 和 Environment 路径
nano ~/.config/systemd/user/hermes-xmpp-gateway.service

# 3. 启用服务
systemctl --user daemon-reload
systemctl --user enable --now hermes-xmpp-gateway.service

# 4. 确保用户进程在登出后继续运行
loginctl enable-linger $USER
```

## 验证部署

```bash
# 检查 XMPP 网关状态
bash scripts/healthcheck.sh

# 查看运行日志
tail -f /tmp/xmpp_gateway/daemon.log

# 通过 XMPP 发送消息给机器人账号
# 正常应收到 AI 回复
```

## Openfire 特定配置

Openfire 默认使用自签名证书，网关已内置跳过证书验证。

### 创建机器人账号

1. 登录 Openfire 管理后台: `http://your-server:9090`
2. 用户/组 → 创建新用户
3. 用户名: `hanguo`（或你喜欢的名字）
4. 密码: 设置一个安全密码

### 确保消息路由

Openfire 可能要求双方互相订阅才能收发消息。建议：
- 在 Openfire 管理后台关闭"Only allow users from this server to send messages to users who are subscribed to them"
- 或者让用户主动添加机器人为好友

## 升级

```bash
cd hermes-xmpp-bridge
git pull
# 重新运行 install.sh 或手动更新依赖
source ~/xmpp/bin/activate
pip install -r requirements.txt
systemctl --user restart hermes-xmpp-gateway.service
```
