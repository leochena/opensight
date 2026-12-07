# 互照 MutualLight

**人人帮人人的公益个人项目** —— 本地优先、隐私保护的开源辅助识别工具。人脸：寻亲 · 防走失 · 店铺安防；宠物：走失找回 · 出入提醒

> **互照**（MutualLight，取自"互相照亮"）是一个自托管的计算机视觉工具。它在你自己的硬件上运行，摄像头画面与比对数据**永不出内网**。项目不内置、不提供、不推荐任何特定人物的图像数据；比对库完全由使用者手动导入，并由使用者自行承担合规责任。
>
> 项目原名 OpenSight，后更名为互照，以明确"人人帮人人"的公益定位。仓库地址沿用原路径以保持既有链接可用；内部环境变量、数据文件与镜像路径也保留 `opensight` 标识，确保老用户平滑升级。
>
> 本仓库（Gitee）与 GitHub 主仓库 `leochena/opensight` 保持同步，代码与文档完全一致；仅本文件中的克隆地址与 Issues 链接按 Gitee 适配。

---

## 项目定位

面向公益互助与家庭 / 小场所安防场景 —— 你贡献一份照片，别人多一分希望；别人开放一个合法接口，你也多一分找到的可能：

- **寻亲辅助**：家属把走失亲人的照片导入比对库，系统对摄像头画面做相似度提醒（结果仅供人工复核，不作为身份认定）
- **防走失**：老人、儿童、认知障碍者走失时，在出入口做辅助提醒
- **店铺熟客/员工提醒**：识别已登记的员工或常客，做迎宾或管理提醒
- **安防辅助**：对已登记的特定人员（如已拉黑人员）出现时提醒店员注意
- **宠物**：走失宠物找回辅助、自家猫狗出入提醒、寄养/宠物店登记提醒（见 [docs/PETS.md](docs/PETS.md)）

**明确不做**：身份终局认定、执法、监控不特定公众、人脸数据买卖、云端集中比对。

---

## 核心特性

- **纯本地**：所有推理在本机完成，无外部 API 调用；断网可用
- **灵活接入**：ONVIF 自动发现、RTSP / RTSPS（自签证书自动转 go2rtc `rtspx://`）、WebRTC（go2rtc 中转）、USB 摄像头、手机 IP 摄像头
- **双识别域**：人脸与宠物分开建库、分别识别、互不混比；一路摄像头可同时识别人和宠物
- **真实模型开箱可用**：人脸 InsightFace `buffalo_sc`、宠物 open-noodle ONNX（Apache-2.0，均已本地实测），**模型固化在镜像内，零下载、完全离线可用**；mock 仅作降级
- **用户自建比对库**：手动上传照片，本地提取特征向量；可设相似度阈值、按库分组；宠物库可记录物种/品种
- **事件与告警**：Telegram Bot、企微/钉钉/飞书群机器人、本地长连接桥接器（OpenClaw / QQ）、Webhook、MQTT；**绝大多数通道不需要公网域名**
- **事件留证**：命中自动存单帧快照 + 前后各 5 秒告警视频片段（MP4），事件页可直接播放/下载，全程本地、异步录制不影响识别
- **真正的实时预览**：浏览器经 nginx `/rtc/` 同源反代与 go2rtc 建立 WebRTC，H.264 由浏览器原生解码；无插件、无公网 STUN、无需额外暴露端口
- **使用引导页**：打开即见两类场景 —— 公益寻人（寻亲辅助 / 防走失 / 网上追逃信息，仅官方渠道导航）与场所适用（街边小铺 / 物业服务中心，含操作步骤与一键跳转建库、接摄像头、查看合规设置）。只做导航与配置引导，不落地任何人员照片或名单
- **现代 Web UI**：实时预览、事件流、比对库管理、一键启停
- **合规内建**：显著告知标识生成、审计日志、数据一键清除、留存期可配置

---

## 技术架构

```
摄像头(ONVIF/RTSP/USB) → go2rtc(流中转/WebRTC) → 互照 Worker
                                                      │
                              ┌───────────────────────┼────────────────────┐
                              ▼                       ▼                    ▼
                        人脸检测/对齐           特征提取/比对          事件引擎
                        (InsightFace)          (本地向量库)    (Bot/桥接器/Webhook/MQTT)
                              │                       │                    │
                              └───────────────────────┼────────────────────┘
                                                      ▼
                                          FastAPI + SQLite（本地）
                                                      ▼
                                          React Web UI（本地:8080）
```

实时预览走独立链路：**浏览器 → nginx `/rtc/`（WebSocket Upgrade）→ go2rtc → WebRTC 视频轨 → 浏览器原生解码**。容器全部使用 bridge 网络，服务名互访；go2rtc 对外映射 `1984/8554/8555/8556`，页面只访问同源的 `8080`。

全部组件通过 Docker Compose 编排，一条命令启动。

---

## 快速开始

```bash
git clone https://gitee.com/laochendeai/opensight.git opensight
cd opensight
cp .env.example .env
docker compose up -d
```

打开 `http://localhost:8080`，进入 Web 界面：
1. **使用引导** → 先看公益寻人（寻亲 / 防走失 / 官方追逃渠道）或场所场景（小铺 / 物业）的操作步骤与边界，再决定用途
2. **摄像头** → 添加摄像头（ONVIF 自动发现或填 RTSP 地址）
3. **比对库** → 新建库 → 上传已授权人员照片
4. **事件** → 调整相似度阈值，启用告警

详见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。告警通道（含"为什么不需要域名"）见 [docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md)。宠物识别见 [docs/PETS.md](docs/PETS.md)。

### 自动更新（默认开启）

镜像由 GitHub Actions 自动构建推送（推 `main` 更新 `latest`，打 `v*` 标签额外推语义化版本）。compose 内置 Watchtower，**默认每小时检查一次**，发现新版本会自动拉取并滚动重启 `api` / `worker` / `web`（不会动 `go2rtc`）。

自动更新靠 `.env` 里的 `COMPOSE_PROFILES=autoupdate` 启用（`.env.example` 已配好，按上面步骤 `cp .env.example .env` 即生效）。

```bash
# 关闭自动更新：把 .env 里的 COMPOSE_PROFILES 改成空，或
docker compose stop watchtower

# 手动更新
docker compose pull && docker compose up -d
```

当前运行的版本号显示在**界面左下角**，自动更新后刷新页面即可确认。

新版发布后，界面顶部会显示「发现新版本」提示条，点 **立即更新** 即可让 Watchtower 马上拉取并重启（更新期间服务短暂中断 1-3 分钟，完成后页面自动刷新）。点「稍后」本次会话不再提示，10 分钟后会再检查一次。

> Watchtower 直接替换容器，会丢掉部分 compose 元数据。如果以后手动执行 `docker compose` 报容器名冲突，先执行：
> `docker rm -f mutuallight-api mutuallight-worker mutual-light-web && docker compose up -d`

镜像地址：

| 仓库 | 后端 | 前端 |
|---|---|---|
| Docker Hub（国内推荐） | `<用户名>/opensight-backend` | `<用户名>/opensight-web` |
| GitHub Container Registry | `ghcr.io/leochena/opensight-backend` | `ghcr.io/leochena/opensight-web` |

默认地址是 ghcr.io；国内直连偏慢时，在 `.env` 里把 `BACKEND_IMAGE` / `WEB_IMAGE` 改成 Docker Hub 地址即可。仓库自带的 workflow 会同时推两个仓库（需在 GitHub 仓库 Settings → Secrets 里配 `DOCKERHUB_USERNAME` 与 `DOCKERHUB_TOKEN`；没配时自动跳过，不影响 ghcr 推送）。

---

## 合规声明（重要）

互照 是**工具**，不是**数据服务**。技术中立不等于使用合法，使用前请阅读 [docs/COMPLIANCE.md](docs/COMPLIANCE.md) 并自行评估：

1. **合法使用**：处理你有权处理的照片；在采集区域设置显著告知标识；仅作辅助提醒，人工复核，不作身份认定
2. **禁止用途**：未经同意采集他人人脸、秘密监控、人肉搜索、侵犯隐私、任何违法执法或安保用途
3. **区域法规**：中国《个人信息保护法》《人脸识别技术应用安全管理办法》、欧盟 GDPR、美国各州 BIPA 等均对生物识别信息有严格规定，请遵守所在司法辖区法律
4. **责任主体**：比对库的提供者与摄像头部署者是处理者，对数据来源与使用方式负全部责任；互照 开发者不承担因使用者不当使用产生的责任

项目默认开启"显著告知标识生成"与"审计日志"，建议你保持开启。

---

## 呼吁：一起做人人帮人人的公益接口

互照 只做**本地辅助识别**，也清楚它能力的边界 —— 没有数据，再好的工具也帮不上忙。我们**公开呼吁**更多个人、公益组织与机构，在合法合规的前提下提供可对接的数据接口，让寻亲与防走失多一条路：

- **寻亲公告接口**：救助管理机构、公益寻人组织依法公开发布的寻亲信息（经授权、可公开查询）
- **走失协查接口**：公安机关公开发布的协查通报 / 通缉令，仅公开字段，不含身份证号等敏感信息
- **官方渠道导航**：不方便开放接口也没关系，把权威发布页链接给我们，做导航同样是在帮人
- **其他公益数据**：任何你有权提供、明确授权用于寻人公益的合法数据源

**我们的承诺**：

1. 只接受**明确授权**的数据，绝不爬取、镜像、转售或二次分发
2. 只落地**必要的公开字段**，不存原图、不存身份证号等敏感信息；结果只做导航或人工复核提示
3. 由数据提供方作为处理者，互照 只做技术工具；接口条款与更新节奏以提供方为准
4. 提供方随时可要求下线接口，我们会立即移除

**联系方式**：在本仓库 [Issues](https://gitee.com/laochendeai/opensight/issues) 留言，说明数据来源、授权范围与接口形式即可；也欢迎直接提交 Pull Request。

> 你贡献的每一步，都是在帮某个人回家。

---

## 社区与交流

| 渠道 | 地址 |
|---|---|
| QQ 交流群 | **180096**（在 QQ 内搜索群号申请加入） |
| Telegram 交流群 | https://t.me/+eIzfrTPgQupkNjg1 |
| Gitee 仓库 | https://gitee.com/laochendeai/opensight |
| GitHub 仓库（主仓库） | https://github.com/leochena/opensight |

程序界面**左下角图标**与「使用引导」页都放了这些入口，点 QQ 图标会自动复制群号。遇到版本更新、部署问题，也欢迎在群里反馈。

---

## 技术栈

| 层 | 技术 |
|---|---|
| 流媒体 | go2rtc（ONVIF / RTSP / WebRTC / RTMP；bridge 网络 + nginx `/rtc/` 反代） |
| 后端 | Python 3.11 + FastAPI + SQLAlchemy + SQLite |
| 视觉 | InsightFace(ONNXRuntime) / OpenCV / NumPy |
| 前端 | React 18 + TypeScript + Vite |
| 部署 | Docker Compose |

---

## 许可证

MIT License —— 见 [LICENSE](LICENSE)。

注意：所依赖的第三方模型（如 InsightFace 的 buffalo_l 等）有各自的许可条款，部分仅限非商业研究使用。商用前请核对模型许可，或替换为可商用模型。详见 [docs/COMPLIANCE.md](docs/COMPLIANCE.md)。

---

## 致谢

架构灵感来自 [Frigate](https://github.com/blakeblackshear/frigate)（MIT）与 [go2rtc](https://github.com/AlexxIT/go2rtc)。互照 是独立实现，非其分支。

> 技术应当帮人回家，而不是把人变成数据。
