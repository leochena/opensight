# 互照 MutualLight · 项目交付说明

一个参考 Frigate 架构、纯本地 Docker 部署的开源人脸辅助识别项目，定位为**人人帮人人的公益个人项目**。

> 命名沿革：项目原名 OpenSight，后更名「互照」（MutualLight，取"互相照亮"之意），以明确公益互助定位。界面、文档、通知文案与容器名已全面改为互照；GitHub 仓库地址与内部技术标识符（环境变量 `OPENSIGHT_*`、数据库 `data/opensight.db`、镜像内路径 `/opt/opensight`）保留，确保既有链接与老用户升级兼容。

## 已交付内容

```
mutual-light/
├── README.md              项目主页：定位、特性、快速开始、合规声明
├── LICENSE                MIT 许可 + 模型/商标免责声明
├── docker-compose.yml     4 服务编排（go2rtc / worker / api / web）
├── .env.example           环境变量示例
├── .gitignore             隐私数据排除（data/ 等不入库）
├── config/
│   ├── config.yaml        识别阈值、摄像头、告警、视频配置
│   └── go2rtc.yaml        流媒体网关配置
├── backend/               FastAPI 后端 + 推理 worker
│   ├── app/main.py        全部 REST API 路由
│   ├── app/recognition.py 识别引擎抽象（人脸 mock/insightface/deepface + 宠物 pet-mock/pet-onnx）
│   ├── app/gallery.py     比对库：照片→本地特征向量
│   ├── app/worker.py      拉流、检测、比对、事件、环形帧缓冲
│   ├── app/recording.py   告警视频录制：环形帧缓冲 + 异步导出 MP4
│   ├── app/events.py      留存清理（通知已拆分到 notifiers/）
│   ├── app/notifiers/     多通道通知：Telegram/群机器人/本地桥接/Webhook/MQTT
│   ├── bake_models.py     构建期脚本：固化人脸/宠物模型进镜像
│   ├── test_e2e.py        端到端冒烟测试
│   ├── test_notifiers.py  通知分发单测
│   ├── test_pets.py       宠物识别/库类型/迁移单测
│   ├── test_recording.py  告警视频录制单测（裁剪/上限/MP4/异步回调）
│   ├── app/onvif.py       ONVIF 凭据地址组装（特殊字符转义）
│   ├── app/scan.py        局域网扫描：网段解析 + 并发 ONVIF/RTSP 探测
│   ├── test_onvif.py      ONVIF 地址组装 + RTSPS 归一化单测（13 项）
│   ├── test_scan.py       扫描引擎单测（12 项）
│   ├── test_go2rtc_sync.py go2rtc 流配置同步单测（3 项）
│   └── run_tests.py       统一测试入口（显式列模块，避免 discover 污染配置）
├── frontend/              React + TypeScript + Vite + Nginx
│   ├── src/App.tsx        实时预览/比对库/事件/合规 四个页面
│   ├── src/StreamPlayer.tsx go2rtc WebRTC 播放器（无公网 STUN）
│   └── nginx.conf         /api 与 /rtc 反代（含 WebSocket Upgrade）
├── docs/
│   ├── DEPLOYMENT.md      部署与真实识别启用
│   ├── CAMERAS.md         摄像头协议与品牌 RTSP 参考
│   ├── COMPLIANCE.md      全球合规边界（必读）
│   ├── NOTIFICATIONS.md   告警通道配置（域名/长连接的取舍）
│   ├── PETS.md            宠物识别使用与真实模型启用
│   └── ARCHITECTURE.md    架构与扩展
└── scripts/setup.sh       一键初始化脚本
```

## 实现的功能

- **纯本地**：所有推理在容器内完成，无外部 API；断网可用
- **摄像头接入**：ONVIF（带用户名/密码/端口，自动组装认证取流地址）/ RTSP / **RTSPS 自签证书（自动转 go2rtc `rtspx://`）** / WebRTC（go2rtc）/ USB
- **局域网扫描**：自动识别本机网段或手填 CIDR/IP 范围/通配符，并发探测 ONVIF+RTSP 设备，展示厂商型号并勾选批量添加；只读探测、不自动入库
- **用户自建比对库**：手动上传照片，本地提取特征向量，支持多库分组
- **识别引擎可插拔**：mock 仅作降级，默认真实识别（InsightFace / 宠物 ONNX）
- **真实识别开箱可用**：人脸 InsightFace buffalo_sc + 宠物 open-noodle ONNX（Apache-2.0），均本地实测通过；**模型在构建期固化进镜像，零下载、完全离线**，mock 仅作降级
- **宠物识别**：人脸/宠物双域隔离、各用独立阈值，宠物库记录物种，事件带主体类型；老库自动迁移不丢数据
- **事件系统**：相似度阈值、冷却期、快照、自动过期清理
- **告警视频片段**：命中时自动录制前后各 5 秒 MP4，事件页可播放/下载；环形帧缓冲 + 异步导出，不影响识别主循环；可配置时长与帧率
- **多通道告警**：Telegram Bot（无需域名/无需 long polling）、企微/钉钉/飞书群机器人、本地长连接桥接器（OpenClaw / QQ / 微信）、传统 Webhook、MQTT；可同时启用，单通道失败互不干扰，提供测试通知 API
- **使用引导页**：默认首页，分两组。① 公益寻人与官方渠道：寻亲辅助（民政部全国救助寻亲网 / 宝贝回家）、防走失（110 / 团圆系统 / 救助站）、网上追逃信息（公安部通缉令栏目 / 中国警察网 / 110）；② 场所适用场景：街边小铺 / 餐饮门店、物业服务中心，各含操作步骤、合规边界与一键跳转到建库 / 接摄像头 / 合规设置。只做导航与配置引导，不下载、不镜像、不展示任何人员照片
- **Web UI**：真正的 WebRTC 实时预览（浏览器原生解码 H.264，无公网 STUN）、比对库管理、事件复核（含视频播放/下载）、审计日志、一键清除数据
- **合规内建**：显著告知标识、结果定性为"候选提示"、审计、数据最小化
- **导入风险警示**：向比对库添加人员时强制显示来源与用途限制；姓名/备注含"通缉/在逃/逃犯"等字样自动升级为红色危险警示；须勾选确认方可导入，确认状态写进审计日志

## 设计上的关键取舍

1. **定位为通用辅助工具**，不绑定"逃犯识别"场景——比对库完全由用户导入，这在开源与全球分发上才站得住
2. **不内置任何数据**，不提供任何人物照片或名单
3. **结果定性为候选提示**，界面与通知均标注"仅供人工复核，非身份认定"
4. **责任边界清晰**：COMPLIANCE.md 明确禁止用途与各司法辖区法规，使用者自负合规责任
5. **默认真实模型 + 构建期固化**：开箱即用人脸/宠物真实识别，模型在镜像构建期下载固化，运行时零下载、断网可用；mock 保留作降级排障
6. **告警优先长连接/出站通道**：默认推荐 Telegram Bot、群机器人和本地桥接器，都不要求用户有域名；传统 Webhook 降级为高级选项，避免公益用户卡在穿透配置上
7. **Windows Docker Desktop 网络适配**：go2rtc / worker / api / web 全部走 bridge，容器间用服务名互访；nginx `/api` 代理到 `api:8000`、`/rtc` 反代到 `go2rtc:1984`（WebSocket Upgrade），ONVIF 组播发现受限改用单播网段扫描；Windows 下无需 WSL2
8. **实时预览隐私优先**：WebRTC 播放器 `iceServers` 为空，不走公网 STUN；视频轨经同源 `/rtc/` 从本机 go2rtc 到浏览器，H.264 由浏览器原生解码

## 验证状态

- 后端 Python 语法检查：通过（含 notifiers/ 全部模块）
- 前端 TypeScript + Vite 构建：通过（1573 模块，产物 185.44KB JS / 13.52KB CSS，含使用引导页两组共五类场景）
- 配置文件 YAML 格式：全部通过（config.yaml / go2rtc.yaml / docker-compose.yml）
- 配置加载与 mock 相似度逻辑：通过
- **真实模型实测**：人脸 buffalo_sc 检测到人脸并提 512 维特征；宠物 ONNX 提 512 维 L2 归一化向量、猫狗相似度区分明显（均已本机跑通）
- **Docker 镜像真实构建验证**：在 Docker Desktop 29.9.3 上完整构建成功，并在容器内验证两个模型已固化（宠物 89MB ONNX、人脸 buffalo_sc 两个 ONNX）且能零网络真实推理。构建中发现并修复 2 个此前未暴露的 bug：`python-onvif-zeep` 包名错误（正确为 `onvif-zeep`）、insightface 源码编译缺 `g++`（Dockerfile 补 build-essential）
- **通知适配器单测：12 项全部通过** —— 消息格式化与 HTML 转义、Telegram 出站 sendMessage 与密钥脱敏、三种群机器人消息体、cqhttp/OpenClaw 本地桥接、Webhook、多通道并发分发与单通道失败隔离、旧配置回退兼容
- **Telegram 个人化配置（新增 9 项单测，共 33 项）** —— `discover_chats()` 自动列出会话免手查 chat_id、`get_me()` 返回机器人身份用于界面给出可点击对话入口、Telegram 英文报错翻成中文（chat_id 填成机器人自己 / chat not found / token 失效 / 被拉黑），且任何报错都不泄露 token
- **测试隔离修复** —— `unittest discover` 从 `backend/` 起步会递归进 `app/` 包并提前导入 `app.config`，导致整个进程落到真实配置（insightface），使 `test_pets` 的 mock 引擎断言失败；已在各测试文件固定 `OPENSIGHT_CONFIG` 并新增 `backend/run_tests.py` 显式列模块，76 项单测全部通过
- **Telegram 通道真实打通** —— 机器人 `@huzhao213_bot`，自动获取到用户会话 `lao chen`（`7511690448`），`POST /api/notifications/test?channel=telegram` 返回 `{"telegram":"ok"}`，测试消息实际送达
- **宠物识别单测：7 项全部通过** —— 双引擎零依赖、按类型路由、向量空间隔离、宠物库/物种 API 往返、配置暴露双引擎、旧库自动补齐新列、**真实 ONNX 模型 embedding 集成测试**
- **告警视频录制单测：4 项全部通过** —— 环形缓冲时间裁剪、帧数硬上限、同步产出可解析 MP4、异步录制回调回填事件
- **ONVIF 地址组装单测：13 项全部通过** —— 凭据/端口组装、无凭据匿名、特殊字符 percent 编码与还原、地址内嵌端口不重复、完整 URL 透传、非法端口回退、非 ONVIF 类型原样保留、`rtsps://`/`rstps://` → `rtspx://` 归一化
- **go2rtc 流同步单测：3 项全部通过** —— 修复 `streams:` 键为 None 时 `setdefault` 返回 None 导致 `clear()` 崩溃的既有 bug；覆盖 streams 缺失/为 null/删除清理三种情况
- **ONVIF 端到端验证**：创建带特殊字符密码的 ONVIF 摄像头，API 正确返回组装后的 `onvif://...`，`config/go2rtc.yaml` 真实写入 `cam_1: onvif://...`，删除后自动清空；api 容器新增 go2rtc.yaml 挂载使同步生效
- **局域网扫描单测：14 项全部通过** —— CIDR/范围/通配符/单 IP/自动识别解析、超大网段与非法输入拒绝、ONVIF/RTSP/RTSPS 命中转源、并发扫描框架与超时控制（本地回环监听验证）
- **RTSPS 本地 TLS 端到端验证**：用 openssl 生成自签证书、起本地 TLS RTSP 服务模拟手机 IP 摄像头，扫描正确返回 `protocol=rtsps`、`Server: AndroidIPCamera`，源为 `rtspx://127.0.0.1:<port>/live`；`rtsps://` 与 `rstps://` 笔误均归一化。用户手机 `10.168.10.136` 实测可 ping 通但 `4444/8554/8000` TCP 全部超时，属路由器 AP 隔离，待用户关闭隔离或改用手机热点后做真机验证
- **API 端到端测试：全部通过** —— 建库/加人/摄像头增删改停/测试通知/事件/审计/清理/一键清除全链路 200；累计发现并修复 4 处 bug（Base.metadata.create_all、Settings.get、图片上传参数、前端 addPerson 用 form 传 name/note 与后端 query 参数不匹配）
- **视频接口端到端验证**：造测试事件 + MP4 后 `/api/events` 正确返回 `video_url`，`GET /api/videos/verify_demo.mp4` HTTP 200（17740 bytes）；验证数据已通过 `/api/privacy/purge-all` 清理，`/api/events` 恢复空、`data/videos/` 为空
- **Windows Docker Desktop 运行验证**：修复 worker 启动方式（`python -m app.worker`，否则相对导入失败）、worker 与 api 抢 8000 端口、api/worker/web 改 bridge 网络、nginx `/api` 代理指向服务名 `api:8000`；4 容器全部 Up，`/api/health` 返回 `engine: insightface`，`/api/config` 显示 `pet_engine: pet-onnx`
- **WebRTC 实时预览端到端验证**：go2rtc 由 host 改 bridge + 显式端口映射，worker 改 `http://go2rtc:1984`，nginx 新增 `/rtc/` 反代与 WebSocket Upgrade。发现并修复播放器信令协议错误：原代码用 `webrtc`+`data/sdp/candidate`，go2rtc 官方实际要求 `webrtc/offer` / `webrtc/answer` / `webrtc/candidate` 且字段为 `value`；修正并去掉公网 STUN 后，重启 go2rtc 使消费者归零，打开应用页面产生新消费者 `id=31`（`ws+udp`），`senders[].codec.codec_name=h264`，`bytes_send` 实测达 `1944230`，确认浏览器正在接收视频；随后 registry 网络恢复，完整重建 web/api/worker 镜像并用新镜像 recreate 容器：新镜像内 web 资源为 `index-D5IpTjQK.js`、api/worker 均含 `OPENSIGHT_LAN_SUBNET` 扫描代码，重建后再次打开页面产生消费者 `id=65`，`bytes_send` 从 `13616` 增至 `611013`
- **使用引导页合规核对**：官方入口逐项核实 —— 民政部全国救助寻亲网 `mca.gov.cn/lljz/`（深圳民政局官网链接佐证）、公安部官网 `mps.gov.cn` 公开通缉令栏目、中国警察网 `cpd.com.cn`、110 举报。结合既有调研确认三类平台均为网页查询型、无公众 API、禁止镜像传播，因此引导页只做外链导航，不落地任何照片或公告数据

## 启动方式

```bash
cd opensight
cp .env.example .env
docker compose up -d --build
# 访问 http://localhost:8080
```

详见 docs/DEPLOYMENT.md。

## 已知限制

- ONVIF 自动发现依赖 onvif-zeep，且部分设备需手动填地址
- 当前 worker 串行处理多摄像头，路数多时需横向扩展
- InsightFace 模型权重部分仅限非商业研究，商用前需核对许可或替换
- 告警视频由 worker 内存帧缓冲导出，仅覆盖命中前后各 5 秒，不是连续录像；worker 重启会丢失未落盘的缓冲帧
- 实时预览依赖浏览器 WebRTC 与 H.264 解码能力；Chrome / Edge 默认支持，Firefox 部分环境需确认 H.264 编解码器可用
- go2rtc 的 `onvif://` 源不支持 HTTPS ONVIF（如 Android IP Camera 的 `:8000`），这类设备请用 RTSPS 地址以 RTSP 类型添加
- 局域网扫描要求客户端之间 TCP 可达；路由器开启 AP 隔离时只能 ping 通但扫不到端口，需关闭隔离或改用手机热点
