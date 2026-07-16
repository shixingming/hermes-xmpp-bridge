#!/usr/bin/env python3
"""
Hermes XMPP Gateway v4 — Hermes API Server 模式
==================================================
架构: XMPP User <-> XMPP Gateway <-> Hermes API Server (:8642)
                                           |
                                      Hermes Agent (tools/memory/LLM)

功能: 自动回复 / 多用户会话 / 自动重连 / 保活心跳 / 进度提示

配置方式:
  1. 复制 config/hermes-xmpp.conf.example 为 hermes-xmpp.conf
  2. 填入你的 JID/PASSWORD/SERVER/API_KEY
  3. 运行本脚本
"""

import asyncio
import os
import sys
import json
import datetime
import socket as sock_mod
import configparser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

import slixmpp
import ssl


# ═══════════════════ 配置加载 ═══════════════════

CONFIG_PATHS = [
    os.environ.get("HERMES_XMPP_CONF", ""),
    os.path.join(Path.home(), ".hermes-xmpp.conf"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "hermes-xmpp.conf"),
    "/etc/hermes-xmpp.conf",
]


def load_config() -> dict:
    """从配置文件加载设置，支持环境变量覆盖"""
    config = configparser.ConfigParser()

    config_path = None
    for p in CONFIG_PATHS:
        if p and os.path.exists(p):
            config_path = p
            break

    if config_path:
        config.read(config_path, encoding="utf-8")
    else:
        print(f"❌ 未找到配置文件。请创建 hermes-xmpp.conf（参考 config/hermes-xmpp.conf.example）")
        sys.exit(1)

    section = "gateway"

    def get(key, env_var=None, default="", section=section):
        val = os.environ.get(env_var) if env_var else None
        if not val:
            try:
                val = config.get(section, key)
            except (configparser.NoOptionError, configparser.NoSectionError):
                val = default
        return val

    return {
        "jid": get("jid", "XMPP_JID"),
        "password": get("password", "XMPP_PASSWORD"),
        "server_host": get("server_host", "XMPP_SERVER_HOST", "127.0.0.1"),
        "server_port": int(get("server_port", "XMPP_SERVER_PORT", "5222")),
        "api_base": get("api_base", "HERMES_API_BASE", "http://127.0.0.1:8642"),
        "api_key": get("api_key", "HERMES_API_KEY"),
        "api_timeout": int(get("api_timeout", "HERMES_API_TIMEOUT", "300")),
        "long_task_sec": int(get("long_task_sec", "", "8")),
        "keepalive_interval": int(get("keepalive_interval", "", "90")),
        "tcp_keepalive_idle": int(get("tcp_keepalive_idle", "", "60")),
        "tcp_keepalive_intvl": int(get("tcp_keepalive_intvl", "", "15")),
        "tcp_keepalive_cnt": int(get("tcp_keepalive_cnt", "", "3")),
        "ipc_dir": get("ipc_dir", "", "/tmp/xmpp_gateway"),
        "auto_reply_user": get("auto_reply_user", "", ""),
    }


CFG = load_config()
IPC_DIR = CFG["ipc_dir"]
LOG_FILE = os.path.join(IPC_DIR, "daemon.log")
os.makedirs(IPC_DIR, exist_ok=True)

# 自动回复模式
AUTO_REPLY_PATTERNS = {
    "在吗": "在的~ 有什么需要帮忙的吗？",
    "你好": "你好！我是 Hermes 助手 👋",
    "hi": "Hi! How can I help you?",
    "hello": "Hello! I'm your Hermes assistant 👋",
}


def log(msg: str):
    """统一日志"""
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")


# ═══════════════════ HTTP Client (urllib, no extra deps) ═══════════════════


def hermes_api_request(messages: list, session_id: str, timeout: int = None) -> dict:
    """
    向 Hermes API Server 发送请求并返回响应。
    使用 urllib 避免引入 requests 依赖。
    """
    timeout = timeout or CFG["api_timeout"]
    payload = json.dumps({
        "messages": messages,
        "stream": False,
    }).encode("utf-8")

    req = Request(
        f"{CFG['api_base']}/v1/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {CFG['api_key']}",
            "Content-Type": "application/json",
            "X-Hermes-Session-Id": session_id,
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            return {"ok": True, "reply": content}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_session_id(jid: str) -> str:
    """为每个 XMPP 用户生成稳定的 Hermes 会话 ID"""
    base = jid.split("/")[0]
    safe = base.replace("@", ".").replace(":", ".")
    return f"xmpp-{safe}"


def check_auto_reply(text: str) -> str | None:
    """检查是否需要自动回复（本地快速响应，零延迟）"""
    for pattern, reply in AUTO_REPLY_PATTERNS.items():
        if text.strip().startswith(pattern):
            return reply
    return None


# ═══════════════════ XMPP 客户端 ═══════════════════


class HermesXMPP(slixmpp.ClientXMPP):
    def __init__(self):
        super().__init__(CFG["jid"], CFG["password"])
        self.add_event_handler("session_start", self._on_start)
        self.add_event_handler("message", self._on_message)
        self.add_event_handler("disconnected", self._on_disconnect)
        self.add_event_handler("session_end", self._on_end)
        self._keepalive_task = None
        self.ready = False

    async def _on_start(self, event):
        log(f"✅ XMPP 登录成功 — {CFG['jid']}")
        self.send_presence()
        await self.get_roster()

        # TCP keepalive
        try:
            transport = self.transport
            if hasattr(transport, "_socket"):
                sock = transport._socket
                sock.setsockopt(sock_mod.SOL_SOCKET, sock_mod.SO_KEEPALIVE, 1)
                if hasattr(sock_mod, "TCP_KEEPIDLE"):
                    sock.setsockopt(sock_mod.IPPROTO_TCP, sock_mod.TCP_KEEPIDLE, CFG["tcp_keepalive_idle"])
                if hasattr(sock_mod, "TCP_KEEPINTVL"):
                    sock.setsockopt(sock_mod.IPPROTO_TCP, sock_mod.TCP_KEEPINTVL, CFG["tcp_keepalive_intvl"])
                if hasattr(sock_mod, "TCP_KEEPCNT"):
                    sock.setsockopt(sock_mod.IPPROTO_TCP, sock_mod.TCP_KEEPCNT, CFG["tcp_keepalive_cnt"])
        except Exception as e:
            log(f"⚠️ TCP keepalive 设置失败: {e}")

        # XMPP keepalive ping
        async def _keepalive_ping():
            while True:
                await asyncio.sleep(CFG["keepalive_interval"])
                try:
                    self.send_presence()
                except Exception:
                    break

        self._keepalive_task = asyncio.create_task(_keepalive_ping())
        log(f"📡 保活已启动，间隔 {CFG['keepalive_interval']}s")

        self.ready = True

    def _on_disconnect(self, event):
        self.ready = False
        log(f"🔌 XMPP 断开连接: {event}")
        if self._keepalive_task:
            self._keepalive_task.cancel()
            self._keepalive_task = None

    def _on_end(self, event):
        self.ready = False
        log("🔚 XMPP 会话结束")
        if self._keepalive_task:
            self._keepalive_task.cancel()
            self._keepalive_task = None

    async def _on_message(self, msg):
        if msg["type"] not in ("chat", "normal"):
            return
        if msg["body"] is None or not msg["body"].strip():
            return
        if str(msg["from"]) == f"{CFG['jid']}/Hermes":
            return

        text = msg["body"].strip()
        sender = str(msg["from"]).split("/")[0]

        log(f"📩 <{sender}>: {text[:100]}")

        # 自动回复（本地快速响应）
        auto_reply = check_auto_reply(text)
        if auto_reply:
            self.send_message(mto=sender, mbody=auto_reply, mtype="chat")
            log(f"⚡ 自动回复: {auto_reply[:60]}")
            return

        # 调用 Hermes API Server
        session_id = get_session_id(sender)
        messages = [{"role": "user", "content": text}]

        result = await asyncio.to_thread(hermes_api_request, messages, session_id)

        if result["ok"]:
            reply = result["reply"]
            log(f"📤 ->{sender}: {reply[:100]}")
            self.send_message(mto=sender, mbody=reply, mtype="chat")
        else:
            err = result["error"]
            log(f"❌ API 错误 ({sender}): {err}")
            # 连接失败时重试一次
            if "连接失败" in err or "timeout" in err.lower():
                log(f"🔄 重试...")
                result2 = await asyncio.to_thread(hermes_api_request, messages, session_id)
                if result2["ok"]:
                    self.send_message(mto=sender, mbody=result2["reply"], mtype="chat")
                    log(f"📤 (重试) ->{sender}: {result2['reply'][:100]}")
                else:
                    self.send_message(
                        mto=sender,
                        mbody=f"❌ 服务暂时不可用，请稍后再试: {result2['error'][:200]}",
                        mtype="chat",
                    )
            else:
                self.send_message(mto=sender, mbody=f"❌ {err[:200]}", mtype="chat")


# ═══════════════════ 启动入口 ═══════════════════


async def run_gateway():
    """启动 XMPP 网关，带自动重连"""
    log(f"🚀 Hermes XMPP Gateway v4 启动")
    log(f"🔗 API Server: {CFG['api_base']}")
    log(f"🆔 JID: {CFG['jid']}")
    log(f"📡 Server: {CFG['server_host']}:{CFG['server_port']}")
    log(f"👥 多用户会话: 每个 XMPP JID 独立 Hermes 会话")
    log(f"⏱️ API 超时: {CFG['api_timeout']}s")

    reconnect_delay = 1

    while True:
        try:
            xmpp = HermesXMPP()
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE
            xmpp.ssl_context = ssl_ctx
            xmpp.connect(CFG["server_host"], CFG["server_port"])

            for _ in range(30):
                if xmpp.ready:
                    break
                await asyncio.sleep(1)

            if xmpp.ready:
                reconnect_delay = 1
                log("✅ XMPP 已连接，等待消息...")
                while True:
                    await asyncio.sleep(5)
                    if not xmpp.ready:
                        log("🔌 检测到断连，重新连接...")
                        break
            else:
                log("⚠️ 连接超时，即将重试...")
                xmpp.disconnect()
                await asyncio.sleep(1)

        except asyncio.CancelledError:
            log("🛑 网关收到停止信号")
            break
        except Exception as e:
            log(f"⚠️ 连接异常: {e}")
            log(f"⏳ {reconnect_delay}s 后重连...")
            await asyncio.sleep(reconnect_delay)
            reconnect_delay = min(reconnect_delay * 2, 60)


def main():
    try:
        asyncio.run(run_gateway())
    except KeyboardInterrupt:
        log("👋 用户中断")


if __name__ == "__main__":
    main()
