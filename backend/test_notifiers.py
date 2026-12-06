"""通知适配器单测：不联网，mock httpx.post。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

os.environ["OPENSIGHT_CONFIG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_config.yaml")
os.environ.setdefault("OPENSIGHT_DATA_DIR", tempfile.mkdtemp(prefix="opensight_notify_"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import models  # noqa: E402
from app.config import settings  # noqa: E402
from app.notifiers.base import EventMessage  # noqa: E402
from app.notifiers.custom_bot import CustomBotNotifier  # noqa: E402
from app.notifiers.dispatcher import build_notifiers, dispatch, dispatch_test, notifier_names  # noqa: E402
from app.notifiers.local_bridge import LocalBridgeNotifier  # noqa: E402
from app.notifiers.telegram import TelegramNotifier  # noqa: E402
from app.notifiers.webhook import WebhookNotifier  # noqa: E402


class FakeResponse:
    status_code = 200
    text = "ok"

    def raise_for_status(self):
        return None


def fake_event():
    return models.Event(
        id=7,
        camera_id=1,
        camera_name="前门",
        person_name="张三",
        similarity=0.8234,
        created_at=datetime(2026, 11, 19, 16, 47, 10),
        snapshot_path="",
    )


class FormatterTests(unittest.TestCase):
    def test_text_and_html(self):
        msg = EventMessage.from_event(fake_event())
        self.assertIn("前门", msg.text())
        self.assertIn("82.3%", msg.text())
        self.assertIn("仅供人工复核", msg.text())
        self.assertIn("前门", msg.telegram_html())
        self.assertIn("<b>", msg.telegram_html())

    def test_html_escapes_dynamic_fields(self):
        ev = fake_event()
        ev.person_name = "<script>alert(1)</script>"
        msg = EventMessage.from_event(ev)
        self.assertNotIn("<script>", msg.telegram_html())
        self.assertIn("&lt;script&gt;", msg.telegram_html())

    def test_payload_rounding(self):
        self.assertEqual(EventMessage.from_event(fake_event()).payload()["similarity"], 0.8234)


class NotifierTests(unittest.TestCase):
    def test_telegram_enabled_requires_token_and_chat(self):
        self.assertFalse(TelegramNotifier({}).enabled)
        self.assertFalse(TelegramNotifier({"bot_token": "t"}).enabled)
        self.assertTrue(TelegramNotifier({"bot_token": "t", "chat_id": "1"}).enabled)

    def test_telegram_uses_outbound_sendmessage(self):
        n = TelegramNotifier({"bot_token": "SECRET123", "chat_id": "42", "api_base": "https://api.telegram.org"})
        with patch("httpx.post", return_value=FakeResponse()) as p:
            n.send(EventMessage.from_event(fake_event()))
        url = p.call_args.args[0]
        self.assertTrue(url.startswith("https://api.telegram.org/botSECRET123/sendMessage"))
        self.assertEqual(p.call_args.kwargs["json"]["chat_id"], "42")
        self.assertNotIn("SECRET123", n.redact("err SECRET123"))

    def test_custom_bot_bodies(self):
        cases = {
            "wecom": ("msgtype", "text"),
            "dingtalk": ("msgtype", "text"),
            "feishu": ("msg_type", "text"),
        }
        msg = EventMessage.from_event(fake_event())
        for provider, (key, _) in cases.items():
            n = CustomBotNotifier({"provider": provider, "webhook_url": "https://example.com/hook"})
            self.assertTrue(n.enabled)
            with patch("httpx.post", return_value=FakeResponse()) as p:
                n.send(msg)
            self.assertIn(key, p.call_args.kwargs["json"])

    def test_local_bridge_cqhttp(self):
        n = LocalBridgeNotifier({"preset": "cqhttp", "url": "http://127.0.0.1:5700/", "group_id": "999"})
        self.assertTrue(n.enabled)
        with patch("httpx.post", return_value=FakeResponse()) as p:
            n.send(EventMessage.from_event(fake_event()))
        self.assertEqual(p.call_args.args[0], "http://127.0.0.1:5700/send_group_msg")
        self.assertEqual(p.call_args.kwargs["json"]["group_id"], "999")
        self.assertIn("前门", p.call_args.kwargs["json"]["message"])

    def test_local_bridge_openclaw(self):
        n = LocalBridgeNotifier({"preset": "openclaw", "url": "http://127.0.0.1:18080/send"})
        with patch("httpx.post", return_value=FakeResponse()) as p:
            n.send(EventMessage.from_event(fake_event()))
        self.assertEqual(p.call_args.args[0], "http://127.0.0.1:18080/send")
        self.assertEqual(p.call_args.kwargs["json"]["event"]["person"], "张三")

    def test_webhook_payload(self):
        n = WebhookNotifier({"url": "http://127.0.0.1:8000/hook"})
        with patch("httpx.post", return_value=FakeResponse()) as p:
            n.send(EventMessage.from_event(fake_event()))
        self.assertEqual(p.call_args.kwargs["json"]["event_id"], 7)


class DispatcherTests(unittest.TestCase):
    def setUp(self):
        self.old_raw = settings.raw
        self.old_events = settings.cfg["events"]

    def tearDown(self):
        settings.raw = self.old_raw
        settings.cfg["events"] = self.old_events

    def test_dispatch_multiple_channels_and_isolation(self):
        settings.raw = {
            "notifications": {
                "custom_bot": {"enabled": True, "provider": "wecom", "webhook_url": "https://example.com/hook"},
                "local_bridge": {"preset": "openclaw", "url": "http://127.0.0.1:18080/send", "enabled": True},
            }
        }
        settings.cfg["notifications"] = settings.raw["notifications"]
        self.assertEqual(set(notifier_names()), {"custom_bot", "local_bridge"})

        # 一个通道抛异常，另一个仍应成功
        def side_effect(url, **kwargs):
            if "18080" in url:
                raise RuntimeError("bridge down")
            return FakeResponse()

        with patch("httpx.post", side_effect=side_effect):
            result = dispatch(fake_event())
        self.assertEqual(result["custom_bot"], "ok")
        self.assertTrue(result["local_bridge"].startswith("error:"))

    def test_legacy_config_fallback(self):
        settings.raw = {"events": {"webhook_url": "http://127.0.0.1:9000/legacy"}}
        settings.cfg["events"] = {
            "webhook_url": "http://127.0.0.1:9000/legacy",
            "mqtt": {"enabled": False},
        }
        self.assertEqual(notifier_names(), ["webhook"])

    def test_dispatch_test_returns_dict(self):
        settings.raw = {"notifications": {}}
        settings.cfg["notifications"] = {}
        result = dispatch_test()
        self.assertIsInstance(result, dict)


class EnabledSwitchTests(unittest.TestCase):
    """enabled: false 必须被尊重（修复前只看凭据是否填写）。"""

    def test_explicit_false_wins_over_credentials(self):
        self.assertFalse(TelegramNotifier({
            "enabled": False, "bot_token": "t", "chat_id": "c",
        }).enabled)
        self.assertFalse(WebhookNotifier({
            "enabled": False, "url": "http://127.0.0.1:9/x",
        }).enabled)
        self.assertFalse(CustomBotNotifier({
            "enabled": False, "provider": "wecom", "webhook_url": "http://x",
        }).enabled)
        self.assertFalse(LocalBridgeNotifier({
            "enabled": False, "preset": "openclaw", "url": "http://127.0.0.1:5700",
        }).enabled)

    def test_true_and_missing_field_use_credentials(self):
        # 显式开启 + 凭据齐全
        self.assertTrue(TelegramNotifier({
            "enabled": True, "bot_token": "t", "chat_id": "c",
        }).enabled)
        # 缺 enabled 字段：兼容老配置，按凭据推断
        self.assertTrue(TelegramNotifier({"bot_token": "t", "chat_id": "c"}).enabled)
        # 开启但凭据不全
        self.assertFalse(TelegramNotifier({"enabled": True, "chat_id": "c"}).enabled)
        self.assertTrue(LocalBridgeNotifier({
            "enabled": True, "preset": "openclaw", "url": "http://x",
        }).enabled)

    def test_cqhttp_requires_target(self):
        self.assertFalse(LocalBridgeNotifier({
            "enabled": True, "preset": "cqhttp", "url": "http://127.0.0.1:5700",
        }).enabled)
        self.assertTrue(LocalBridgeNotifier({
            "enabled": True, "preset": "cqhttp", "url": "http://127.0.0.1:5700",
            "group_id": "123",
        }).enabled)

    def test_mqtt_requires_explicit_enable(self):
        from app.notifiers.mqtt import MQTTNotifier
        self.assertFalse(MQTTNotifier({"host": "h"}).enabled)
        self.assertFalse(MQTTNotifier({"enabled": False, "host": "h"}).enabled)
        self.assertTrue(MQTTNotifier({"enabled": True, "host": "h"}).enabled)


class UiConfigTests(unittest.TestCase):
    """界面配置读写：脱敏、掩码保留原密钥、合并更新。"""

    def setUp(self):
        from app.notifiers import dispatcher
        self.dispatcher = dispatcher
        self._orig_db = dispatcher._db_cfg
        self._store: dict = {}
        dispatcher._db_cfg = lambda: self._store.get("notifications")
        dispatcher.save_notification_cfg = lambda cfg: self._store.update(
            {"notifications": cfg}
        )
        self._orig_file = dispatcher._file_cfg
        dispatcher._file_cfg = lambda: {
            "telegram": {"enabled": False, "bot_token": "", "chat_id": "", "include_photo": True},
            "mqtt": {"enabled": False, "host": "", "port": 1883, "topic": "opensight/events"},
        }

    def tearDown(self):
        self.dispatcher._db_cfg = self._orig_db
        self.dispatcher._file_cfg = self._orig_file

    def test_public_cfg_masks_secrets(self):
        self.dispatcher.update_cfg({
            "telegram": {"enabled": True, "bot_token": "SECRET", "chat_id": "-100"},
        })
        pub = self.dispatcher.public_cfg()
        self.assertEqual(pub["telegram"]["bot_token"], "••••••")
        self.assertEqual(pub["telegram"]["chat_id"], "-100")
        self.assertTrue(pub["telegram"]["enabled"])

    def test_mask_or_empty_keeps_existing_secret(self):
        self.dispatcher.update_cfg({
            "telegram": {"enabled": True, "bot_token": "SECRET", "chat_id": "-100"},
        })
        self.dispatcher.update_cfg({
            "telegram": {"enabled": True, "bot_token": "••••••", "chat_id": "-200"},
        })
        raw = self.dispatcher._notification_cfg()
        self.assertEqual(raw["telegram"]["bot_token"], "SECRET")
        self.assertEqual(raw["telegram"]["chat_id"], "-200")

        self.dispatcher.update_cfg({"telegram": {"enabled": True, "bot_token": ""}})
        self.assertEqual(self.dispatcher._notification_cfg()["telegram"]["bot_token"], "SECRET")

    def test_update_only_touches_given_channel(self):
        self.dispatcher.update_cfg({"webhook": {"enabled": True, "url": "http://x"}})
        raw = self.dispatcher._notification_cfg()
        self.assertTrue(raw["webhook"]["enabled"])
        # telegram 保持初始的关闭状态
        self.assertFalse(raw["telegram"]["enabled"])

    def test_disabling_takes_effect_immediately(self):
        self.dispatcher.update_cfg({"webhook": {"enabled": True, "url": "http://x"}})
        self.assertIn("webhook", self.dispatcher.notifier_names())
        self.dispatcher.update_cfg({"webhook": {"enabled": False}})
        self.assertNotIn("webhook", self.dispatcher.notifier_names())

    def test_port_coerced_to_int(self):
        self.dispatcher.update_cfg({"mqtt": {"enabled": True, "host": "h", "port": "1884"}})
        self.assertEqual(self.dispatcher._notification_cfg()["mqtt"]["port"], 1884)
        self.dispatcher.update_cfg({"mqtt": {"enabled": True, "host": "h", "port": "abc"}})
        self.assertEqual(self.dispatcher._notification_cfg()["mqtt"]["port"], 1883)


class ChannelTestTests(unittest.TestCase):
    """按通道测试：只向指定通道发送，未启用通道不发送。"""

    def setUp(self):
        settings.raw = {"notifications": {}}
        settings.cfg["notifications"] = {
            "custom_bot": {"enabled": True, "provider": "wecom", "webhook_url": "http://127.0.0.1:18081"},
            "local_bridge": {"enabled": True, "preset": "openclaw", "url": "http://127.0.0.1:18080"},
        }

    def test_only_targets_given_channel(self):
        with patch("httpx.post", return_value=FakeResponse()) as m:
            result = dispatch_test(only="custom_bot")
        self.assertEqual(result, {"custom_bot": "ok"})
        self.assertEqual(m.call_count, 1)
        self.assertIn("18081", m.call_args[0][0])

    def test_disabled_channel_not_called(self):
        settings.cfg["notifications"]["telegram"] = {
            "enabled": False, "bot_token": "t", "chat_id": "c",
        }
        with patch("httpx.post", return_value=FakeResponse()) as m:
            result = dispatch_test(only="telegram")
        self.assertEqual(result, {})
        m.assert_not_called()

    def test_unknown_channel_returns_empty(self):
        with patch("httpx.post", return_value=FakeResponse()) as m:
            result = dispatch_test(only="nope")
        self.assertEqual(result, {})
        m.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
