# 架构说明

## 整体架构

```
┌──────────┐    ┌──────────────┐    ┌────────────────┐    ┌───────────┐
│ XMPP 客户端 │───→│ XMPP 服务器    │───→│ XMPP 网关       │───→│ Hermes    │
│ (任何Jabber │    │ (Openfire/   │    │ (本仓库)        │    │ API Server│
│  客户端)   │←───│  Prosody/    │←───│                │←───│ (:8642)   │
└──────────┘    │  ejabberd)   │    └────────────────┘    └───────────┘
                └──────────────┘             │                      │
                                              │                      │
                                     ┌──────────────┐      ┌───────────────┐
                                     │ 文件 IPC      │      │ Hermes Agent  │
                                     │ /tmp/xmpp_   │      │ (LLM + 工具链) │
                                     │  gateway/    │      └───────────────┘
                                     └──────────────┘
```

### 组件职责

| 组件 | 职责 |
|------|------|
| **XMPP 客户端** | 用户使用的即时通讯客户端（Conversations、Gajim、Pidgin 等） |
| **XMPP 服务器** | 消息路由（Openfire/Prosody/ejabberd），端口 5222 |
| **XMPP 网关** | 本仓库核心。Slixmpp 驱动，做协议翻译：XMPP ↔ HTTP |
| **Hermes API Server** | Hermes 内置 HTTP API（端口 8642），处理 AI 推理和工具调用 |
| **Hermes Agent** | 实际的 AI 助手，含 LLM + 终端/文件/网络等完整工具链 |

### 通信流程

```
1. 用户通过 XMPP 客户端发送消息 → XMPP 服务器 → XMPP 网关
2. 网关收到消息，写入 /tmp/xmpp_gateway/inbox.json（记录）
3. 网关构造 OpenAI 格式请求，POST → Hermes API Server
4. API Server 调用 Hermes Agent 处理（LLM 推理 + 工具调用）
5. API Server 返回回复内容
6. 网关通过 XMPP 将回复发送回用户

整个流程中，网关只做协议翻译，不执行 AI 推理。
```

## 配置模型

```
环境变量 > 配置文件(~/.hermes-xmpp.conf) > 默认值
```

优先级: `HERMES_XMPP_JID` 环境变量 > `~/.hermes-xmpp.conf` 中的 `jid` 字段 > 默认值

## 多用户会话

每个 XMPP 用户（JID）自动分配独立的 Hermes Session ID，格式：
```
xmpp-{user}.{domain}
```
这意味着每个用户拥有独立的对话上下文，互不干扰。

## 文件 IPC（调试/外部监控）

| 文件 | 内容 | 用途 |
|------|------|------|
| `/tmp/xmpp_gateway/inbox.json` | 收到的消息历史 | 调试用 |
| `/tmp/xmpp_gateway/daemon.log` | 运行日志 | 故障排查 |
| `/tmp/xmpp_gateway.pid` | 进程 PID | 进程管理 |

## 安全

- **自签名证书**：网关跳过 XMPP 服务器证书验证（`ssl.CERT_NONE`），兼容自建服务器
- **API Key 认证**：网关向 Hermes API Server 发送请求时携带 Bearer Token
- **配置分离**：敏感凭据存于配置文件，不硬编码
