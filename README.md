# Hermes XMPP Bridge

将 **Hermes Agent**（AI 智能助手）通过 XMPP/Jabber 协议接入任何兼容的即时通讯客户端。

## 架构

```
XMPP 用户 → XMPP 服务器 (:5222) → XMPP 网关 → Hermes API Server (:8642)
                                                  ↓
                                          Hermes Agent (LLM + 工具链)
```

- **XMPP 网关**：Slixmpp 驱动的常驻进程，处理 XMPP ↔ HTTP 协议转换
- **Hermes API Server**：Hermes 的内置 HTTP API，提供完整的 AI 对话/工具链能力
- **文件 IPC**：`/tmp/xmpp_gateway/` 下维护 inbox/status 文件，方便调试和外部监控

## 特性

- ✅ 多用户独立会话 — 每个 XMPP 用户自动分配独立的 Hermes 会话
- ✅ 自动重连 — 断线后指数退避重试
- ✅ 保活心跳 — TCP + XMPP 双保活机制
- ✅ 自签名证书支持 — 兼容各种自建 XMPP 服务器（Openfire/Prosody/ejabberd）
- ✅ 自动回复 — 常见问候语本地零延迟响应
- ✅ 重试机制 — API 超时自动补发一次
- ✅ 配置文件驱动 — 敏感信息不硬编码

## 快速开始

```bash
# 1. 安装
bash scripts/install.sh

# 2. 编辑配置
nano ~/.hermes-xmpp.conf

# 3. 启动
~/.local/bin/hermes-xmpp-gateway
```

详见 [docs/SETUP.md](docs/SETUP.md) 完整部署指南。

## 项目结构

```
hermes-xmpp-bridge/
├── README.md                      # 本文件
├── requirements.txt               # Python 依赖
├── src/
│   └── hermes-xmpp-gateway.py     # XMPP ↔ Hermes 网关（核心）
├── config/
│   ├── hermes-xmpp.conf.example   # 配置模板
│   └── hermes-xmpp-gateway.service # systemd 用户服务单元
├── scripts/
│   ├── install.sh                 # 一键安装
│   └── healthcheck.sh             # 运行状态检查
└── docs/
    ├── ARCHITECTURE.md            # 架构详解
    ├── SETUP.md                   # 完整部署指南
    └── openfire-management.md     # Openfire 服务器管理
```

## 兼容性

| XMPP 服务器 | 状态 | 说明 |
|-------------|:----:|------|
| Openfire 4.x/5.x | ✅ | 生产环境验证 |
| Prosody | ✅ | 兼容 |
| ejabberd | ✅ | 兼容 |

| Hermes 版本 | 状态 |
|-------------|:----:|
| v4+ (API Server 模式) | 推荐 |
| v3 (CLI 子进程模式) | 参考旧版文档 |

## 许可证

MIT
