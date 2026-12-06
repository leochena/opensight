# 告警通知配置

## 先说结论：Webhook 和 Bot 长连接到底谁需要域名

需要公网域名的不是"Webhook 这个概念"，而是**接收方的 HTTP 服务器**。

| 方式 | 谁主动发起连接 | 你是否需要公网 IP / 域名 / 内网穿透 |
| --- | --- | --- |
| Telegram Bot | 互照 → `api.telegram.org`（出站 HTTPS） | **不需要** |
| 飞书自建应用（App ID + App Secret） | 互照 → `open.feishu.cn`（出站 HTTPS） | **不需要** |
| 企业微信 / 钉钉 / 飞书群自定义机器人 | 互照 → 平台给的 Webhook URL（出站 POST） | **不需要** |
| QQ 本地机器人（NapCat / LLOneBot / Lagrange 等 OneBot 实现） | 机器人本体 → 平台长连接 / 反向 WS；互照 → `127.0.0.1`（本机 HTTP） | **不需要** |
| 传统 Webhook，接收方是公网服务 | 互照 → 你的公网地址 | **需要**（域名或公网 IP + 端口，通常还要 HTTPS） |
| 传统 Webhook，接收方是本机服务（Home Assistant / Node-RED） | 互照 → `127.0.0.1:端口` | **不需要** |

两个容易混的点：

1. **"Bot 不需要域名"的原因是连接方向反过来了。** 飞书开放平台、Telegram、群机器人都是 互照 主动连出去，平台不需要找到你；QQ 这类没有开放推送接口的平台，则由你本机的机器人程序主动连出去。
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

## 2. 飞书（自建应用机器人，App ID + App Secret）

**只要 App ID 和 App Secret，不需要域名、不需要在本机跑任何程序。** 和 Telegram 一样，是 互照 主动连 `open.feishu.cn`。

### 五步配置

1. 打开[飞书开放平台](https://open.feishu.cn/) → 创建**企业自建应用**。
2. 「应用能力」→ 添加**机器人**能力（不开这个，发消息会报 `232025`）。
3. 「权限管理」→ 开通应用身份权限：
   - 发消息：`im:message`（或 `im:message:send_as_bot`）
   - 界面「自动获取群列表」要用：`im:chat`（或 `im:chat:readonly`）
   - 想让告警附带命中截图：`im:resource`
4. 「版本管理与发布」→ 创建版本并发布。**未发布 / 未审批的应用调 API 会 403。**
5. 把机器人拉进要接收告警的群（群设置 → 群机器人 → 添加），或在管理后台把用户加进应用可用范围。

然后在「设置」页勾选「飞书（自建应用机器人）」，填 App ID（`cli_` 开头）和 App Secret，点「自动获取群列表」→ 点选群 → 保存 →「测试此通道」。

```yaml
notifications:
  feishu:
    enabled: true
    app_id: "cli_a7xxxxxxxxxxxx"
    app_secret: "你的 App Secret"
    receive_id_type: chat_id      # chat_id | open_id | user_id | union_id | email
    receive_id: "oc_xxxxxxxxxxxx" # 群 chat_id，或用户的 open_id / user_id / 邮箱
    include_photo: true           # 附带命中截图（需 im:resource 权限）
```

### 常见疑问

- **要不要用官方 SDK 的长连接？** 不要。`lark-oapi` 的 ws 长连接只在你要"接收用户发给机器人的指令 / 事件"时才需要；只推送告警直接调 HTTP 接口即可，本机不用跑程序。
- **能不能推给个人而不是群？** 能。把 `receive_id_type` 改成 `open_id` / `user_id` / `email` 并填对应 ID。注意官方"群列表"接口**不返回单聊**，所以「自动获取」只列群。
- **发图怎么实现？** 先 `POST /open-apis/im/v1/images`（`image_type=message`）拿 `image_key`，再发一条 `msg_type=image` 消息；`content` 必须是 JSON **字符串**。互照 已自动处理这两步。
- **和"飞书群自定义机器人"有什么区别？** 群自定义机器人只要一个 Webhook URL（见下一节的 `custom_bot`），但必须先有个群、且不能推给个人；自建应用更灵活，也支持发图。

---

## 3. 企业微信 / 钉钉 / 飞书 群自定义机器人

在企业微信群 / 钉钉群 / 飞书群里添加"自定义机器人"，复制它给出的 Webhook URL：

```yaml
notifications:
  custom_bot:
    enabled: true
    provider: wecom        # wecom | dingtalk | feishu | generic
    webhook_url: "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=..."
    secret: ""             # 仅钉钉：启用"加签"时填 SEC 开头的密钥
```

这个 URL 是平台给你用来**往群里发消息**的，不是让你提供回调地址，所以同样不需要域名。注意不要把群机器人的 key 提交到 Git。

**钉钉的安全设置三选一**（自定义关键词 / 加签 / IP 白名单）：

- 选**加签**：把 SEC 开头的密钥填进 `secret`，互照 会按 `timestamp + "\n" + secret` 做 HmacSHA256 → base64 → urlEncode，拼到 URL 上；
- 选**关键词**：消息里必须含该关键词才会发出去 —— 把关键词设成 `互照` 即可（告警正文本来就带"互照"）；
- 选 **IP 白名单**：填你运行 互照 的机器 IP。

这类接口**失败时 HTTP 状态码通常还是 200**，错误在返回体里（钉钉 / 企微 `errcode`、飞书 `code`）。互照 会解析返回体，所以"测试此通道"报成功就是真的成功。

---

## 4. QQ（OneBot v11）与本地桥接器

QQ 没有面向个人的官方推送接口，可行做法是在同一台机器上跑一个 OneBot 实现，由它连 QQ、互照 只 POST 到它的本机地址 —— 不需要域名。

主流实现：**NapCat**、**LLOneBot**、**Lagrange**（go-cqhttp 已归档停更，不建议新用）。

```yaml
notifications:
  local_bridge:
    enabled: true
    preset: cqhttp
    url: "http://127.0.0.1:3000"   # 端口以实现端「HTTP 服务器」里显示的为准
    user_id: "12345678"            # 私聊目标 QQ
    group_id: ""                   # 填了则发群，优先于 user_id
    access_token: ""               # 实现端配了 access_token 才填，要填同一个值
```

要点：

- 互照 调用 `/send_private_msg` 或 `/send_group_msg`；
- `access_token` 会同时用 `Authorization: Bearer` 头和 `?access_token=` 查询参数发送，兼容各类实现；实现端配了而这里不填会 401；
- OneBot **失败也是 HTTP 200**（看 `retcode` / `status`），互照 会校验，不会假报成功；
- 这类实现基于非官方协议，**存在账号被封与违反平台服务协议的风险**，请用小号并自行评估。

### 自定义本地 HTTP（OpenClaw 等本地 Agent）

```yaml
notifications:
  local_bridge:
    enabled: true
    preset: generic
    url: "http://127.0.0.1:你的端口/你的发送路径"
```

互照 会 POST 以下 JSON：

```json
{
  "text": "互照 候选匹配\n摄像头：前门\n……",
  "event": { "event_id": 12, "camera": "前门", "person": "张三", "similarity": 0.82, "time": "...", "note": "..." }
}
```

桥接器收到后按自己的方式发出去即可。如果桥接器暴露的是 WebSocket 而非本地 HTTP，请在桥接器侧加一层本地 HTTP 入口。

### 微信个人号

**没有官方个人号 Bot API。** 企业微信场景请直接用上面的 `provider: wecom`；确实需要个人微信收消息时，只能自行选择本地桥接器接入，并自行评估账号封禁与合规风险。

---

## 5. 传统 Webhook（高级）

```yaml
notifications:
  webhook:
    enabled: true
    url: "https://your-domain.example.com/mutuallight-hook"
```

POST 的 JSON 与上面 `event` 字段一致。只有当你把接收服务架在公网上时才需要域名/穿透；接收端在局域网就填 `http://127.0.0.1:端口`。

旧版配置 `events.webhook_url` 和 `events.mqtt` 仍然兼容：只要配置文件里没有 `notifications:` 段，就会回退读取旧字段。

## 6. MQTT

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
