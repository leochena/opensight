"""群自定义机器人通知：企业微信 / 钉钉 / 飞书群机器人。

这类机器人由平台在群里直接给你一个 Webhook URL，复制粘贴即可，
消息是 互照 主动 POST 出去的，不需要域名或公网 IP。

和「飞书（自建应用）」通道的区别：
- 这里的飞书是**群自定义机器人**，只要一个 Webhook URL，但必须先有一个群；
- 自建应用走 App ID + App Secret，可以推给指定的人，不依赖群。

注意：这类接口失败时 HTTP 状态码往往仍是 200，错误在返回体里
（钉钉 errcode、企微 errcode、飞书 code），所以必须解析返回体，
否则「测试此通道」会误报成功。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import time
import urllib.parse

import httpx

from .base import BaseNotifier, EventMessage

PROVIDERS = {"wecom", "dingtalk", "feishu", "generic"}

_PROVIDER_HINTS = {
    "dingtalk": "钉钉常见原因：安全设置（自定义关键词 / 加签 / IP 白名单）与配置不匹配。启用加签时请填 SEC 开头的密钥；用关键词模式时请把「互照」设成关键词",
    "wecom": "企业微信常见原因：Webhook URL 复制不完整（应形如 https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...）",
    "feishu": "飞书群自定义机器人请确认 URL 完整；如需推给个人或开启签名校验，请改用「飞书（自建应用）」通道",
}


class CustomBotNotifier(BaseNotifier):
    name = "custom_bot"

    def __init__(self, cfg: dict | None = None) -> None:
        super().__init__(cfg)
        self.provider = str(self.cfg.get("provider", "wecom")).strip().lower()
        self.url = str(self.cfg.get("webhook_url", "")).strip()
        self.secret = str(self.cfg.get("secret", "")).strip()

    @property
    def credentials_ok(self) -> bool:
        return bool(self.url) and self.provider in PROVIDERS

    def redact(self, text: str) -> str:
        return text.replace(self.secret, "***") if self.secret else text

    def _body(self, text: str) -> dict:
        if self.provider in ("wecom", "dingtalk"):
            return {"msgtype": "text", "text": {"content": text}}
        if self.provider == "feishu":
            return {"msg_type": "text", "content": {"text": text}}
        return {"text": text}

    def _signed_url(self) -> str:
        """钉钉「加签」安全设置：timestamp + \\n + secret 做 HmacSHA256 → base64 → urlEncode。"""
        if self.provider != "dingtalk" or not self.secret:
            return self.url
        timestamp = str(round(time.time() * 1000))
        string_to_sign = f"{timestamp}\n{self.secret}"
        digest = hmac.new(
            self.secret.encode("utf-8"), string_to_sign.encode("utf-8"), digestmod=hashlib.sha256
        ).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(digest))
        sep = "&" if "?" in self.url else "?"
        return f"{self.url}{sep}timestamp={timestamp}&sign={sign}"

    def _check(self, r: httpx.Response) -> None:
        if r.status_code >= 400:
            raise RuntimeError(f"{self.provider} 返回 HTTP {r.status_code}：{r.text[:200]}")
        if self.provider == "generic":
            return
        try:
            data = r.json() or {}
        except Exception:
            return  # 返回体不是 JSON，按成功处理（有些自建接收端只回文本）
        # 钉钉 / 企微用 errcode，飞书群机器人用 code（老版用 StatusCode）
        code = data.get("errcode", data.get("code", data.get("StatusCode")))
        if code in (0, None, ""):
            return
        detail = str(data.get("errmsg") or data.get("msg") or data.get("StatusMessage") or "")
        hint = _PROVIDER_HINTS.get(self.provider, "")
        raise RuntimeError(
            f"{self.provider} 返回错误 {code}：{detail}" + (f" —— {hint}" if hint else "")
        )

    def send(self, msg: EventMessage) -> None:
        r = httpx.post(self._signed_url(), json=self._body(msg.text()), timeout=10)
        self._check(r)
