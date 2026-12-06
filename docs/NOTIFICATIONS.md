# 告警通知配置

## 先说结论：Webhook 和 Bot 长连接到底谁需要域名

需要公网域名的不是"Webhook 这个概念"，而是**接收方的 HTTP 服务器**。

| 方式 | 谁主动发起连接 | 你是否需要公网 IP / 域名 / 内网穿透 |
| --- | --- | --- |
| Telegram Bot | 互照 → `api.telegram.org`（出站 HTTPS） | **不需要** |
| 企业微信 / 钉钉 / 飞书群机器人 | 互照 → 平台给的 Webhook URL（出站 POST） | **不需要** |
| QQ / 微信本地机器人（OpenClaw、go-cqhttp、NapCat、Lagrange） | 机器人本体 → 平台长连接 / 反向 WS；互照 → `127.0.0.1`（本机 HTTP） | **不需要** |
| 传统 Webhook，接收方是公网服务 | 互照 → 你的公网地址 | **需要**（域名或公网 IP + 端口，通常还要 HTTPS） |
| 传统 Webhook，接收方是本机服务（Home Assistant / Node-RED） | 互照 → `127.0.0.1:端口` | **不需要** |

两个容易混的点：

1. **"Bot 不需要域名"的原因是连接方向反过来了。** Telegram 的 long polling、QQ 官方机器人的反向 WebSocket，都是你本机的客户端主动连出去，平台不需要找到你。OpenClaw 这类本地 Agent 同理。
2. **互照 只发告警、不收指令，所以连 long polling 都用不上。** `sendMessage` / 群机器人 Webhook 都是纯出站请求；long polling（`getUpdates`）只在机器人需要"接收并响应用户命令"时才需要。也就是说，这里的配置比普通聊天机器人还简单：一个 token 或一个 URL 就够了。

因此 互照 的默认推荐是 **Telegram（全球可用）或群机器人 + 本地桥接器**；传统 Webhook 保留为高级选项。

---

## 配置位置

**推荐：直接在 Web 界面配置。** 进入左侧「设置」页，勾选通道开关、点「配置」填写参数，保存即生效，无需重启。每个通道配置完可点「测试此通道」单独验证，页头也能一键「测试全部已启用通道」。

密钥只存本机数据库，界面读取时脱敏显示（`••••••`），保存时留空表示不修改原密钥。

界面配置保存在本地 SQLite（`app_settings` 表），优先级高于 `config/config.yaml`。这样设计是因为容器内 `config.yaml` 是只读挂载，无法从界面写回。

**也可以改配置文件。** 所有通道也支持在 `config/config.yaml` 的 `notifications:` 段配置，作为初始值或批量部署方式，改完重启：

```bash
docker compose restart api worker
```

注意：`enabled: false` 的通道一律不会被启用（即使凭据已填写）；只有显式 `enabled: true` 或省略该字段（兼容老配置）时才按凭据是否完整判断。

可在 Web 界面「设置」页查看已启用的通道名，并逐个或全部点击测试。

也可以直接调用（不带 channel 参数时测试全部已启用通道）：

```bash
curl -X POST http://localhost:8080/api/notifications/test
curl -X POST "http://localhost:8080/api/notifications/test?channel=telegram"
```

返回示例：`{"telegram": "ok", "local_bridge": "error: ..."}`。单个通道失败不影响其他通道，也不影响识别主流程。指定未启用的通道时返回空对象 `{}`，不会误发请求。

读取与修改配置（敏感字段脱敏）：

```bash
curl http://localhost:8080/api/notifications
curl -X PUT http://localhost:8080/api/notifications \
  -H "Content-Type: application/json" \
  -d '{"telegram":{"enabled":true,"bot_token":"<token>","chat_id":"<chat_id>"}}'
```

---

## 1. Telegram（推荐，个人最省事）

**三步，全程不需要域名、不需要查 chat_id：**

1. 在 Telegram 找 `@BotFather`，发送 `/newbot`，按提示取名，拿到 token，形如 `123456:AA...`。
2. 在「设置」页把 token 粘贴进 Telegram 通道，点「自动获取」。如果还没给机器人发过消息，页面会直接给出**你机器人的可点击链接**，点开按一下 `Start`（或随便发一条消息），再点一次「自动获取」。
3. 页面列出刚给你发过消息的会话，点一下就填好 chat_id，然后「保存」→ 点「测试此通道」。

> 为什么不用手工查 chat_id：个人用户很难查到自己的 ID，手动填错一位就会 400。自动获取直接列出会话让你点选，填不错。

**常见报错对照**（界面会直接把 Telegram 的英文报错翻成中文）：

| 现象 | 原因 | 怎么办 |
| --- | --- | --- |
| 「chat_id 填成了机器人自己的 ID」 | 把 bot id 当成了 chat_id | 清空该栏，用「自动获取」选会话 |
| 「找不到这个 chat_id」 | 机器人还没被你启动，或 ID 填错 | 先给机器人发一条消息，再「自动获取」 |
| 「机器人被你屏蔽了」 | 你在 Telegram 里拉黑了它 | 解除屏蔽并点一次 `Start` |
| 「Bot Token 无效或已失效」 | token 抄错或已被撤销 | 回 `@BotFather` 发 `/token` 重新获取 |

如果仍想手动填，也可以：

```bash
# 先给机器人发条消息，再看最近会话
curl "https://api.telegram.org/bot<TOKEN>/getUpdates"
# 或在 Telegram 里找 @userinfobot 问自己的 ID
```

配置文件写法：

```yaml
notifications:
  telegram:
    enabled: true
    bot_token: "123456:AAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
    chat_id: "123456789"
    include_photo: true   # 命中时把本地快照作为图片上传；设为 false 则只发文字
```

不需要在路由器开端口，不需要域名，不需要 ngrok/frp。人脸快照是你主动上传到 Telegram，之后存在 Telegram 服务器上——如果这一点不可接受，请把 `include_photo` 设为 `false`。

如需自架 Bot API 服务器（杜绝数据经过官方云），可填 `api_base: "http://127.0.0.1:8081"` 指向本地 Bot API 实现。

---

## 2. 企业微信 / 钉钉 群机器人

在企业微信群 / 钉钉群 / 飞书群里添加一个"自定义机器人"，复制它给出的 Webhook URL，然后：

```yaml
notifications:
  custom_bot:
    enabled: true
    provider: wecom        # wecom | dingtalk | feishu | generic
    webhook_url: "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=..."
```

这个 URL 是平台给你用来**往群里发消息**的，不是让你提供回调地址，所以同样不需要域名。注意不要把群机器人的 key 提交到 Git。

---

## 3. 飞书 / QQ / 微信：本地长连接机器人

飞书、QQ、微信都能用**长连接**方式接入，核心思路一致：机器人程序跑在你自己的电脑上、由它主动连平台，**互照 只把消息 POST 到本机地址**，所以你不需要域名、公网 IP 或内网穿透。

### 飞书（长连接）

飞书开放平台的自建应用支持长连接模式（官方 Python SDK `lark-oapi` 的 `ws` 客户端），不需要配置回调地址、不需要公网域名。做法：

1. 在[飞书开放平台](https://open.feishu.cn/)创建企业自建应用，开启机器人能力。
2. 在你自己电脑上跑一个用 `lark-oapi` 长连接的最小客户端，它收到本机 HTTP 请求后调用飞书发消息接口。
3. 在「设置」页选 `本地长连接机器人` → 协议选「飞书（长连接）」，地址填这个客户端的本机地址。

```yaml
notifications:
  local_bridge:
    enabled: true
    preset: feishu
    url: "http://127.0.0.1:你的端口/notify"
```

> 飞书也有"群机器人 Webhook"方式，但那需要你有一个群；个人自用推荐上面的长连接模式，更灵活也不依赖群。

### QQ / 微信（go-cqhttp / NapCat / Lagrange 等）

QQ 和微信官方都没有"个人号 Bot + 公网回调"的友好方案。可行做法是在同一台机器上运行一个本地桥接器，由它维护与平台的长连接，互照 只跟它说本地 HTTP。

### OpenClaw / 自建桥接器（通用 JSON）

```yaml
notifications:
  local_bridge:
    enabled: true
    preset: openclaw
    url: "http://127.0.0.1:你的端口/你的发送路径"
```

互照 会 POST 以下 JSON：

```json
{
  "text": "互照 候选匹配\n摄像头：前门\n……",
  "event": { "event_id": 12, "camera": "前门", "person": "张三", "similarity": 0.82, "time": "...", "note": "..." }
}
```

桥接器收到后按自己的方式发到 QQ / 微信即可。如果桥接器暴露的是 WebSocket 而非本地 HTTP，请在桥接器侧加一层本地 HTTP 入口，或用它的官方发送接口填到 `url`。

### go-cqhttp / NapCat / Lagrange（QQ）

这些实现兼容 CQHTTP 协议，本地默认监听 `5700`：

```yaml
notifications:
  local_bridge:
    enabled: true
    preset: cqhttp
    url: "http://127.0.0.1:5700"
    user_id: "12345678"     # 私聊目标 QQ
    group_id: ""            # 填了则发群，优先于 user_id
```

互照 会调用 `/send_private_msg` 或 `/send_group_msg`。机器人本体用 QQ 协议主动连腾讯服务器，你这边不需要公网地址。

### 微信个人号

没有官方个人号 Bot API。企业微信场景请直接用上面的 `provider: wecom`；需要个人微信收消息时，只能通过你自行选择的本地桥接器接入，并自行评估账号与合规风险。

---

## 4. 传统 Webhook（高级）

```yaml
notifications:
  webhook:
    enabled: true
    url: "https://your-domain.example.com/mutuallight-hook"
```

POST 的 JSON 与上面 `event` 字段一致。只有当你把接收服务架在公网上时才需要域名/穿透；接收端在局域网就填 `http://127.0.0.1:端口`。

旧版配置 `events.webhook_url` 和 `events.mqtt` 仍然兼容：只要配置文件里没有 `notifications:` 段，就会回退读取旧字段。

## 5. MQTT

```yaml
notifications:
  mqtt:
    enabled: true
    host: "192.168.1.10"
    port: 1883
    topic: "opensight/events"
    username: ""
    password: ""
```

需要安装 `paho-mqtt`（可加入 `backend/requirements.txt`）。

---

## 安全与合规提醒

- token、Webhook key、bot 密码都属于凭据：不要提交到 Git，文件权限建议 `chmod 600 config/config.yaml`。
- 告警消息里包含比对库人员的姓名和相似度。只发给你自己或得到授权的人，不要发到公开群。
- 所有通知都标注"仅供人工复核，非身份认定"。收到告警后请到现场核实；发现违法犯罪线索请拨打 110。
