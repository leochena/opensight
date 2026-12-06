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
from app.notifiers.feishu import FeishuNotifier  # noqa: E402
from app.notifiers.dispatcher import build_notifiers, dispatch, dispatch_test, notifier_names  # noqa: E402
from app.notifiers.local_bridge import LocalBridgeNotifier  # noqa: E402
from app.notifiers.telegram import TelegramNotifier  # noqa: E402
from app.notifiers.webhook import WebhookNotifier  # noqa: E402


class FakeResponse:
    status_code = 200
    text = "ok"

    def raise_for_status(self):
        return None

    def json(self):
        return {}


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


class JsonResponse:
    """带 JSON body 的假响应，用来模拟 Telegram 的错误返回。"""

    def __init__(self, status_code: int = 200, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = str(self._payload)

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class TelegramFriendlyErrorTests(unittest.TestCase):
    """Telegram 的英文报错要翻成个人用户能照做的中文提示，且不能泄露 token。"""

    def _send(self, status: int, description: str) -> str:
        n = TelegramNotifier({"bot_token": "SECRET-TOKEN", "chat_id": "1", "include_photo": False})
        resp = JsonResponse(status, {"ok": False, "description": description})
        with patch("httpx.post", return_value=resp):
            with self.assertRaises(RuntimeError) as cm:
                n.send(EventMessage.from_event(fake_event()))
        return str(cm.exception)

    def test_chat_id_is_the_bot_itself(self):
        msg = self._send(400, "Bad Request: bot can't send messages to bots")
        self.assertIn("机器人自己的 ID", msg)

    def test_chat_not_found(self):
        msg = self._send(400, "Bad Request: chat not found")
        self.assertIn("自动获取", msg)

    def test_invalid_token(self):
        msg = self._send(401, "Unauthorized")
        self.assertIn("BotFather", msg)

    def test_blocked_by_user(self):
        msg = self._send(403, "Forbidden: bot was blocked by the user")
        self.assertIn("屏蔽", msg)

    def test_unknown_error_keeps_raw_description(self):
        msg = self._send(500, "Internal Server Error")
        self.assertIn("500", msg)

    def test_token_never_leaks_in_error(self):
        n = TelegramNotifier({"bot_token": "SECRET-TOKEN", "chat_id": "1", "include_photo": False})
        self.assertNotIn("SECRET-TOKEN", n.redact(self._send(400, "Bad Request: chat not found")))


class TelegramDiscoveryTests(unittest.TestCase):
    def test_get_me_returns_identity(self):
        n = TelegramNotifier({"bot_token": "T"})
        payload = {"ok": True, "result": {"id": 9232444735, "username": "huzhao213_bot", "first_name": "huzhao"}}
        with patch("httpx.get", return_value=JsonResponse(200, payload)):
            me = n.get_me()
        self.assertEqual(me["id"], "9232444735")
        self.assertEqual(me["username"], "huzhao213_bot")

    def test_discover_dedupes_and_keeps_order(self):
        n = TelegramNotifier({"bot_token": "T"})
        payload = {
            "ok": True,
            "result": [
                {"message": {"chat": {"id": 111, "type": "private", "first_name": "我"}}},
                {"message": {"chat": {"id": 111, "type": "private", "first_name": "我"}}},
                {"message": {"chat": {"id": -222, "type": "group", "title": "家人群"}}},
                {"edited_message": {"chat": {"id": 333, "type": "private", "username": "someone"}}},
                {"message": {"chat": {}}},
            ],
        }
        with patch("httpx.get", return_value=JsonResponse(200, payload)):
            chats = n.discover_chats()
        self.assertEqual([c["chat_id"] for c in chats], ["111", "-222", "333"])
        self.assertEqual(chats[1]["name"], "家人群")
        self.assertEqual(chats[2]["name"], "someone")

    def test_discover_without_token_returns_empty(self):
        self.assertEqual(TelegramNotifier({}).discover_chats(), [])


class FeishuTests(unittest.TestCase):
    """飞书自建应用：App ID + App Secret 换 token，再调 im/v1/messages。"""

    def setUp(self):
        from app.notifiers import feishu as feishu_mod
        feishu_mod._TOKEN_CACHE.clear()
        self.cfg = {
            "app_id": "cli_test", "app_secret": "SECRET-VALUE",
            "receive_id_type": "chat_id", "receive_id": "oc_abc", "include_photo": False,
        }

    def _token_resp(self):
        return JsonResponse(200, {"code": 0, "msg": "ok", "tenant_access_token": "t-xxx", "expire": 7200})

    def test_requires_app_id_secret_and_receiver(self):
        self.assertFalse(FeishuNotifier({"app_id": "a", "app_secret": "b"}).enabled)
        self.assertFalse(FeishuNotifier({"app_secret": "b", "receive_id": "x"}).enabled)
        self.assertTrue(FeishuNotifier(self.cfg).enabled)

    def test_disabled_switch_wins(self):
        self.assertFalse(FeishuNotifier({**self.cfg, "enabled": False}).enabled)

    def test_send_uses_token_then_messages(self):
        n = FeishuNotifier(self.cfg)
        with patch("httpx.post", side_effect=[self._token_resp(), JsonResponse(200, {"code": 0, "data": {"message_id": 1}})]) as p:
            n.send(EventMessage.from_event(fake_event()))
        self.assertEqual(p.call_count, 2)
        token_call, msg_call = p.call_args_list
        self.assertIn("tenant_access_token/internal", token_call.args[0])
        self.assertEqual(token_call.kwargs["json"]["app_id"], "cli_test")
        self.assertIn("im/v1/messages", msg_call.args[0])
        self.assertEqual(msg_call.kwargs["params"], {"receive_id_type": "chat_id"})
        self.assertEqual(msg_call.kwargs["headers"]["Authorization"], "Bearer t-xxx")
        body = msg_call.kwargs["json"]
        self.assertEqual(body["receive_id"], "oc_abc")
        self.assertEqual(body["msg_type"], "text")
        # content 必须是 JSON 字符串，不能是对象
        self.assertIsInstance(body["content"], str)
        self.assertIn("前门", body["content"])

    def test_token_is_cached_between_sends(self):
        n = FeishuNotifier(self.cfg)
        with patch("httpx.post", side_effect=[self._token_resp(), JsonResponse(200, {"code": 0}),
                                             JsonResponse(200, {"code": 0})]) as p:
            n.send(EventMessage.from_event(fake_event()))
            n.send(EventMessage.from_event(fake_event()))
        # 第二次发送不应再换 token：3 次调用 = 1 次 token + 2 次发消息
        self.assertEqual(p.call_count, 3)

    def test_api_error_code_becomes_readable(self):
        n = FeishuNotifier(self.cfg)
        with patch("httpx.post", side_effect=[self._token_resp(),
                                             JsonResponse(200, {"code": 232025, "msg": "Bot ability is not activated"})]):
            with self.assertRaises(RuntimeError) as cm:
                n.send(EventMessage.from_event(fake_event()))
        self.assertIn("232025", str(cm.exception))
        self.assertIn("机器人", str(cm.exception))

    def test_403_points_at_release(self):
        n = FeishuNotifier(self.cfg)
        with patch("httpx.post", side_effect=[JsonResponse(403, {})]):
            with self.assertRaises(RuntimeError) as cm:
                n.send(EventMessage.from_event(fake_event()))
        self.assertIn("发布", str(cm.exception))

    def test_secret_never_leaks(self):
        n = FeishuNotifier(self.cfg)
        with patch("httpx.post", side_effect=[JsonResponse(400, {"code": 1, "msg": "bad SECRET-VALUE"})]):
            with self.assertRaises(RuntimeError) as cm:
                n.send(EventMessage.from_event(fake_event()))
        self.assertNotIn("SECRET-VALUE", n.redact(str(cm.exception)))

    def test_discover_lists_groups(self):
        n = FeishuNotifier(self.cfg)
        payload = {"code": 0, "data": {"items": [
            {"chat_id": "oc_1", "name": "家人群", "description": ""},
            {"chat_id": "oc_2", "name": "", "description": "门店"},
        ], "has_more": False}}
        with patch("httpx.post", return_value=self._token_resp()), \
             patch("httpx.get", return_value=JsonResponse(200, payload)):
            chats = n.discover_chats()
        self.assertEqual([c["chat_id"] for c in chats], ["oc_1", "oc_2"])
        self.assertEqual(chats[0]["name"], "家人群")


class CustomBotErrorTests(unittest.TestCase):
    """群机器人失败时 HTTP 仍是 200，必须看返回体；钉钉加签要算签名。"""

    def test_dingtalk_error_body_is_detected(self):
        n = CustomBotNotifier({"provider": "dingtalk", "webhook_url": "https://oapi.dingtalk.com/robot/send?access_token=x"})
        with patch("httpx.post", return_value=JsonResponse(200, {"errcode": 310000, "errmsg": "sign not match"})):
            with self.assertRaises(RuntimeError) as cm:
                n.send(EventMessage.from_event(fake_event()))
        self.assertIn("310000", str(cm.exception))
        self.assertIn("加签", str(cm.exception))

    def test_wecom_error_body_is_detected(self):
        n = CustomBotNotifier({"provider": "wecom", "webhook_url": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=x"})
        with patch("httpx.post", return_value=JsonResponse(200, {"errcode": 93000, "errmsg": "invalid webhook url"})):
            with self.assertRaises(RuntimeError) as cm:
                n.send(EventMessage.from_event(fake_event()))
        self.assertIn("93000", str(cm.exception))

    def test_success_body_passes(self):
        n = CustomBotNotifier({"provider": "wecom", "webhook_url": "https://x"})
        with patch("httpx.post", return_value=JsonResponse(200, {"errcode": 0, "errmsg": "ok"})):
            n.send(EventMessage.from_event(fake_event()))  # 不应抛异常

    def test_dingtalk_signing_appends_timestamp_and_sign(self):
        n = CustomBotNotifier({"provider": "dingtalk", "webhook_url": "https://oapi.dingtalk.com/robot/send?access_token=x",
                               "secret": "SECabc"})
        with patch("httpx.post", return_value=JsonResponse(200, {"errcode": 0})) as p:
            n.send(EventMessage.from_event(fake_event()))
        url = p.call_args.args[0]
        self.assertIn("timestamp=", url)
        self.assertIn("sign=", url)
        self.assertTrue(url.startswith("https://oapi.dingtalk.com/robot/send?access_token=x&"))

    def test_no_secret_means_no_signing(self):
        n = CustomBotNotifier({"provider": "dingtalk", "webhook_url": "https://x?access_token=1"})
        with patch("httpx.post", return_value=JsonResponse(200, {"errcode": 0})) as p:
            n.send(EventMessage.from_event(fake_event()))
        self.assertEqual(p.call_args.args[0], "https://x?access_token=1")

    def test_wecom_ignores_secret(self):
        n = CustomBotNotifier({"provider": "wecom", "webhook_url": "https://x", "secret": "SECabc"})
        with patch("httpx.post", return_value=JsonResponse(200, {"errcode": 0})) as p:
            n.send(EventMessage.from_event(fake_event()))
        self.assertEqual(p.call_args.args[0], "https://x")


class OneBotTests(unittest.TestCase):
    """OneBot 失败也是 HTTP 200；access_token 要同时走 header 和 query。"""

    def test_retcode_failure_is_detected(self):
        n = LocalBridgeNotifier({"preset": "cqhttp", "url": "http://127.0.0.1:3000", "group_id": "1"})
        resp = JsonResponse(200, {"status": "failed", "retcode": 100, "errmsg": "群不存在"})
        with patch("httpx.post", return_value=resp):
            with self.assertRaises(RuntimeError) as cm:
                n.send(EventMessage.from_event(fake_event()))
        self.assertIn("100", str(cm.exception))
        self.assertIn("群不存在", str(cm.exception))

    def test_retcode_zero_passes(self):
        n = LocalBridgeNotifier({"preset": "cqhttp", "url": "http://127.0.0.1:3000", "group_id": "1"})
        with patch("httpx.post", return_value=JsonResponse(200, {"status": "ok", "retcode": 0})):
            n.send(EventMessage.from_event(fake_event()))

    def test_access_token_sent_in_header_and_query(self):
        n = LocalBridgeNotifier({"preset": "cqhttp", "url": "http://127.0.0.1:3000", "user_id": "1",
                                 "access_token": "TOKEN-123"})
        with patch("httpx.post", return_value=JsonResponse(200, {"status": "ok", "retcode": 0})) as p:
            n.send(EventMessage.from_event(fake_event()))
        self.assertEqual(p.call_args.kwargs["headers"]["Authorization"], "Bearer TOKEN-123")
        self.assertEqual(p.call_args.kwargs["params"]["access_token"], "TOKEN-123")

    def test_401_hints_at_token(self):
        n = LocalBridgeNotifier({"preset": "cqhttp", "url": "http://127.0.0.1:3000", "group_id": "1"})
        with patch("httpx.post", return_value=JsonResponse(401, {})):
            with self.assertRaises(RuntimeError) as cm:
                n.send(EventMessage.from_event(fake_event()))
        self.assertIn("access_token", str(cm.exception))

    def test_generic_bridge_does_not_require_ids(self):
        n = LocalBridgeNotifier({"preset": "generic", "url": "http://127.0.0.1:18080/send"})
        self.assertTrue(n.enabled)
        with patch("httpx.post", return_value=JsonResponse(200, {"anything": 1})) as p:
            n.send(EventMessage.from_event(fake_event()))
        self.assertEqual(p.call_args.args[0], "http://127.0.0.1:18080/send")

    def test_legacy_feishu_preset_still_works_as_generic(self):
        # 老配置里的 preset: feishu / openclaw 不能因此失效
        for preset in ("feishu", "openclaw"):
            n = LocalBridgeNotifier({"preset": preset, "url": "http://127.0.0.1:18080/send"})
            self.assertTrue(n.enabled, preset)
            with patch("httpx.post", return_value=JsonResponse(200, {})) as p:
                n.send(EventMessage.from_event(fake_event()))
            self.assertEqual(p.call_args.args[0], "http://127.0.0.1:18080/send")


if __name__ == "__main__":
    unittest.main(verbosity=2)
