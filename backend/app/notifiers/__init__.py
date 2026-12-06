"""通知适配器。

设计原则：全部由 互照 主动向外发起连接（outbound）。
用户不需要提供公网 IP、域名或内网穿透；只有传统 Webhook 的
"接收方"才需要公网可达地址。

可用通道：
- telegram       Telegram Bot（sendMessage / sendPhoto，纯出站 HTTPS）
- feishu         飞书自建应用（App ID + App Secret → tenant_access_token → im/v1/messages）
- custom_bot     企业微信 / 钉钉 / 飞书群自定义机器人（复制群里给的 URL，纯出站 POST；钉钉支持加签）
- local_bridge   本地桥接器：QQ OneBot v11（NapCat / LLOneBot / Lagrange）或自定义本地 HTTP
- webhook        传统 HTTP Webhook（高级选项，接收方需公网可达）
- mqtt           MQTT 发布（需有 broker）
"""
from .base import BaseNotifier, EventMessage
from .dispatcher import (
    CHANNEL_FIELDS,
    build_notifiers,
    dispatch,
    dispatch_test,
    notifier_names,
    public_cfg,
    update_cfg,
)

__all__ = [
    "BaseNotifier",
    "CHANNEL_FIELDS",
    "EventMessage",
    "build_notifiers",
    "dispatch",
    "dispatch_test",
    "notifier_names",
    "public_cfg",
    "update_cfg",
]
