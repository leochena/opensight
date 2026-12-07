import { useCallback, useEffect, useState } from 'react'
import { Camera as CameraIcon, Images, Bell, ShieldCheck, Activity, Plus, Trash2, Play, Square, RefreshCw, Search, AlertTriangle, PawPrint, UserRound, Video, X, Download, Compass, HeartHandshake, Users, Landmark, ExternalLink, Phone, Info, ArrowRight, Store, Building2, Network, Github, Settings, Send, MessageCircle, GitBranch, CheckCircle2 } from 'lucide-react'
import { api } from './api'
import StreamPlayer from './StreamPlayer'
import type { Camera, Config, Gallery, OnvifDevice, ScanDevice, SightEvent } from './types'

type Tab = 'guide' | 'dashboard' | 'galleries' | 'events' | 'settings' | 'privacy'

/** 社区与仓库入口（侧边栏图标 + 引导页都用这一份） */
const COMMUNITY = {
  qqGroup: '180096',
  telegram: 'https://t.me/+eIzfrTPgQupkNjg1',
  github: 'https://github.com/leochena/opensight',
  gitee: 'https://gitee.com/laochendeai/opensight',
}

/** 复制 QQ 群号（QQ 没有稳定的网页加群链接，复制群号最可靠） */
function useCopyQQ() {
  const [tip, setTip] = useState(false)
  const copy = useCallback(async () => {
    try { await navigator.clipboard.writeText(COMMUNITY.qqGroup) } catch { /* 非安全上下文时退化为仅提示 */ }
    setTip(true)
    setTimeout(() => setTip(false), 4000)
  }, [])
  return { tip, copy }
}


export default function App() {
  const [tab, setTab] = useState<Tab>('guide')
  const [config, setConfig] = useState<Config | null>(null)
  const [online, setOnline] = useState(false)
  const [version, setVersion] = useState('')
  const { tip: qqTip, copy: copyQQ } = useCopyQQ()

  useEffect(() => {
    api.config().then(setConfig).catch(() => {})
    api.version().then(r => setVersion(r.version || '')).catch(() => {})
    const t = setInterval(() => {
      api.health().then(() => setOnline(true)).catch(() => setOnline(false))
    }, 5000)
    api.health().then(() => setOnline(true)).catch(() => setOnline(false))
    return () => clearInterval(t)
  }, [])

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Activity size={22} /></div>
          <div>
            <div className="brand-name">互照 <span className="brand-en">MutualLight</span></div>
            <div className="brand-sub">人人帮人人的公益辅助识别</div>
          </div>
        </div>
        <nav>
          <NavItem active={tab === 'guide'} onClick={() => setTab('guide')} icon={<Compass size={18} />} label="使用引导" />
          <NavItem active={tab === 'dashboard'} onClick={() => setTab('dashboard')} icon={<CameraIcon size={18} />} label="实时预览" />
          <NavItem active={tab === 'galleries'} onClick={() => setTab('galleries')} icon={<Images size={18} />} label="比对库" />
          <NavItem active={tab === 'events'} onClick={() => setTab('events')} icon={<Bell size={18} />} label="事件记录" />
          <NavItem active={tab === 'settings'} onClick={() => setTab('settings')} icon={<Settings size={18} />} label="设置" />
          <NavItem active={tab === 'privacy'} onClick={() => setTab('privacy')} icon={<ShieldCheck size={18} />} label="合规与隐私" />
        </nav>
        <div className="sidebar-links">
          <button className="side-icon" onClick={copyQQ} title={`QQ 交流群：${COMMUNITY.qqGroup}（点击复制群号）`} aria-label="QQ 交流群">
            <MessageCircle size={16} />
          </button>
          <a className="side-icon" href={COMMUNITY.telegram} target="_blank" rel="noopener noreferrer" title="Telegram 交流群" aria-label="Telegram 交流群">
            <Send size={16} />
          </a>
          <a className="side-icon" href={COMMUNITY.github} target="_blank" rel="noopener noreferrer" title="GitHub 仓库" aria-label="GitHub 仓库">
            <Github size={16} />
          </a>
          <a className="side-icon" href={COMMUNITY.gitee} target="_blank" rel="noopener noreferrer" title="Gitee 仓库（国内镜像）" aria-label="Gitee 仓库">
            <GitBranch size={16} />
          </a>
        </div>
        {qqTip && <div className="side-tip">已复制群号 {COMMUNITY.qqGroup}，到 QQ 搜索加群</div>}
        <div className="sidebar-foot">
          <div className={`dot ${online ? 'on' : 'off'}`} />
          <span>{online ? '服务在线' : '服务离线'}</span>
          {config && <span className="engine-tag">{config.engine}</span>}
          {version && <span className="ver-tag" title="当前镜像版本（自动更新后这里会变）">{version}</span>}
        </div>
      </aside>

      <main className="main">
        <div className="notice-banner">
          <AlertTriangle size={16} />
          <span>{config?.notice_text || 'AI 辅助识别区域 · 结果仅供人工复核，不作为身份认定'}</span>
        </div>
        <UpdateBanner onUpdated={setVersion} />
        {tab === 'guide' && <Guide onEnter={() => setTab('dashboard')} onNavigate={setTab} />}
        {tab === 'dashboard' && <Dashboard />}
        {tab === 'galleries' && <Galleries />}
        {tab === 'events' && <Events />}
        {tab === 'settings' && <SettingsPage />}
        {tab === 'privacy' && <Privacy />}
      </main>
    </div>
  )
}

function NavItem({ active, onClick, icon, label }: any) {
  return <button className={`nav-item ${active ? 'active' : ''}`} onClick={onClick}>{icon}<span>{label}</span></button>
}

/* ---------------- 新版本提示 + 一键更新 ---------------- */
type VersionCheck = {
  current: string; build: string; latest: string; tag: string
  update_available: boolean; error: string
}

function UpdateBanner({ onUpdated }: { onUpdated: (v: string) => void }) {
  const [check, setCheck] = useState<VersionCheck | null>(null)
  const [dismissed, setDismissed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [done, setDone] = useState('')

  useEffect(() => {
    const load = () => { api.versionCheck().then(setCheck).catch(() => {}) }
    load()
    const t = setInterval(load, 10 * 60 * 1000)
    return () => clearInterval(t)
  }, [])

  const doUpdate = async () => {
    if (!window.confirm('更新期间服务会短暂中断（约 1-3 分钟）。确定现在更新吗？')) return
    setBusy(true); setMsg('正在通知更新服务…'); setDone('')
    try {
      const before = (await api.version()).version
      const r = await api.triggerUpdate()
      setMsg(r.message || '已触发更新，等待容器重启…')
      // 更新期间 API 可能短暂不可用，忽略单次失败；最多等 5 分钟
      for (let i = 0; i < 60; i++) {
        await new Promise(res => setTimeout(res, 5000))
        try {
          const v = await api.version()
          if (v.version && v.version !== before) {
            setDone(`已更新到 ${v.version}`)
            setMsg('')
            onUpdated(v.version)
            setTimeout(() => window.location.reload(), 2500)
            return
          }
        } catch { /* 容器重启中，继续等 */ }
      }
      setMsg('更新已触发，但还没检测到版本变化。请稍后刷新页面确认。')
    } catch (e: any) {
      setMsg(e?.message || '触发更新失败')
    } finally {
      setBusy(false)
    }
  }

  if (done) return <div className="update-banner done"><CheckCircle2 size={16} /><span>{done}，页面即将自动刷新。</span></div>
  if (!check?.update_available || dismissed) return null

  return (
    <div className="update-banner">
      <Download size={16} />
      <span>
        发现新版本 {check.tag && <strong>{check.tag}</strong>}
        {check.latest && <code>{check.latest}</code>} · 当前 {check.current}
      </span>
      <button className="btn primary sm" onClick={doUpdate} disabled={busy}>{busy ? '更新中…' : '立即更新'}</button>
      <button className="btn sm" onClick={() => setDismissed(true)} disabled={busy}>稍后</button>
      {msg && <small>{msg}</small>}
    </div>
  )
}

/* ---------------- 使用引导 ---------------- */
const GUIDE_ICONS: Record<string, any> = {
  family: HeartHandshake,
  missing: Users,
  wanted: Landmark,
}

const GUIDE_ITEMS = [
  {
    key: 'family',
    title: '寻亲辅助',
    subtitle: '流浪受助人员 / 失散家人寻亲',
    tone: 'green',
    intro: '通过民政部门与公益组织运营的官方平台发布、查询寻亲信息；这些平台免费提供网页查询，不向公众开放数据接口。',
    steps: [
      '发现疑似走失或流浪人员，先拨打 110 或联系当地救助管理站，由警方 / 救助机构依法登记、采集信息。',
      '在「全国救助寻亲网」按地区、体貌特征查询寻亲公告；平台提供站内人脸比对，可上传走失亲人照片，仅在官方站内使用。',
      '在「宝贝回家」等公益寻人平台登记寻亲信息，志愿者会协助核实与扩散。',
      '发现疑似线索时，直接联系发布公告的救助管理机构或警方确认，不要自行带走、控制或处置相关人员。',
    ],
    links: [
      { label: '全国救助寻亲网（民政部）', url: 'https://www.mca.gov.cn/lljz/', desc: '流浪乞讨受助人员寻亲公告与站内人脸比对' },
      { label: '宝贝回家寻子网', url: 'https://www.baobeihuijia.com/', desc: '公益寻人平台，志愿者协助核实扩散' },
      { label: '民政部官网', url: 'https://www.mca.gov.cn/', desc: '救助管理政策与地方救助站信息' },
    ],
    note: '寻亲公告由各地救助管理机构发布。官方平台禁止未经书面同意复制、修改、传播公告内容；本页只做链接导航，不落地任何照片或公告数据。',
  },
  {
    key: 'missing',
    title: '防走失',
    subtitle: '老人 / 儿童 / 认知障碍人士',
    tone: 'amber',
    intro: '走失报案不需要等待 24 小时。发现人员失踪应立即报警，儿童失踪可同时借助公安部「团圆」系统的紧急推送机制。',
    steps: [
      '立即拨打 110 报案，提供走失时间、地点、体貌特征、随身物品及近期清晰正面照。',
      '联系当地派出所、救助站、物业与亲属，分头在走失地点周边查找；监控录像请由警方依法调取。',
      '日常预防：给老人儿童准备联系卡或定位设备，约定走散集合点，为认知障碍人士佩戴防走失标识。',
      '如家中有已授权人员，可在本项目建立「家人」比对库用于看护场景的辅助提醒；命中仅为提示，必须人工确认，不得用于秘密监控或限制他人自由。',
    ],
    links: [
      { label: '报警举报电话 110', url: 'tel:110', desc: '失踪、走失与违法线索请第一时间报警' },
      { label: '公安部官网（团圆系统相关发布）', url: 'https://www.mps.gov.cn/', desc: '儿童失踪信息紧急发布平台由公安部推出' },
      { label: '全国救助寻亲网', url: 'https://www.mca.gov.cn/lljz/', desc: '走失人员可能进入救助管理站时可查询' },
    ],
    note: '「团圆」系统按失踪事件向周边人群推送，不提供历史查询库。不要相信任何声称能查「全国失踪儿童数据库」的商业服务。',
  },
  {
    key: 'wanted',
    title: '网上追逃信息（官方渠道）',
    subtitle: '仅查看公安机关公开发布的通缉令',
    tone: 'red',
    intro: '完整在逃人员信息系统属于公安内网数据，不向社会开放。公众可查阅的只有公安机关依法公开发布的通缉令与悬赏通告。',
    steps: [
      '通过公安部官网「通缉令 / 警务公开」栏目、公安部官方微信，以及地方公安机关官网与官方新媒体查看公开通缉信息。',
      '公开通缉令的目的是发动群众「提供线索」，不等于授权任何第三方建立人脸比对库或开展追逃。',
      '发现疑似线索，直接拨打 110 向公安机关举报，由警方依法核实处置；不要自行辨认、跟踪或控制他人。',
      '不要从非官方渠道获取、传播所谓「完整网逃名单」。这类来源多为抓取转售，含身份证号等敏感个人信息，二次传播风险极高。',
    ],
    links: [
      { label: '公安部官网（通缉令栏目）', url: 'https://www.mps.gov.cn/', desc: 'A / B 级通缉令与重大案件公开通缉信息' },
      { label: '中国警察网', url: 'https://www.cpd.com.cn/', desc: '公安系统官方新闻与通缉信息发布' },
      { label: '报警举报电话 110', url: 'tel:110', desc: '发现违法犯罪线索请直接向公安机关举报' },
    ],
    note: '本项目不提供、不展示、不上传任何网上追逃人员照片，也不提供所谓「官方追逃 API」或数据镜像。刑事侦查权属公安机关，本工具仅用于已授权人员的本地辅助识别。',
  },
]

const PET_ICONS: Record<string, any> = {
  lostpet: PawPrint,
  petcare: Search,
}

const PET_ITEMS = [
  {
    key: 'lostpet',
    title: '寻宠辅助（走失找回）',
    subtitle: '猫 / 狗走失 · 社区协查 · 摄像头辅助提醒',
    tone: 'teal',
    intro: '宠物走失没有"官方数据库"可查，关键在于"尽快在周边扩散 + 让摄像头帮你盯着"。本项目能做的部分是后者：把宠物照片建成库，出现在画面里时提醒你去看一眼。',
    steps: [
      '先在走失点周边细致搜一遍：多数猫狗会躲在附近车底、楼道、灌木丛、杂物间，带上它熟悉的食物、玩具或垫子气味，夜间用手电照眼睛反光更容易发现。',
      '立刻在本地渠道扩散：小区业主群 / 物业、周边宠物医院与宠物店、当地流浪动物救助站与领养平台、同城信息平台。写清丢失时间地点、清晰照片、特征（毛色/体型/是否绝育/有无项圈）与联系方式。',
      '在「比对库」新建「宠物」库上传照片（可记物种 / 品种），再到「实时预览」接入小区门口、单元门、店铺门口的摄像头；命中只是提示，必须人工到场确认。',
      '请物业、保洁、保安留意；涉及犬只管理、捕捉或无害化处理时，联系当地城管 / 农业农村等主管部门咨询，各地规定不同，不要自行处置。',
    ],
    links: [
      { label: '去建宠物库', tab: 'galleries' as Tab, desc: '上传你家宠物的清晰照片，可记物种与品种' },
      { label: '去接门口摄像头', tab: 'dashboard' as Tab, desc: 'USB / RTSP / ONVIF / 局域网扫描均可' },
      { label: '配置走失提醒', tab: 'settings' as Tab, desc: 'Telegram 等通道，不需要公网域名' },
    ],
    note: '识别结果仅为"画面里出现了相似的它"，不是身份认定。切勿据此捕捉、驱赶或伤害动物，也不要用来跟踪他人宠物。发布寻宠信息时不要写出自家门牌号，警惕预付费的"寻宠侦探"骗局。',
  },
  {
    key: 'petcare',
    title: '宠物日常看护与出入提醒',
    subtitle: '自家猫狗 · 寄养 / 宠物店登记 · 围栏与门口',
    tone: 'orange',
    intro: '不丢也可能用得上：想知道它什么时候溜出门、谁把它放出去的、寄养期间有没有跑出围栏，都可以靠宠物库 + 摄像头提醒。',
    steps: [
      '建库时把猫狗分开（不同库），同一只宠物多角度各传几张（正脸、侧面、不同光线下），识别会更稳。',
      '把摄像头对准门口、围栏缺口、猫砂盆 / 狗窝周边等关键位置；一路摄像头可以同时识别人和宠物，互不混比。',
      '命中后到「事件记录」查看快照与前后各 5 秒的告警视频片段，方便回看它是怎么出去的；需要即时提醒就在「设置」里配好告警通道。',
      '寄养 / 宠物店场景：只登记主人同意的宠物，店内张贴告知；不要把识别结果当作品种纯度鉴定或健康判断依据。',
    ],
    links: [
      { label: '去建宠物库', tab: 'galleries' as Tab, desc: '猫狗分开建库，同一只多传几张' },
      { label: '查看事件与告警视频', tab: 'events' as Tab, desc: '命中自动存快照与前后 5 秒 MP4' },
      { label: '配置告警通道', tab: 'settings' as Tab, desc: 'Telegram / 企微 / 钉钉 / 飞书 / Webhook / MQTT' },
    ],
    note: '不要把宠物识别用于监控邻居或他人宠物，也不要把事件记录公开传播。宠物特征向量与照片都只存在你本机，可在「合规与隐私」一键清除。',
  },
]

const SCENE_ICONS: Record<string, any> = {
  shop: Store,
  property: Building2,
}

const SCENE_ITEMS = [
  {
    key: 'shop',
    title: '街边小铺 / 餐饮门店',
    subtitle: '熟客迎宾 · 员工提醒 · 店铺安防',
    tone: 'blue',
    intro: '小场所最常见的用法是「认识的人来了提醒一下」。只对已告知并取得同意的员工、熟客建库，结果仅作人工复核提示。',
    steps: [
      '在店门、收银台等采集区域张贴显著告知牌（如「AI 辅助识别 · 人工复核」），先告知再采集。',
      '「比对库」→ 新建「员工」或「熟客」人脸库，只导入本人同意提供的照片；宠物店可另建宠物库。',
      '「实时预览」添加店铺摄像头（USB 摄像头或 RTSP 均可），命中后到「事件记录」由店员人工确认。',
      '只作迎宾或管理提醒：不据此拒绝服务、不按人脸差别定价、不追踪顾客离店后的去向。',
    ],
    links: [
      { label: '去建熟客 / 员工库', tab: 'galleries' as Tab, desc: '只导入已取得同意的照片' },
      { label: '去添加店铺摄像头', tab: 'dashboard' as Tab, desc: 'USB / RTSP / ONVIF 均可接入' },
      { label: '配置告警通道', tab: 'settings' as Tab, desc: '命中后推到 Telegram / 企微 / 钉钉等，不需要域名' },
      { label: '查看合规告知要求', tab: 'privacy' as Tab, desc: '显著标识、审计日志、数据清除' },
    ],
    note: '不要在顾客不知情时采集人脸；不要把识别结果当作身份认定或纠纷证据。建议设置较短留存期，定期清理过期事件。',
  },
  {
    key: 'property',
    title: '物业服务中心',
    subtitle: '小区出入口 · 已登记住户与访客辅助提醒',
    tone: 'purple',
    intro: '物业场景适合对已登记的住户、物业员工与常来访客做辅助提醒，也可与「防走失」用途配合；必须由值班人员人工核实。',
    steps: [
      '在出入口、前台等采集区域张贴显著告知，写明用途、留存期与联系方式。',
      '建立「住户 / 业主」「物业员工」库，照片须经本人同意；临时访客登记要明确告知，不长期留存。',
      '摄像头接入后，命中到「事件记录」由值班人员人工核实，不自动放行或拦阻任何人。',
      '老人儿童走失可结合「防走失」用途，命中先联系家属或报警，由警方依法处置，不自行限制他人行动。',
    ],
    links: [
      { label: '去建住户 / 员工库', tab: 'galleries' as Tab, desc: '经授权后再导入照片' },
      { label: '去添加出入口摄像头', tab: 'dashboard' as Tab, desc: '支持局域网扫描批量添加' },
      { label: '配置告警通道', tab: 'settings' as Tab, desc: '命中推给值班人员，不需要公网域名' },
      { label: '查看审计与数据清除', tab: 'privacy' as Tab, desc: '操作留痕，可一键清除本地数据' },
    ],
    note: '公共区域安装人脸采集设备须为维护公共安全所必需并设显著标识；人脸信息原则上存于设备内、不得联网外传。不得用于追踪业主行踪或作为纠纷证据。',
  },
]

function Guide({ onEnter, onNavigate }: { onEnter: () => void; onNavigate: (t: Tab) => void }) {
  const { tip: qqTip, copy: copyQQ } = useCopyQQ()
  const renderCard = (item: any, Icon: any) => (
    <div className={`guide-card ${item.tone}`} key={item.key}>
      <div className="guide-card-head">
        <div className="guide-icon"><Icon size={22} /></div>
        <div>
          <h2>{item.title}</h2>
          <p className="muted small">{item.subtitle}</p>
        </div>
      </div>
      <p className="guide-intro">{item.intro}</p>
      <div className="guide-label">怎么做</div>
      <ol className="guide-steps">{item.steps.map((s: string, i: number) => <li key={i}>{s}</li>)}</ol>
      <div className="guide-label">{item.linkTitle || '官方入口'}</div>
      <div className="guide-links">
        {item.links.map((l: any) => l.tab ? (
          <button className="guide-link" key={l.label} onClick={() => onNavigate(l.tab)}>
            <span>
              <strong>{l.label}</strong>
              <small className="muted">{l.desc}</small>
            </span>
            <ArrowRight size={14} />
          </button>
        ) : (
          <a className="guide-link" key={l.label} href={l.url}
            {...(l.url.startsWith('http') ? { target: '_blank', rel: 'noopener noreferrer' } : {})}>
            <span>
              <strong>{l.label}</strong>
              <small className="muted">{l.desc}</small>
            </span>
            {l.url.startsWith('http') ? <ExternalLink size={14} /> : <Phone size={14} />}
          </a>
        ))}
      </div>
      <div className="guide-note"><Info size={14} /><span>{item.note}</span></div>
    </div>
  )

  return (
    <section>
      <div className="page-head">
        <div>
          <h1>使用引导</h1>
          <p className="muted">本地辅助识别工具。寻人 / 走失 / 追逃请走官方渠道；寻宠与宠物看护按下方步骤配置；小铺与物业按场景配置。</p>
        </div>
        <button className="btn primary" onClick={onEnter}>进入控制台 <ArrowRight size={16} /></button>
      </div>

      <div className="guide-hero">
        <Compass size={26} />
        <div>
          <strong>先确认用途，再导入照片</strong>
          <p>只对本人或已取得授权的人员、你自己或有权处理的宠物照片建库。识别结果仅供人工复核，不作为身份认定或执法依据；发现违法犯罪线索请直接拨打 110。</p>
        </div>
      </div>

      <div className="guide-section">
        <h2 className="guide-section-title"><span className="guide-section-num">01</span>公益寻人与官方渠道</h2>
        <p className="muted small guide-section-desc">涉及寻人、走失与追逃时，请优先使用下列官方渠道；本页只做导航，不落地人员数据。</p>
        <div className="guide-grid">
          {GUIDE_ITEMS.map(item => renderCard(item, GUIDE_ICONS[item.key]))}
        </div>
      </div>

      <div className="guide-section">
        <h2 className="guide-section-title"><span className="guide-section-num">02</span>寻宠与宠物看护</h2>
        <p className="muted small guide-section-desc">宠物没有官方数据库可查，靠"周边扩散 + 摄像头提醒"。点击卡片内入口可直接去建宠物库、接摄像头、配提醒。</p>
        <div className="guide-grid">
          {PET_ITEMS.map(item => renderCard(item, PET_ICONS[item.key]))}
        </div>
      </div>

      <div className="guide-section">
        <h2 className="guide-section-title"><span className="guide-section-num">03</span>场所适用场景</h2>
        <p className="muted small guide-section-desc">街边小铺、物业中心等自有场所的本地辅助提醒。点击卡片内入口可直接跳转配置。</p>
        <div className="guide-grid">
          {SCENE_ITEMS.map(item => renderCard(item, SCENE_ICONS[item.key]))}
        </div>
      </div>

      <div className="guide-call">
        <div className="guide-call-head">
          <div className="guide-icon"><Network size={22} /></div>
          <div>
            <h2>呼吁：一起做人人帮人人的公益接口</h2>
            <p className="muted small">你贡献一份照片，别人多一分希望；别人开放一个合法接口，你也多一分找到的可能。</p>
          </div>
        </div>
        <p className="guide-intro">互照只做本地辅助识别，没有数据，再好的工具也帮不上忙。我们公开呼吁更多个人、公益组织与机构，在合法合规前提下提供可对接的数据接口，让寻亲与防走失多一条路。</p>
        <div className="guide-call-grid">
          <div className="guide-call-col">
            <div className="guide-label">我们期待的接口</div>
            <ul className="guide-call-list">
              <li><strong>寻亲公告</strong> — 救助机构 / 公益组织依法公开、经授权的信息</li>
              <li><strong>走失协查</strong> — 公安机关公开通报，仅公开字段，不含身份证号</li>
              <li><strong>官方渠道导航</strong> — 不方便开放接口，给权威发布页链接也是帮人</li>
              <li><strong>其他公益数据</strong> — 任何你有权提供并授权用于寻人的合法来源</li>
            </ul>
          </div>
          <div className="guide-call-col">
            <div className="guide-label">我们的承诺</div>
            <ul className="guide-call-list">
              <li>只接受<strong>明确授权</strong>的数据，绝不爬取、镜像、转售</li>
              <li>只落地必要公开字段，不存原图与身份证号等敏感信息</li>
              <li>由提供方作为处理者，互照只做技术工具</li>
              <li>提供方随时可要求下线，我们会立即移除</li>
            </ul>
          </div>
        </div>
        <div className="guide-call-actions">
          <a className="btn primary" href="https://github.com/leochena/opensight/issues" target="_blank" rel="noopener noreferrer"><Github size={16} />在 GitHub Issues 联系</a>
          <a className="btn" href="https://github.com/leochena/opensight/discussions" target="_blank" rel="noopener noreferrer"><ExternalLink size={16} />参与 Discussions</a>
          <span className="muted small">说明数据来源、授权范围与接口形式即可，也欢迎直接贡献 PR</span>
        </div>
      </div>

      <div className="guide-community">
        <div className="guide-community-head">
          <div className="guide-icon"><Users size={22} /></div>
          <div>
            <h2>加入交流群</h2>
            <p className="muted small">装不上、不会配、想贡献数据接口，或者只是想认识同样在做公益的人，都欢迎进来。</p>
          </div>
        </div>
        <div className="guide-community-actions">
          <a className="btn" href={COMMUNITY.telegram} target="_blank" rel="noopener noreferrer"><Send size={16} />Telegram 交流群</a>
          <button className="btn" onClick={copyQQ}><MessageCircle size={16} />QQ 群 {COMMUNITY.qqGroup}（点击复制群号）</button>
          <a className="btn" href={COMMUNITY.github} target="_blank" rel="noopener noreferrer"><Github size={16} />GitHub 仓库</a>
          <a className="btn" href={COMMUNITY.gitee} target="_blank" rel="noopener noreferrer"><GitBranch size={16} />Gitee 仓库</a>
        </div>
        {qqTip && <div className="ok-msg">已复制群号 {COMMUNITY.qqGroup}，打开 QQ 搜索群号即可申请加入。</div>}
      </div>

      <div className="guide-disclaimer">
        <AlertTriangle size={16} />
        <span>官方渠道部分仅做导航，不存储、不镜像、不传播任何寻亲或追逃照片数据；场所场景只提供配置引导。项目定位为本地辅助识别工具，不内置任何人员名单，结果仅供人工复核。</span>
      </div>
    </section>
  )
}

/* ---------------- 实时预览 / 摄像头 ---------------- */
function Dashboard() {
  const [cameras, setCameras] = useState<Camera[]>([])
  const [showAdd, setShowAdd] = useState(false)
  const [name, setName] = useState('')
  const [source, setSource] = useState('')
  const [kind, setKind] = useState('rtsp')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [onvifPort, setOnvifPort] = useState('80')
  const [devices, setDevices] = useState<OnvifDevice[]>([])
  const [discovering, setDiscovering] = useState(false)
  const [discoverMsg, setDiscoverMsg] = useState('')
  const [err, setErr] = useState('')

  // 局域网扫描状态
  const [showScan, setShowScan] = useState(false)
  const [scanTarget, setScanTarget] = useState('')
  const [scanUser, setScanUser] = useState('')
  const [scanPass, setScanPass] = useState('')
  const [scanProtocols, setScanProtocols] = useState<string[]>(['onvif', 'rtsp'])
  const [scanning, setScanning] = useState(false)
  const [scanResult, setScanResult] = useState<ScanDevice[]>([])
  const [scanInfo, setScanInfo] = useState('')
  const [selected, setSelected] = useState<Record<number, boolean>>({})

  const isOnvif = kind === 'onvif'

  // 打开扫描面板时预填自动识别的网段
  useEffect(() => {
    if (showScan && !scanTarget) {
      api.scanSubnet().then(r => setScanTarget(r.subnet)).catch(() => {})
    }
  }, [showScan, scanTarget])

  const load = useCallback(() => api.cameras().then(setCameras).catch(e => setErr(e.message)), [])
  useEffect(() => { load(); const t = setInterval(load, 10000); return () => clearInterval(t) }, [load])

  const add = async () => {
    if (!name || !source) return
    try {
      await api.createCamera({
        name, source, kind,
        ...(isOnvif ? { username, password, onvif_port: parseInt(onvifPort) || 80 } : {}),
      })
      setName(''); setSource(''); setUsername(''); setPassword(''); setDevices([]); setShowAdd(false); load()
    }
    catch (e: any) { setErr(e.message) }
  }

  const discover = async () => {
    setDiscovering(true); setDiscoverMsg(''); setErr(''); setDevices([])
    try {
      const found = await api.discoverOnvif(username, password, parseInt(onvifPort) || 80)
      setDevices(found)
      setDiscoverMsg(found.length ? `发现 ${found.length} 台设备，点选即可填入地址` : '未发现设备，请确认摄像头与主机同网段、ONVIF 已开启，或直接用 RTSP 地址添加')
    } catch (e: any) {
      setErr('发现失败：' + e.message)
    } finally { setDiscovering(false) }
  }

  const pickDevice = (d: OnvifDevice) => {
    setSource(d.address)
    setOnvifPort(String(d.port || 80))
    if (!name) setName([d.manufacturer, d.model].filter(Boolean).join(' ') || 'ONVIF 摄像头')
  }

  const runScan = async () => {
    setScanning(true); setErr(''); setScanInfo(''); setScanResult([]); setSelected({})
    try {
      const r = await api.scanCameras({
        target: scanTarget, username: scanUser, password: scanPass,
        protocols: scanProtocols, timeout: 1.0, concurrency: 64,
      })
      setScanResult(r.devices)
      const picked: Record<number, boolean> = {}
      r.devices.forEach((_, i) => { picked[i] = true })
      setSelected(picked)
      setScanInfo(`已扫描 ${r.scanned} 个地址，耗时 ${r.elapsed}s，发现 ${r.devices.length} 台设备`)
    } catch (e: any) {
      setErr('扫描失败：' + e.message)
    } finally { setScanning(false) }
  }

  const toggleProtocol = (p: string) => {
    setScanProtocols(prev => prev.includes(p) ? prev.filter(x => x !== p) : [...prev, p])
  }

  const bulkAdd = async () => {
    const picked = scanResult.filter((_, i) => selected[i])
    if (!picked.length) { setErr('请先勾选要添加的设备'); return }
    try {
      const created = await api.bulkAddCameras({
        cameras: picked.map(d => ({
          name: d.name, source: d.source, kind: d.protocol,
          username: scanUser, password: scanPass,
          onvif_port: d.port,
        })),
      })
      setScanInfo(`已添加 ${created.length} 台摄像头`)
      setShowScan(false); setScanResult([]); load()
    } catch (e: any) {
      setErr('批量添加失败：' + e.message)
    }
  }

  return (
    <section>
      <div className="page-head">
        <div><h1>实时预览</h1><p className="muted">摄像头画面在本地处理，不会上传到任何云端</p></div>
        <div className="page-head-actions">
          <button className="btn" onClick={() => { setShowScan(!showScan); if (showAdd) setShowAdd(false) }}>
            <Search size={16} />扫描摄像头
          </button>
          <button className="btn primary" onClick={() => { setShowAdd(!showAdd); if (showScan) setShowScan(false) }}>
            <Plus size={16} />添加摄像头
          </button>
        </div>
      </div>

      {showScan && (
        <div className="card form-card scan-card">
          <h3>扫描局域网摄像头</h3>
          <p className="muted onvif-hint">自动扫描同一网段的 ONVIF / RTSP 设备，勾选后一键批量添加。仅探测本地网络，不访问公网。</p>
          <label>扫描目标
            <input value={scanTarget} onChange={e => setScanTarget(e.target.value)}
              placeholder="192.168.1.0/24，或 192.168.1.1-192.168.1.50，或单个 IP" />
          </label>
          <div className="form-row">
            <label>用户名<input value={scanUser} onChange={e => setScanUser(e.target.value)} placeholder="通常为 admin（可留空）" autoComplete="off" /></label>
            <label>密码<input type="password" value={scanPass} onChange={e => setScanPass(e.target.value)} placeholder="设备密码（可留空）" autoComplete="new-password" /></label>
          </div>
          <div className="scan-protocols">
            <span className="muted">协议：</span>
            <label className="chk"><input type="checkbox" checked={scanProtocols.includes('onvif')} onChange={() => toggleProtocol('onvif')} /> ONVIF</label>
            <label className="chk"><input type="checkbox" checked={scanProtocols.includes('rtsp')} onChange={() => toggleProtocol('rtsp')} /> RTSP</label>
          </div>
          <button className="btn onvif-discover" onClick={runScan} disabled={scanning || !scanProtocols.length}>
            <Search size={14} />{scanning ? '扫描中…' : '开始扫描'}
          </button>
          {scanInfo && <p className="muted onvif-hint">{scanInfo}</p>}
          {scanResult.length > 0 && (
            <>
              <div className="scan-device-list">
                {scanResult.map((d, i) => (
                  <label className="scan-device" key={`${d.address}-${d.protocol}-${d.port}`}>
                    <input type="checkbox" checked={!!selected[i]} onChange={() => setSelected(prev => ({ ...prev, [i]: !prev[i] }))} />
                    <span className="scan-device-body">
                      <strong>{d.name}</strong>
                      <span className="muted">{d.protocol.toUpperCase()} · {d.address}:{d.port}{d.needs_auth ? ' · 需认证' : ''}</span>
                      <code>{d.source}</code>
                    </span>
                  </label>
                ))}
              </div>
              <div className="form-actions">
                <button className="btn" onClick={() => setShowScan(false)}>取消</button>
                <button className="btn primary" onClick={bulkAdd}><Plus size={14} />添加选中设备</button>
              </div>
            </>
          )}
        </div>
      )}

      {showAdd && (
        <div className="card form-card">
          <h3>添加摄像头</h3>
          <div className="form-row">
            <label>名称<input value={name} onChange={e => setName(e.target.value)} placeholder="例如：前门" /></label>
            <label>协议
              <select value={kind} onChange={e => setKind(e.target.value)}>
                <option value="rtsp">RTSP</option>
                <option value="onvif">ONVIF</option>
                <option value="usb">USB 摄像头</option>
              </select>
            </label>
          </div>
          <label>地址 / 流
            <input
              value={source}
              onChange={e => setSource(e.target.value)}
              placeholder={isOnvif ? '摄像头 IP，例如 192.168.1.64（可在下方发现）' : 'rtsp://user:pass@192.168.1.64:554/stream1 或 USB 序号 0'}
            />
          </label>

          {isOnvif && (
            <>
              <div className="form-row">
                <label>用户名<input value={username} onChange={e => setUsername(e.target.value)} placeholder="通常为 admin" autoComplete="off" /></label>
                <label>密码<input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="摄像头 ONVIF 密码" autoComplete="new-password" /></label>
                <label>端口<input value={onvifPort} onChange={e => setOnvifPort(e.target.value)} placeholder="80" inputMode="numeric" /></label>
              </div>
              <p className="muted onvif-hint">ONVIF 凭据仅保存在本地，用于自动生成取流地址。多数设备账号为 admin，密码是设备后台/标签上的 ONVIF 密码（可能不同于 App 登录密码）。</p>
              <button className="btn onvif-discover" onClick={discover} disabled={discovering}>
                <Search size={14} />{discovering ? '发现中（最多约 1 分钟）…' : '发现局域网 ONVIF 设备'}
              </button>
              {discoverMsg && <p className="muted onvif-hint">{discoverMsg}</p>}
              {devices.length > 0 && (
                <div className="onvif-devices">
                  {devices.map((d, i) => (
                    <button className="onvif-device" key={`${d.address}-${i}`} onClick={() => pickDevice(d)}>
                      <strong>{[d.manufacturer, d.model].filter(Boolean).join(' ') || d.address}</strong>
                      <span>{d.address}:{d.port}</span>
                    </button>
                  ))}
                </div>
              )}
            </>
          )}

          <div className="form-actions"><button className="btn" onClick={() => setShowAdd(false)}>取消</button><button className="btn primary" onClick={add}>保存</button></div>
        </div>
      )}

      {err && <div className="error">{err}</div>}

      {cameras.length === 0 ? (
        <div className="empty">
          <CameraIcon size={40} />
          <h3>还没有摄像头</h3>
          <p className="muted">添加一个 RTSP / ONVIF 摄像头，或点击上方按钮开始。</p>
        </div>
      ) : (
        <div className="cam-grid">
          {cameras.map(c => (
            <div className="cam-card" key={c.id}>
              <div className="cam-head">
                <span className={`status ${c.enabled ? 'on' : 'off'}`}>{c.enabled ? '运行中' : '已暂停'}</span>
                <strong>{c.name}</strong>
              </div>
              <div className="cam-preview">
                {c.enabled ? (
                  <StreamPlayer stream={`cam_${c.id}`} enabled={true} />
                ) : (
                  <div className="cam-placeholder">
                    <Play size={28} />
                    <span>摄像头已暂停</span>
                    <code>{c.source}</code>
                  </div>
                )}
              </div>
              <div className="cam-foot">
                <button className="btn sm" onClick={() => api.toggleCamera(c.id).then(load)}>
                  {c.enabled ? <><Square size={14} />暂停</> : <><Play size={14} />启动</>}
                </button>
                <button className="btn sm danger" onClick={() => api.deleteCamera(c.id).then(load)}><Trash2 size={14} />删除</button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

/* ---------------- 比对库 ---------------- */
function Galleries() {
  const [galleries, setGalleries] = useState<Gallery[]>([])
  const [selected, setSelected] = useState<number | null>(null)
  const [persons, setPersons] = useState<any[]>([])
  const [newName, setNewName] = useState('')
  const [newDesc, setNewDesc] = useState('')
  const [newKind, setNewKind] = useState<'face' | 'pet'>('face')
  const [err, setErr] = useState('')

  const load = useCallback(() => api.galleries().then(setGalleries).catch(e => setErr(e.message)), [])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (selected) api.persons(selected).then(setPersons) }, [selected])

  const selectedGallery = galleries.find(g => g.id === selected)
  const isPet = selectedGallery?.kind === 'pet'

  const create = async () => {
    if (!newName) return
    try { await api.createGallery(newName, newDesc, newKind); setNewName(''); setNewDesc(''); load() }
    catch (e: any) { setErr(e.message) }
  }

  return (
    <section>
      <div className="page-head"><div><h1>比对库</h1><p className="muted">照片与特征全部保存在本地，可随时删除</p></div></div>
      <div className="two-col">
        <div className="card">
          <h3>新建比对库</h3>
          <label>库名称<input value={newName} onChange={e => setNewName(e.target.value)} placeholder="例如：家人 / 员工 / 我家狗狗" /></label>
          <label>类型
            <select value={newKind} onChange={e => setNewKind(e.target.value as 'face' | 'pet')}>
              <option value="face">👤 人脸（人员识别）</option>
              <option value="pet">🐾 宠物（猫狗识别）</option>
            </select>
          </label>
          <label>说明<input value={newDesc} onChange={e => setNewDesc(e.target.value)} placeholder="可选" /></label>
          <button className="btn primary" onClick={create}><Plus size={16} />创建</button>
          <div className="divider" />
          <h3>所有比对库</h3>
          <div className="list">
            {galleries.map(g => (
              <div className={`list-item ${selected === g.id ? 'sel' : ''}`} key={g.id} onClick={() => setSelected(g.id)}>
                <div><strong>{g.kind === 'pet' ? <PawPrint size={14} /> : <UserRound size={14} />} {g.name}</strong><div className="muted small">{g.person_count} 条 · {g.kind === 'pet' ? '宠物库' : '人脸库'} · {g.description}</div></div>
                <button className="icon-btn" onClick={e => { e.stopPropagation(); api.deleteGallery(g.id).then(() => { if (selected === g.id) setSelected(null); load() }) }}><Trash2 size={15} /></button>
              </div>
            ))}
            {galleries.length === 0 && <p className="muted">还没有比对库</p>}
          </div>
        </div>

        <div className="card">
          <h3>{selected ? `${selectedGallery?.name} · ${isPet ? '宠物' : '人员'}` : '选择左侧比对库'}</h3>
          {selected && <AddPerson gid={selected} isPet={isPet} onAdded={() => { api.persons(selected).then(setPersons); load() }} />}
          {err && <div className="error">{err}</div>}
          <div className="person-grid">
            {persons.map(p => (
              <div className="person-card" key={p.id}>
                <img src={`/api/persons/${p.id}/image`} alt={p.name} />
                <div className="person-name">{p.name}</div>
                <div className="muted small">{p.species ? `${p.species} · ` : ''}{p.note}</div>
                <button className="btn sm danger" onClick={() => { if (selected != null) api.deletePerson(p.id).then(() => { api.persons(selected).then(setPersons); load() }) }}><Trash2 size={13} />删除</button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}

function AddPerson({ gid, isPet, onAdded }: any) {
  const [name, setName] = useState('')
  const [note, setNote] = useState('')
  const [species, setSpecies] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [ack, setAck] = useState(false)

  // 导入风险警示：姓名/备注出现通缉、在逃等字样时，升级为强警示
  const sensitive = !isPet && /通缉|在逃|逃犯|追逃|通緝|在緝|wanted|fugitive/i.test(`${name} ${note}`)

  const submit = async () => {
    if (!name || !file || !ack) return
    setBusy(true); setMsg('')
    try {
      await api.addPerson(gid, name, note, file, ack, species)
      setName(''); setNote(''); setSpecies(''); setFile(null); setAck(false); onAdded()
    }
    catch (e: any) { setMsg(e.message) }
    finally { setBusy(false) }
  }

  return (
    <div className="add-person">
      {isPet ? (
        <div className="import-warning">
          <div className="import-warning-head"><PawPrint size={16} /><strong>宠物库提示</strong></div>
          <p>只导入你自己的宠物，或你有权处理的照片（家人宠物、已登记寄养）。收集他人宠物照片同样受个人信息与肖像相关规则约束，请勿用于跟踪、骚扰他人。</p>
          <p className="small">识别结果仅为人工复核提示。宠物走失请与当地宠物救助 / 物业联系。</p>
        </div>
      ) : (
        <div className={`import-warning ${sensitive ? 'critical' : ''}`}>
          <div className="import-warning-head"><AlertTriangle size={16} />
            <strong>{sensitive ? '危险警示：疑似通缉 / 在逃人员信息' : '导入前必读：照片来源与用途限制'}</strong>
          </div>
          {sensitive ? (
            <p>你填写的姓名或备注包含「通缉 / 在逃 / 逃犯」等字样。将此类人员照片导入比对库用于「发现逃犯」存在<strong>重大法律风险</strong>：通缉令的目的是发动群众<strong>提供线索</strong>，不等于授权第三方建库做人脸比对；刑事侦查权属公权力，个人与商户不得自行行使。</p>
          ) : (
            <p>只导入你有权处理的照片（家人、已登记员工、经授权人员），并确保采集区域已显著告知。请勿导入通缉 / 在逃人员照片用于识别逃犯。</p>
          )}
          <p className="small">如发现违法犯罪线索，请直接拨打 <strong>110</strong> 向公安机关举报，由警方依法处理。本工具结果仅为人工复核提示，不作为身份认定或执法依据。</p>
        </div>
      )}
      <div className="form-row">
        <label>{isPet ? '宠物名字' : '姓名'}<input value={name} onChange={e => setName(e.target.value)} placeholder={isPet ? '例如：小白' : '姓名或称呼'} /></label>
        <label>{isPet ? '物种 / 品种' : '备注'}<input value={isPet ? species : note} onChange={e => isPet ? setSpecies(e.target.value) : setNote(e.target.value)} placeholder={isPet ? '例如：橘猫 / 金毛' : '可选'} /></label>
      </div>
      <label>照片（{isPet ? '清晰侧面或正面全身照' : '清晰正面照'}）<input type="file" accept="image/*" onChange={e => setFile(e.target.files?.[0] || null)} /></label>
      <label className="ack-check">
        <input type="checkbox" checked={ack} onChange={e => setAck(e.target.checked)} />
        <span>{isPet ? '我确认：这是我有权处理的宠物照片，不用于跟踪或骚扰他人。' : '我确认：照片来源合法、已取得必要授权，且不用于导入通缉 / 在逃人员照片做逃犯识别。'}</span>
      </label>
      <button className="btn primary" disabled={busy || !name || !file || !ack} onClick={submit}>{busy ? '处理中…' : '添加到比对库'}</button>
      {msg && <div className="error">{msg}</div>}
    </div>
  )
}

/* ---------------- 事件 ---------------- */
function Events() {
  const [events, setEvents] = useState<SightEvent[]>([])
  const [playing, setPlaying] = useState<SightEvent | null>(null)
  const load = useCallback(() => api.events().then(setEvents).catch(() => {}), [])
  useEffect(() => {
    load()
    const t = setInterval(load, 5000)
    return () => clearInterval(t)
  }, [load])

  return (
    <section>
      <div className="page-head">
        <div><h1>事件记录</h1><p className="muted">所有命中均为"候选提示"，必须由人工复核确认</p></div>
        <button className="btn" onClick={() => api.cleanup().then(load)}><RefreshCw size={16} />清理过期</button>
      </div>
      {events.length === 0 ? (
        <div className="empty"><Bell size={40} /><h3>暂无事件</h3><p className="muted">当摄像头画面与比对库产生相似候选时，会在此显示。命中会保存快照与前后各5秒的告警视频。</p></div>
      ) : (
        <div className="event-list">
          {events.map(e => (
            <div className="event-item" key={e.id}>
              <div className="event-thumb">
                {e.snapshot_url ? <img src={e.snapshot_url} alt="snapshot" /> : <CameraIcon size={24} />}
              </div>
              <div className="event-body">
                <div className="event-title"><strong>{e.person_name}</strong>{e.subject_kind === 'pet' && <span className="kind-tag"><PawPrint size={12} />宠物</span>}<span className="sim">相似度 {(e.similarity * 100).toFixed(1)}%</span></div>
                <div className="muted small">摄像头：{e.camera_name} · {e.created_at ? new Date(e.created_at).toLocaleString() : ''}</div>
                <div className="muted small warn-note">AI 辅助提示 · 仅供人工复核，非身份认定</div>
              </div>
              <div className="event-actions">
                {e.video_url && <button className="btn sm" onClick={() => setPlaying(e)}><Video size={14} />录像</button>}
                <button className="btn sm" onClick={() => api.setEventStatus(e.id, 'acknowledged').then(load)}>已复核</button>
                <button className="btn sm" onClick={() => api.setEventStatus(e.id, 'dismissed').then(load)}>忽略</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {playing && (
        <div className="modal-backdrop" onClick={() => setPlaying(null)}>
          <div className="modal" onClick={e => e.stopPropagation()}>
            <div className="modal-head">
              <strong><Video size={16} /> 告警录像 · {playing.person_name}</strong>
              <button className="icon-btn" onClick={() => setPlaying(null)}><X size={18} /></button>
            </div>
            <video className="event-video" src={playing.video_url} controls autoPlay playsInline />
            <div className="modal-foot">
              <span className="muted small">命中前后各 5 秒 · {playing.camera_name}</span>
              <a className="btn sm" href={playing.video_url} download><Download size={14} />下载</a>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

/* ---------------- 设置（告警通道） ---------------- */
const NOTIFIER_LABELS: Record<string, string> = {
  telegram: 'Telegram（推荐，个人最省事）',
  feishu: '飞书（自建应用机器人）',
  custom_bot: '企业微信 / 钉钉 / 飞书 群机器人',
  local_bridge: '本地桥接器（QQ OneBot / 自建本地 HTTP）',
  webhook: '自定义 Webhook（自己写接收端）',
  mqtt: 'MQTT',
}

const NOTIFIER_HINTS: Record<string, string> = {
  telegram: '在 Telegram 里找 @BotFather 发 /newbot，复制它给你的 token 填进来；然后给你自己的机器人随便发一条消息，点「自动获取」选会话即可。全程不需要域名。',
  feishu: '在飞书开放平台创建企业自建应用，开启「机器人」能力，开通 im:message（发消息）与 im:chat（列群）权限并发布版本；把机器人拉进要收告警的群，填 App ID + App Secret，点「自动获取」选群即可。不需要域名，也不需要在本机跑任何程序。',
  custom_bot: '在企业微信 / 钉钉 / 飞书群里添加"自定义机器人"，复制它给的 Webhook URL 粘贴即可。钉钉如果开了"加签"安全设置，要把 SEC 开头的密钥填进下方；只想要一个 URL、且已有群，用这个最省事。',
  local_bridge: 'QQ 用 OneBot 实现（NapCat / LLOneBot / Lagrange）：机器人跑在你自己的电脑上，互照 只把消息 POST 到它的本机地址，所以不需要域名。若实现端配了 access_token，这里要填同一个值。其他本地 Agent（如 OpenClaw）选"自定义本地 HTTP"。',
  webhook: '你自己写一个接收地址。填 127.0.0.1 就是完全本地，不需要域名；只有想让外网访问时才需要公网地址。',
  mqtt: '需要你自己有 broker（如 EMQX / Mosquitto）；topic 留空用默认 opensight/events。',
}

const FIELD_LABELS: Record<string, string> = {
  bot_token: 'Bot Token', chat_id: 'Chat ID', include_photo: '附带命中快照',
  app_id: 'App ID', app_secret: 'App Secret',
  receive_id_type: '接收者 ID 类型', receive_id: '接收者 ID',
  provider: '平台', webhook_url: 'Webhook URL', secret: '加签密钥（钉钉，SEC 开头；未启用加签留空）',
  preset: '协议', url: '地址', user_id: 'QQ 号（私聊）', group_id: '群号（优先）',
  access_token: 'access_token（实现端配了才填）',
  host: 'Broker 地址', port: '端口', topic: '主题', username: '用户名', password: '密码',
}

function SettingsPage() {
  const [channels, setChannels] = useState<Record<string, Record<string, any>>>({})
  const [fields, setFields] = useState<Record<string, Record<string, boolean>>>({})
  const [active, setActive] = useState<string[]>([])
  const [open, setOpen] = useState<string>('')
  const [busy, setBusy] = useState<Record<string, boolean>>({})
  const [result, setResult] = useState<Record<string, string>>({})
  const [loadErr, setLoadErr] = useState('')
  const [tgChats, setTgChats] = useState<any[]>([])
  const [tgBot, setTgBot] = useState<{ id: string; username: string; name: string } | null>(null)
  const [tgHint, setTgHint] = useState('')
  const [fsChats, setFsChats] = useState<any[]>([])
  const [fsHint, setFsHint] = useState('')

  const load = useCallback(() => {
    api.getNotifications().then(r => {
      setChannels(r.channels); setFields(r.fields); setActive(r.active || [])
    }).catch(e => setLoadErr('读取配置失败：' + e.message))
  }, [])

  useEffect(() => { load() }, [load])

  const setField = (ch: string, field: string, value: any) => {
    setChannels(prev => ({ ...prev, [ch]: { ...(prev[ch] || {}), [field]: value } }))
    setResult(prev => ({ ...prev, [ch]: '' }))
  }

  const setBusyFor = (key: string, on: boolean) => setBusy(prev => ({ ...prev, [key]: on }))

  const saveChannel = async (ch: string) => {
    setBusyFor(ch, true); setResult(prev => ({ ...prev, [ch]: '' }))
    try {
      const r = await api.saveNotifications({ [ch]: channels[ch] || {} })
      setChannels(r.channels); setActive(r.active || [])
      setResult(prev => ({ ...prev, [ch]: '已保存并生效' }))
    } catch (e: any) {
      setResult(prev => ({ ...prev, [ch]: '保存失败：' + e.message }))
    } finally { setBusyFor(ch, false) }
  }

  const testChannel = async (ch: string) => {
    setBusyFor(ch, true); setResult(prev => ({ ...prev, [ch]: '' }))
    try {
      const r = await api.testNotifications(ch)
      const v = r[ch]
      if (v === 'ok') setResult(prev => ({ ...prev, [ch]: '测试消息已发送成功' }))
      else if (v) setResult(prev => ({ ...prev, [ch]: v }))
      else setResult(prev => ({ ...prev, [ch]: '该通道未启用，请先勾选开关并保存' }))
    } catch (e: any) {
      setResult(prev => ({ ...prev, [ch]: '测试失败：' + e.message }))
    } finally { setBusyFor(ch, false) }
  }

  const testAll = async () => {
    setBusyFor('__all__', true)
    try {
      const r = await api.testNotifications()
      setResult(r)
    } catch (e: any) {
      setResult({ __all__: '测试失败：' + e.message })
    } finally { setBusyFor('__all__', false) }
  }

  const discoverTg = async () => {
    const token = String(channels.telegram?.bot_token || '').trim()
    if (!token) {
      setTgHint('请先粘贴 Bot Token')
      return
    }
    setBusyFor('tg_discover', true); setTgHint('')
    try {
      const r = await api.discoverTelegramChats(token)
      setTgChats(r.chats || [])
      setTgBot(r.bot && r.bot.username ? r.bot : null)
      setTgHint(r.chats?.length ? `找到 ${r.chats.length} 个会话，点选即可填入` : '')
    } catch (e: any) {
      setTgChats([]); setTgBot(null)
      setTgHint(e.message)
    } finally { setBusyFor('tg_discover', false) }
  }

  const discoverFs = async () => {
    const appId = String(channels.feishu?.app_id || '').trim()
    const appSecret = String(channels.feishu?.app_secret || '').trim()
    if (!appId || !appSecret || appSecret === '••••••') {
      setFsHint('请先填写 App ID 和 App Secret（App Secret 若显示为圆点，说明已保存但未修改，直接点「自动获取」即可）')
      return
    }
    setBusyFor('fs_discover', true); setFsHint('')
    try {
      const r = await api.discoverFeishuChats(appId, appSecret)
      setFsChats(r.chats || [])
      setFsHint(r.chats?.length
        ? `找到 ${r.chats.length} 个群，点选即可填入`
        : '没有找到群。请确认：应用已开启机器人能力、已开通 im:chat 权限并发布版本，且机器人已被拉进至少一个群（官方接口不返回单聊）。')
    } catch (e: any) {
      setFsChats([]); setFsHint(e.message)
    } finally { setBusyFor('fs_discover', false) }
  }

  return (
    <section>
      <div className="page-head">
        <div><h1>设置</h1><p className="muted">配置告警通道。命中事件会推送到你启用的通道，全部由本机主动连出，不需要域名。</p></div>
        <button className="btn" onClick={testAll} disabled={busy.__all__ || active.length === 0}>
          <Send size={16} />{busy.__all__ ? '发送中…' : '测试全部已启用通道'}
        </button>
      </div>

      {loadErr && <div className="error">{loadErr}</div>}

      <div className="card">
        <h3>告警通道</h3>
        <p className="muted small">勾选开关并点「配置」填写参数，保存后立即生效。密钥只存本机，读取时脱敏显示，留空表示不修改。配置完成后点「测试此通道」验证能否收到消息。</p>
        <div className="notif-list">
          {Object.keys(fields).map(ch => {
            const cfg = channels[ch] || {}
            const on = !!cfg.enabled
            const expanded = open === ch
            const res = result[ch] || ''
            const ok = res.includes('成功') || res === '已保存并生效'
            return (
              <div className={`notif-item ${on ? 'on' : ''}`} key={ch}>
                <div className="notif-head">
                  <label className="chk notif-switch">
                    <input type="checkbox" checked={on} onChange={e => setField(ch, 'enabled', e.target.checked)} />
                    <strong>{NOTIFIER_LABELS[ch]?.split('（')[0] || ch}</strong>
                  </label>
                  <span className={`status ${on ? 'on' : 'off'}`}>{on ? '已启用' : '未启用'}</span>
                  <button className="btn sm" onClick={() => setOpen(expanded ? '' : ch)}>{expanded ? '收起' : '配置'}</button>
                </div>
                <p className="muted small notif-hint">{NOTIFIER_HINTS[ch]}</p>
                {expanded && (
                  <div className="notif-body">
                    {Object.entries(fields[ch] || {}).map(([f, secret]) => {
                      const label = FIELD_LABELS[f] || f
                      if (f === 'include_photo') {
                        return (
                          <label className="chk notif-chk" key={f}>
                            <input type="checkbox" checked={cfg[f] !== false} onChange={e => setField(ch, f, e.target.checked)} />
                            <span>{label}</span>
                          </label>
                        )
                      }
                      if (f === 'provider' || f === 'preset' || f === 'receive_id_type') {
                        const opts = f === 'provider'
                          ? [['wecom', '企业微信'], ['dingtalk', '钉钉'], ['feishu', '飞书群自定义机器人'], ['generic', '通用 JSON']]
                          : f === 'receive_id_type'
                            ? [['chat_id', 'chat_id（群，点下方「自动获取」选）'], ['open_id', 'open_id（用户）'], ['user_id', 'user_id（用户）'], ['union_id', 'union_id（用户）'], ['email', 'email（用户邮箱）']]
                            : [['cqhttp', 'QQ OneBot v11（NapCat / LLOneBot / Lagrange）'], ['generic', '自定义本地 HTTP（OpenClaw 等本地 Agent）']]
                        return (
                          <label key={f}>{label}
                            <select value={cfg[f] ?? opts[0][0]} onChange={e => setField(ch, f, e.target.value)}>
                              {opts.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                            </select>
                          </label>
                        )
                      }
                      if (ch === 'telegram' && f === 'chat_id') {
                        return (
                          <div key={f}>
                            <label>{label}
                              <input
                                type="text"
                                value={cfg[f] ?? ''}
                                placeholder="点下方「自动获取」自动填入，也可手动填"
                                onChange={e => setField(ch, f, e.target.value)}
                              />
                            </label>
                            <button className="btn sm notif-discover" onClick={discoverTg} disabled={busy.tg_discover}>
                              <RefreshCw size={13} />{busy.tg_discover ? '查询中…' : '自动获取'}
                            </button>
                            {tgHint && <p className="muted small notif-hint">{tgHint}</p>}
                            {tgBot && tgChats.length === 0 && !busy.tg_discover && (
                              <p className="muted small notif-hint">
                                还没找到会话。先在 Telegram 里打开{' '}
                                <a href={`https://t.me/${tgBot.username}`} target="_blank" rel="noreferrer">@{tgBot.username}</a>
                                ，点一下 <strong>Start</strong>（或随便发一条消息），再点一次「自动获取」。
                              </p>
                            )}
                            {tgBot && String(cfg.chat_id || '').trim() === String(tgBot.id) && (
                              <div className="error notif-hint">
                                {cfg.chat_id} 是机器人自己的 ID，机器人不能给自己发消息。请清空这一栏，再用「自动获取」选你的会话。
                              </div>
                            )}
                            {tgChats.length > 0 && (
                              <div className="tg-chat-list">
                                {tgChats.map(c => (
                                  <button className="tg-chat" key={c.chat_id} onClick={() => { setField(ch, 'chat_id', c.chat_id); setTgChats([]); setTgHint('已填入，记得点保存') }}>
                                    <strong>{c.name || c.username || c.chat_id}</strong>
                                    <span className="muted small">{c.type} · {c.chat_id}</span>
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        )
                      }
                      if (ch === 'feishu' && f === 'receive_id') {
                        return (
                          <div key={f}>
                            <label>{label}
                              <input
                                type="text"
                                value={cfg[f] ?? ''}
                                placeholder="点下方「自动获取」选群；推给个人则手填 open_id / user_id / 邮箱"
                                onChange={e => setField(ch, f, e.target.value)}
                              />
                            </label>
                            <button className="btn sm notif-discover" onClick={discoverFs} disabled={busy.fs_discover}>
                              <RefreshCw size={13} />{busy.fs_discover ? '查询中…' : '自动获取群列表'}
                            </button>
                            {fsHint && <p className="muted small notif-hint">{fsHint}</p>}
                            {fsChats.length > 0 && (
                              <div className="tg-chat-list">
                                {fsChats.map(c => (
                                  <button className="tg-chat" key={c.chat_id} onClick={() => { setField(ch, 'receive_id_type', 'chat_id'); setField(ch, 'receive_id', c.chat_id); setFsChats([]); setFsHint('已填入群 chat_id，记得点保存') }}>
                                    <strong>{c.name || c.chat_id}</strong>
                                    <span className="muted small">{c.chat_id}</span>
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        )
                      }
                      if (ch === 'custom_bot' && f === 'secret' && (cfg.provider ?? 'wecom') !== 'dingtalk') {
                        return null  // 只有钉钉有加签，其他平台不显示这个字段
                      }
                      return (
                        <label key={f}>{label}
                          <input
                            type={secret ? 'password' : 'text'}
                            value={cfg[f] ?? ''}
                            autoComplete="new-password"
                            placeholder={secret ? '留空表示不修改原密钥' : ''}
                            onChange={e => setField(ch, f, e.target.value)}
                          />
                        </label>
                      )
                    })}
                    <div className="notif-actions">
                      <button className="btn primary" onClick={() => saveChannel(ch)} disabled={busy[ch]}>
                        {busy[ch] ? '处理中…' : '保存'}
                      </button>
                      <button className="btn" onClick={() => testChannel(ch)} disabled={busy[ch]}>
                        <Send size={14} />测试此通道
                      </button>
                    </div>
                    {res && <div className={ok ? 'ok-msg' : 'error'}>{res}</div>}
                  </div>
                )}
              </div>
            )
          })}
        </div>
        {active.length === 0 && <p className="muted small">当前未启用任何通道，命中只会在"事件记录"页显示。勾选通道开关并保存即可启用。</p>}
      </div>

      {Object.keys(result).length > 0 && (result.__all__ || active.length > 0) && (
        <div className="card">
          <h3>测试结果</h3>
          {Object.entries(result).filter(([k]) => k === '__all__' || !fields[k]).map(([k, v]) => (
            <div key={k} className={v === 'ok' || v.includes('成功') ? 'ok-msg' : 'error'}>
              <code>{k === '__all__' ? '全部通道' : k}</code>：{v}
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

/* ---------------- 合规与隐私 ---------------- */
function Privacy() {
  const [audit, setAudit] = useState<any[]>([])
  const [msg, setMsg] = useState('')
  const [config, setConfig] = useState<Config | null>(null)
  const [notifiers, setNotifiers] = useState<string[]>([])

  useEffect(() => {
    api.audit().then(setAudit).catch(() => {})
    api.config().then(c => { setConfig(c); setNotifiers(c.notifiers || []) }).catch(() => {})
  }, [])

  const purge = () => {
    if (!window.confirm('此操作将永久删除所有比对库、照片、特征与事件记录，且不可恢复。确认继续？')) return
    api.purgeAll().then(() => { setMsg('所有本地数据已清除'); api.audit().then(setAudit) }).catch(e => setMsg(e.message))
  }

  return (
    <section>
      <div className="page-head"><div><h1>合规与隐私</h1><p className="muted">工具中立，责任在使用者。请依法合规使用。</p></div></div>
      <div className="card">
        <h3>识别引擎</h3>
        <div className="muted small">
          人脸：{config?.engine || '-'} · 宠物：{config?.pet_engine || '-'}
          {(config?.engine?.includes('mock') || config?.pet_engine?.includes('mock')) && (
            <span className="warn-note"> ｜ mock 引擎仅用于验证链路，识别结果无实际意义</span>
          )}
        </div>
      </div>
      <div className="card">
        <h3>使用原则</h3>
        <ul className="principles">
          <li>仅处理你有权处理的照片；导入他人照片前取得必要授权</li>
          <li>在采集区域设置显著告知标识，系统已在预览叠加提示</li>
          <li>识别结果仅为候选提示，必须由人工复核，不得作为身份认定或执法依据</li>
          <li>不得用于秘密监控、人肉搜索或非法的身份辨识</li>
          <li>遵守所在司法辖区法规：中国《个人信息保护法》/《人脸识别技术应用安全管理办法》、欧盟 GDPR、美国各州 BIPA 等</li>
        </ul>
      </div>
      <div className="card">
        <h3>当前告警通道</h3>
        <p className="muted small">通道配置与测试在「设置」页进行。</p>
        {notifiers.length === 0 ? (
          <p className="muted">当前未启用任何告警通道，命中只会在"事件记录"页显示。</p>
        ) : (
          <ul className="principles">
            {notifiers.map(n => <li key={n}><strong>{n}</strong> — {NOTIFIER_LABELS[n] || '自定义通道'}</li>)}
          </ul>
        )}
      </div>
      <div className="card">
        <h3>审计日志</h3>
        <div className="audit-list">
          {audit.slice(0, 30).map((a, i) => (
            <div key={i} className="audit-row"><code>{a.action}</code><span className="muted small">{a.detail}</span><span className="muted small">{a.time}</span></div>
          ))}
          {audit.length === 0 && <p className="muted">暂无操作记录</p>}
        </div>
      </div>
      <div className="card danger-zone">
        <h3>数据清除</h3>
        <p className="muted">一键删除本机所有比对库、照片、特征向量、快照与事件记录。</p>
        <button className="btn danger" onClick={purge}><Trash2 size={16} />清除所有本地数据</button>
        {msg && <div className="ok-msg">{msg}</div>}
      </div>
    </section>
  )
}
