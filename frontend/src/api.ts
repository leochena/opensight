import type { Camera, Config, FeishuChat, Gallery, NotificationsResponse, OnvifDevice, Person, ScanDevice, ScanResult, SightEvent, TelegramBot, TelegramChat } from './types'

const B = '/api'

async function req<T>(path: string, opts?: RequestInit): Promise<T> {
  const r = await fetch(B + path, opts)
  if (!r.ok) {
    let msg = r.statusText
    try { msg = (await r.json()).detail || msg } catch { /* ignore */ }
    throw new Error(msg)
  }
  return r.json()
}

export const api = {
  health: () => req<any>('/health'),
  config: () => req<Config>('/config'),
  /** 当前镜像版本（自动更新后据此确认是否已升级） */
  version: () => req<{ version: string; build: string }>('/version'),
  /** 检查 GitHub 上是否有更新的提交，供界面提示「发现新版本」 */
  versionCheck: (force = false) =>
    req<{ current: string; build: string; latest: string; tag: string; update_available: boolean; error: string }>(
      `/version/check${force ? '?force=true' : ''}`,
    ),
  /** 触发 Watchtower 立即拉取新镜像并重启（只允许本机浏览器） */
  triggerUpdate: () => req<{ ok: boolean; message: string }>('/update', { method: 'POST' }),

  galleries: () => req<Gallery[]>('/galleries'),
  createGallery: (name: string, description: string, kind: 'face' | 'pet' = 'face') =>
    req<Gallery>('/galleries', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, description, kind }),
    }),
  deleteGallery: (id: number) => req<any>(`/galleries/${id}`, { method: 'DELETE' }),
  persons: (gid: number) => req<Person[]>(`/galleries/${gid}/persons`),
  addPerson: (gid: number, name: string, note: string, file: File, riskAck = false, species = '') => {
    // 后端 name/note/species/risk_ack 是 query 参数，file 才是 multipart 字段
    const fd = new FormData()
    fd.append('file', file)
    const q = `name=${encodeURIComponent(name)}&note=${encodeURIComponent(note)}&species=${encodeURIComponent(species)}&risk_ack=${riskAck}`
    return req<Person>(`/galleries/${gid}/persons?${q}`, { method: 'POST', body: fd })
  },
  deletePerson: (id: number) => req<any>(`/persons/${id}`, { method: 'DELETE' }),

  cameras: () => req<Camera[]>('/cameras'),
  createCamera: (data: {
    name: string; source: string; kind: string
    username?: string; password?: string; onvif_port?: number
  }) =>
    req<Camera>('/cameras', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteCamera: (id: number) => req<any>(`/cameras/${id}`, { method: 'DELETE' }),
  toggleCamera: (id: number) => req<any>(`/cameras/${id}/toggle`, { method: 'POST' }),
  discoverOnvif: (username = '', password = '', port = 80) => {
    const q = `username=${encodeURIComponent(username)}&password=${encodeURIComponent(password)}&port=${port}`
    return req<OnvifDevice[]>(`/onvif/discover?${q}`)
  },
  scanSubnet: () => req<{ subnet: string }>('/scan/subnet'),
  scanCameras: (data: {
    target: string; username?: string; password?: string
    port?: number; timeout?: number; concurrency?: number; protocols?: string[]
  }) => req<ScanResult>('/scan', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  bulkAddCameras: (data: {
    cameras: { name: string; source: string; kind: string; username?: string; password?: string; onvif_port?: number }[]
    gallery_ids?: number[]
  }) => req<Camera[]>('/cameras/bulk', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),

  events: (limit = 100) => req<SightEvent[]>(`/events?limit=${limit}`),
  setEventStatus: (id: number, status: string, note = '') =>
    req<any>(`/events/${id}/status`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status, note }),
    }),
  cleanup: () => req<any>('/events/cleanup', { method: 'POST' }),
  /** channel 为空时测试全部已启用通道，否则只测该通道 */
  testNotifications: (channel = '') =>
    req<Record<string, string>>(
      `/notifications/test${channel ? `?channel=${encodeURIComponent(channel)}` : ''}`,
      { method: 'POST' },
    ),
  getNotifications: () => req<NotificationsResponse>('/notifications'),
  /** 用界面上填的 token 查询最近给机器人发过消息的会话，免去手动找 chat_id */
  discoverTelegramChats: (botToken: string) =>
    req<{ chats: TelegramChat[]; bot: TelegramBot }>('/notifications/telegram/discover', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bot_token: botToken }),
    }),
  /** 用界面上填的 App ID / App Secret 列出机器人所在的群，免去手动找 chat_id */
  discoverFeishuChats: (appId: string, appSecret: string) =>
    req<{ chats: FeishuChat[] }>('/notifications/feishu/discover', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ app_id: appId, app_secret: appSecret }),
    }),
  saveNotifications: (payload: Record<string, Record<string, any>>) =>
    req<NotificationsResponse>('/notifications', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  audit: () => req<any[]>('/audit'),
  purgeAll: () => req<any>('/privacy/purge-all?confirm=DELETE', { method: 'POST' }),

  // go2rtc WebRTC 播放地址（由前端直接打开）
  streamUrl: (id: number) => `/api/stream/cam_${id}`,
}
