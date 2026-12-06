"""统一分发：一次命中可同时推送到多个通道，单个通道失败不影响其他通道。"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import List

from .. import models
from ..config import settings
from .base import BaseNotifier, EventMessage
from .custom_bot import CustomBotNotifier
from .feishu import FeishuNotifier
from .local_bridge import LocalBridgeNotifier
from .mqtt import MQTTNotifier
from .telegram import TelegramNotifier
from .webhook import WebhookNotifier

log = logging.getLogger("mutuallight.notifiers")

# 界面保存后的通知配置在数据库中的键名
NOTIFICATIONS_KEY = "notifications"

# 敏感字段：读取时脱敏，保存时空串表示"不修改原值"
SECRET_FIELDS = {
    "telegram": ("bot_token",),
    "feishu": ("app_secret",),
    "custom_bot": ("secret",),
    "local_bridge": ("access_token",),
    "webhook": (),
    "mqtt": ("password",),
}


def _file_cfg() -> dict:
    """配置文件里的通知段；老版本（只有 events.webhook_url / mqtt）自动兼容。"""
    raw = getattr(settings, "raw", {}) or {}
    if isinstance(raw, dict) and "notifications" in raw:
        return settings["notifications"]
    ev = settings["events"]
    return {
        "webhook": {"enabled": bool(ev.get("webhook_url")), "url": ev.get("webhook_url", "")},
        "mqtt": ev.get("mqtt", {"enabled": False}),
    }


def _db_cfg() -> dict | None:
    """界面保存的通知配置（优先于配置文件）；未保存过或读取失败时返回 None。"""
    try:
        from ..database import SessionLocal  # 延迟导入，避免与 database 形成循环依赖
        db = SessionLocal()
        try:
            row = (
                db.query(models.AppSetting)
                .filter(models.AppSetting.key == NOTIFICATIONS_KEY)
                .first()
            )
            if not row or not row.value:
                return None
            data = json.loads(row.value)
            return data if isinstance(data, dict) else None
        finally:
            db.close()
    except Exception as e:  # 数据库未初始化等场景不应影响告警链路
        log.warning("读取界面通知配置失败，回退到配置文件: %s", e)
        return None


def _notification_cfg() -> dict:
    """生效的通知配置：界面保存的（数据库）优先，否则用配置文件。"""
    return _db_cfg() or _file_cfg()


def save_notification_cfg(cfg: dict) -> None:
    """把界面配置写入数据库，立即生效（分发器每次都重新读取）。"""
    from ..database import SessionLocal

    db = SessionLocal()
    try:
        row = (
            db.query(models.AppSetting)
            .filter(models.AppSetting.key == NOTIFICATIONS_KEY)
            .first()
        )
        text = json.dumps(cfg, ensure_ascii=False)
        if row:
            row.value = text
        else:
            db.add(models.AppSetting(key=NOTIFICATIONS_KEY, value=text))
        db.commit()
    finally:
        db.close()


def build_notifiers() -> List[BaseNotifier]:
    cfg = _notification_cfg()
    candidates: List[BaseNotifier] = [
        TelegramNotifier(cfg.get("telegram", {})),
        FeishuNotifier(cfg.get("feishu", {})),
        CustomBotNotifier(cfg.get("custom_bot", {})),
        LocalBridgeNotifier(cfg.get("local_bridge", {})),
        WebhookNotifier(cfg.get("webhook", {})),
        MQTTNotifier(cfg.get("mqtt", {})),
    ]
    return [n for n in candidates if n.enabled]


def notifier_names() -> List[str]:
    return [n.name for n in build_notifiers()]


def dispatch(event: models.Event, test: bool = False, only: str = "") -> dict:
    """返回每个已启用通道的发送结果：ok 或 error: ...

    only 非空时只向该通道发送（界面上的"测试此通道"用）。
    """
    msg = EventMessage.from_event(event, test=test)
    results: dict = {}
    for n in build_notifiers():
        if only and n.name != only:
            continue
        try:
            n.send(msg)
            results[n.name] = "ok"
        except Exception as e:
            results[n.name] = f"error: {n.redact(str(e))}"
            log.warning("通知通道 %s 发送失败: %s", n.name, n.redact(str(e)))
    return results


def dispatch_test(only: str = "") -> dict:
    """发送一条假事件，用来验证通道是否配置正确。

    only 指定通道名时只测该通道；未启用或未知通道返回空结果。
    """
    ev = models.Event(
        id=0,
        camera_id=0,
        camera_name="测试摄像头",
        person_name="测试人员",
        similarity=0.88,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        snapshot_path="",
    )
    return dispatch(ev, test=True, only=only)


# ---------- 界面配置支持 ----------

# 各通道在界面展示的字段定义：字段名 -> 是否敏感
CHANNEL_FIELDS = {
    "telegram": {"bot_token": True, "chat_id": False, "include_photo": False},
    "feishu": {
        "app_id": False, "app_secret": True, "receive_id_type": False,
        "receive_id": False, "include_photo": False,
    },
    "custom_bot": {"provider": False, "webhook_url": False, "secret": True},
    "local_bridge": {
        "preset": False, "url": False, "user_id": False, "group_id": False,
        "access_token": True,
    },
    "webhook": {"url": False},
    "mqtt": {"host": False, "port": False, "topic": False, "username": False, "password": True},
}

MASK = "••••••"


def public_cfg() -> dict:
    """给界面的配置：敏感字段已脱敏，仅用于展示。"""
    cfg = _notification_cfg()
    out: dict = {}
    for ch, fields in CHANNEL_FIELDS.items():
        src = cfg.get(ch, {}) or {}
        item: dict = {"enabled": bool(src.get("enabled", False))}
        for f, secret in fields.items():
            v = src.get(f, "")
            if secret and v:
                item[f] = MASK
            elif f == "port":
                item[f] = int(v or 1883)
            elif f == "include_photo":
                item[f] = bool(v) if v != "" else True
            else:
                item[f] = v if v is not None else ""
        out[ch] = item
    return out


def update_cfg(patch: dict) -> dict:
    """按通道合并界面提交的配置并持久化。

    - 只更新 patch 中出现的通道与字段；
    - 敏感字段值为空串或掩码时保留原值（表示"不修改"），清空请用 clear_secrets；
    - 返回更新后的完整配置（含未脱敏值，仅后端内部使用）。
    """
    current = json.loads(json.dumps(_notification_cfg()))  # 深拷贝，避免污染默认值
    for ch, fields in (patch or {}).items():
        if ch not in CHANNEL_FIELDS or not isinstance(fields, dict):
            continue
        dst = current.setdefault(ch, {})
        if "enabled" in fields:
            dst["enabled"] = bool(fields["enabled"])
        for f, secret in CHANNEL_FIELDS[ch].items():
            if f not in fields:
                continue
            v = fields[f]
            if secret and (v == "" or v == MASK):
                continue  # 保留原密钥
            if f == "port":
                try:
                    dst[f] = int(v or 1883)
                except (TypeError, ValueError):
                    dst[f] = 1883
            elif f == "include_photo":
                dst[f] = bool(v)
            else:
                dst[f] = "" if v is None else str(v).strip()
    save_notification_cfg(current)
    return current
