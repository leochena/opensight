export interface Gallery {
  id: number
  name: string
  description: string
  kind: 'face' | 'pet'
  created_at?: string
  person_count: number
}

export interface Person {
  id: number
  gallery_id: number
  name: string
  note: string
  species: string
  created_at?: string
}

export interface Camera {
  id: number
  name: string
  source: string
  kind: string
  enabled: boolean
  username: string
  onvif_port: number
  zone: number[] | null
  gallery_ids: number[]
}

export interface OnvifDevice {
  address: string
  port: number
  manufacturer: string
  model: string
  rtsp_url: string
}

export interface ScanDevice {
  address: string
  port: number
  protocol: 'onvif' | 'rtsp'
  manufacturer: string
  model: string
  rtsp_url: string
  source: string
  needs_auth: boolean
  name: string
}

export interface ScanResult {
  subnet: string
  scanned: number
  devices: ScanDevice[]
  elapsed: number
}

export interface SightEvent {
  id: number
  camera_id: number
  camera_name: string
  person_id: number
  person_name: string
  gallery_id: number
  subject_kind: 'face' | 'pet'
  similarity: number
  snapshot_url: string
  video_url: string
  status: string
  note: string
  created_at?: string
}

export interface Config {
  name: string
  notice_text: string
  overlay_notice: boolean
  threshold: number
  engine: string
  pet_engine: string
  notifiers: string[]
}

/** 告警通道配置：通道名 -> 字段键值（敏感字段已脱敏） */
export type NotificationChannels = Record<string, Record<string, any>>

export interface NotificationsResponse {
  channels: NotificationChannels
  /** 通道名 -> 字段名 -> 是否敏感字段 */
  fields: Record<string, Record<string, boolean>>
  /** 当前实际启用的通道名 */
  active: string[]
}

/** Telegram 自动发现的会话，用于一键选 chat_id */
export interface TelegramChat {
  chat_id: string
  type: string
  name: string
  username: string
}

/** Telegram 机器人自己的身份，用于给出可点击的对话入口 */
export interface TelegramBot {
  id: string
  username: string
  name: string
}

/** 飞书机器人所在的群（自动发现），用于一键选 chat_id */
export interface FeishuChat {
  chat_id: string
  name: string
  description: string
}
