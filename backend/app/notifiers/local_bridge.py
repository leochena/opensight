"""本地桥接器通知：QQ（OneBot v11）与自定义本地 HTTP。

关键区别：
- QQ / 微信机器人本体跑在你本机，由它主动与平台建立长连接 / 反向 WebSocket；
- 互照 只需 POST 到 127.0.0.1 上的桥接器 HTTP 接口；
- 全程没有"公网回调地址"，也就不需要域名或内网穿透。

preset:
- cqhttp    OneBot v11：NapCat / LLOneBot / Lagrange / go-cqhttp 的
            /send_private_msg、/send_group_msg
- generic   发送 {"text": ..., "event": {...}} 到自填的本地 URL
            （OpenClaw 这类本地 Agent、或任何你自己写的本地转发服务都用它）

历史 preset `openclaw` / `feishu` 仍被接受并按 generic 处理，避免老配置失效；
飞书请改用独立的「飞书（自建应用）」通道（App ID + App Secret），
它不需要任何本地程序。
"""
from __future__ import annotations

import httpx

from .base import BaseNotifier, EventMessage


class LocalBridgeNotifier(BaseNotifier):
    name = "local_bridge"

    def __init__(self, cfg: dict | None = None) -> None:
        super().__init__(cfg)
        self.preset = str(self.cfg.get("preset", "generic")).strip().lower()
        self.url = str(self.cfg.get("url", "")).strip()
        self.user_id = str(self.cfg.get("user_id", "")).strip()
        self.group_id = str(self.cfg.get("group_id", "")).strip()
        self.access_token = str(self.cfg.get("access_token", "")).strip()

    @property
    def is_onebot(self) -> bool:
        return self.preset == "cqhttp"

    @property
    def credentials_ok(self) -> bool:
        if not self.url:
            return False
        if self.is_onebot:
            return bool(self.user_id or self.group_id)
        return True  # generic / openclaw / feishu(旧) 都只需要一个本地地址

    def redact(self, text: str) -> str:
        return text.replace(self.access_token, "***") if self.access_token else text

    def _check(self, r: httpx.Response) -> None:
        if r.status_code in (401, 403):
            raise RuntimeError(
                f"桥接器拒绝访问（{r.status_code}）：如果 NapCat / LLOneBot 等配置了 access_token，"
                "请在这里填同一个值"
            )
        if r.status_code >= 400:
            raise RuntimeError(f"桥接器返回 HTTP {r.status_code}：{r.text[:200]}")
        if not self.is_onebot:
            return
        # OneBot 规范：无论成功失败 HTTP 都是 200，失败体现在 retcode / status 里
        try:
            data = r.json() or {}
        except Exception:
            return
        status = data.get("status")
        retcode = data.get("retcode")
        if status in (None, "ok") and retcode in (None, 0):
            return
        detail = str(data.get("errmsg") or data.get("wording") or data.get("msg") or "")
        raise RuntimeError(f"OneBot 返回失败（retcode={retcode}）：{detail}")

    def send(self, msg: EventMessage) -> None:
        if self.is_onebot:
            if self.group_id:
                url = self.url.rstrip("/") + "/send_group_msg"
                body: dict = {"group_id": self.group_id, "message": msg.text()}
            else:
                url = self.url.rstrip("/") + "/send_private_msg"
                body = {"user_id": self.user_id, "message": msg.text()}
        else:
            url = self.url
            body = {"text": msg.text(), "event": msg.payload()}

        headers: dict = {}
        params: dict = {}
        if self.access_token:
            # 同时带 Authorization 头和 access_token 查询参数，兼容各类 OneBot 实现
            headers["Authorization"] = f"Bearer {self.access_token}"
            params["access_token"] = self.access_token

        r = httpx.post(
            url,
            json=body,
            headers=headers or None,
            params=params or None,
            timeout=10,
        )
        self._check(r)
