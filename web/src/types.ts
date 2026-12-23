export interface OnAirLink {
  site: string
  title: string
  url: string
  regions: string[]
}

export interface ScheduleItem {
  key: string
  title: string
  title_orig: string
  title_en: string
  type: string
  season: string
  begin: string
  weekday: number
  time_cst: string
  official_site: string
  ids: { bangumi: number; anilist: number; mal: number }
  onair: OnAirLink[]
}

export interface TrackedSeries {
  id: string
  title: string
  title_orig: string
  status: 'watching' | 'planned' | 'completed' | 'on_hold' | 'dropped'
  watched: number
  total: number
  bgm_id: number
  anilist_id: number
  season: string
  weekday: number
  time_cst: string
  onair: OnAirLink[]
  notes: string
  updated_at: string
}

export interface LocalFileEntry {
  id: string
  root_id: string
  path: string
  series_key: string
  series_title: string
  episode: number | null
  season_num: number | null
  kind: string
  special_label: string
  release_group: string
  resolution: string
  codec: string
  crc32: string
  size_bytes: number
  mtime: number
  tracked_id: string | null
}

export interface LibraryGroup {
  series_key: string
  series_title: string
  tracked_id: string | null
  file_count: number
  total_bytes: number
  episodes: number[]
  missing_episodes: number[]
  duplicate_episodes: number[]
  files: LocalFileEntry[]
}

export interface LibraryRoot {
  id: string
  path: string
  added_at: string
}

export interface PlayerStatus {
  mpv_path: string
  mpv_found: boolean
  dandanplay_path: string
  dandanplay_found: boolean
  anime4k_shaders: string
}

export interface KeychainStatus {
  backend: string
  available: boolean
  accounts: {
    bangumi: { connected: boolean; via_env: boolean }
    anilist: { connected: boolean; via_env: boolean }
  }
}

export interface SyncAction {
  id: string
  title: string
  action: 'sync' | 'noop' | 'unmapped'
  local_watched: number
  bgm_watched: number | null
  anilist_watched: number | null
  target_watched: number
  target_status: string
  writes: string[]
}

export type Tab = 'schedule' | 'tracking' | 'library' | 'settings'

export interface ToastState {
  msg: string
  err?: boolean
  actionLabel?: string
  actionTab?: Tab
}

export interface DeleteTarget {
  id: string
  title: string
  subtitle: string
  series_key: string
  bgm_id: number
  anilist_id: number
  file_count: number
  total_bytes: number
}

export interface BackupPreview {
  data: unknown
  added: number
  updated: number
  unchanged: number
  fileName: string
}

export interface BootstrapData {
  version: string
  csrf: string
  schedule: {
    source: string
    updated_at: string
    total: number
    items: ScheduleItem[]
  }
  tracked: TrackedSeries[]
  roots: LibraryRoot[]
  library: LibraryGroup[]
  settings: Record<string, string>
  players: PlayerStatus
  keychain: KeychainStatus
}
