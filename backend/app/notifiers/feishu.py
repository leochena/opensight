"""飞书自建应用机器人通知：App ID + App Secret，纯出站 HTTPS，不需要域名。

正确用法（和 Telegram 一样，是「互照 主动连出去」）：
1. 飞书开放平台创建企业自建应用 → 应用能力里添加「机器人」
2. 权限管理开通应用身份权限：
   - 发消息：im:message 或 im:message:send_as_bot
   - 列群（界面的「自动获取」要用）：im:chat 或 im:chat:readonly
   - 发图片：im:resource
3. 版本管理与发布 → 创建版本并发布（未发布 / 未审批的应用调 API 会 403）
4. 把机器人拉进要接收告警的群（或让用户在机器人可用范围内）
5. 在「设置」页填 App ID / App Secret，点「自动获取」选群即可

不需要长连接：官方 SDK 的 ws 长连接只在你要「接收用户发给机器人的指令」时才需要；
只推送告警的话，直接调开放平台 HTTP 接口就行，本机不用跑任何程序，也不用域名。
"""
from __future__ import annotations

import json
import logging
import os
import time

import httpx

from .base import BaseNotifier, EventMessage

log = logging.getLogger("mutuallight.notifier.feishu")

API_BASE = "https://open.feishu.cn/open-apis"
RECEIVE_ID_TYPES = ("chat_id", "open_id", "user_id", "union_id", "email")

# tenant_access_token 有效期约 2 小时。通知器每次分发都会重建实例，
# 所以缓存放在模块级，按 app_id 存，避免每次命中都去换一次 token。
_TOKEN_CACHE: dict[str, tuple[str, float]] = {}

# 官方文档里明确给出的错误码 → 人话
_CODE_HINTS = {
    232004: "App ID 不存在，请核对「凭证与基础信息」里的 App ID",
    232025: "应用还没开启「机器人」能力（应用能力 → 添加机器人能力）",
    230017: "资源必须由发送消息的同一个应用上传",
    234011: "图片格式不支持（仅 JPEG / PNG / WEBP / GIF / BMP / TIFF / ICO）",
    234039: "图片分辨率超限（GIF ≤ 2000x2000，其他 ≤ 12000x12000）",
}


class FeishuNotifier(BaseNotifier):
    name = "feishu"

    def __init__(self, cfg: dict | None = None) -> None:
        super().__init__(cfg)
        self.app_id = str(self.cfg.get("app_id", "")).strip()
        self.app_secret = str(self.cfg.get("app_secret", "")).strip()
        self.receive_id_type = str(self.cfg.get("receive_id_type", "chat_id")).strip().lower()
        if self.receive_id_type not in RECEIVE_ID_TYPES:
            self.receive_id_type = "chat_id"
        self.receive_id = str(self.cfg.get("receive_id", "")).strip()
        self.include_photo = bool(self.cfg.get("include_photo", True))
        self.api_base = str(self.cfg.get("api_base", API_BASE)).rstrip("/")

    @property
    def credentials_ok(self) -> bool:
        return bool(self.app_id and self.app_secret and self.receive_id)

    def redact(self, text: str) -> str:
        return text.replace(self.app_secret, "***") if self.app_secret else text

    # ---------- 内部工具 ----------

    def _fail(self, action: str, code, detail: str = "") -> RuntimeError:
        hint = _CODE_HINTS.get(code if isinstance(code, int) else -1, "")
        parts = [f"{action} 失败"]
        if code not in (None, ""):
            parts.append(f"（code {code}）")
        if detail:
            parts.append(f"：{detail}")
        if hint:
            parts.append(f" —— {hint}")
        return RuntimeError("".join(parts))

    def _json(self, r: httpx.Response, action: str) -> dict:
        try:
            data = r.json() or {}
        except Exception:
            data = {}
        if r.status_code == 403:
            raise RuntimeError(
                f"{action} 失败（403）：应用可能还没发布版本 / 未通过管理员审批，或所需权限未开通"
            )
        if r.status_code >= 400:
            raise self._fail(action, data.get("code"), str(data.get("msg") or r.text[:200]))
        code = data.get("code")
        if code not in (0, None):
            raise self._fail(action, code, str(data.get("msg") or ""))
        return data

    def _token(self) -> str:
        now = time.time()
        cached = _TOKEN_CACHE.get(self.app_id)
        if cached and cached[1] > now + 60:
            return cached[0]
        r = httpx.post(
            f"{self.api_base}/auth/v3/tenant_access_token/internal",
            json={"app_id": self.app_id, "app_secret": self.app_secret},
            timeout=10,
        )
        data = self._json(r, "获取 tenant_access_token")
        token = str(data.get("tenant_access_token") or "")
        if not token:
            raise RuntimeError("获取 tenant_access_token 失败：返回体里没有 token，请检查 App ID / App Secret")
        expire = int(data.get("expire") or 7200)
        _TOKEN_CACHE[self.app_id] = (token, now + max(60, expire - 120))
        return token

    def _auth(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def _post_message(self, token: str, msg_type: str, content: dict) -> dict:
        # 注意：content 必须是 JSON 字符串，不能直接传对象
        body = {
            "receive_id": self.receive_id,
            "msg_type": msg_type,
            "content": json.dumps(content, ensure_ascii=False),
        }
        r = httpx.post(
            f"{self.api_base}/im/v1/messages",
            params={"receive_id_type": self.receive_id_type},
            headers=self._auth(token),
            json=body,
            timeout=10,
        )
        return self._json(r, "发送消息")

    def _upload_image(self, token: str, path: str) -> str:
        with open(path, "rb") as fh:
            r = httpx.post(
                f"{self.api_base}/im/v1/images",
                headers=self._auth(token),
                data={"image_type": "message"},
                files={"image": (os.path.basename(path), fh, "image/jpeg")},
                timeout=20,
            )
        data = self._json(r, "上传图片")
        key = str((data.get("data") or {}).get("image_key") or "")
        if not key:
            raise RuntimeError("上传图片失败：返回体里没有 image_key")
        return key

    # ---------- 对外接口 ----------

    def send(self, msg: EventMessage) -> None:
        token = self._token()
        self._post_message(token, "text", {"text": msg.text()})
        # 有本地快照时再补一张图（需要 im:resource 权限；失败不影响文字消息）
        if self.include_photo and msg.snapshot_path and os.path.exists(msg.snapshot_path):
            try:
                key = self._upload_image(token, msg.snapshot_path)
                self._post_message(token, "image", {"image_key": key})
            except Exception as e:
                log.warning("飞书发图失败，仅保留文字消息: %s", self.redact(str(e)))

    def discover_chats(self) -> list[dict]:
        """列出机器人所在的群，供界面一键选 chat_id。

        注意：官方接口返回的群列表不包含单聊（p2p）。想推给个人请把
        receive_id_type 改成 open_id / user_id / email 并手填对应 ID。
        """
        token = self._token()
        chats: list[dict] = []
        page = ""
        for _ in range(10):
            params: dict = {"page_size": 50}
            if page:
                params["page_token"] = page
            r = httpx.get(
                f"{self.api_base}/im/v1/chats",
                params=params,
                headers=self._auth(token),
                timeout=10,
            )
            data = self._json(r, "获取群列表")
            block = data.get("data") or {}
            for it in block.get("items") or []:
                chats.append({
                    "chat_id": str(it.get("chat_id") or ""),
                    "name": str(it.get("name") or ""),
                    "description": str(it.get("description") or ""),
                })
            if not block.get("has_more"):
                break
            page = str(block.get("page_token") or "")
            if not page:
                break
        return chats
