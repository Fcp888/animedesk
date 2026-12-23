import type { Tab, ToastState, TrackedSeries } from './types'

function getCsrf(): string {
  const meta = document.querySelector<HTMLMetaElement>('meta[name="animedesk-csrf"]')
  const val = meta?.content?.trim() || ''
  return val === '__ANIMEDESK_CSRF__' ? '' : val
}

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(path, { headers: { Accept: 'application/json' } })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((data as { error?: string }).error || `HTTP ${res.status}`)
  return data as T
}

export async function apiPost<T>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  const res = await fetch(path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      'X-AnimeDesk-Token': getCsrf(),
    },
    body: JSON.stringify(body),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((data as { error?: string }).error || `HTTP ${res.status}`)
  return data as T
}

export function fmtSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  return `${Math.max(0, Math.round(bytes / 1024))} KB`
}

export function downloadJson(name: string, payload: unknown): void {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
}

const STATUS_LABELS: Record<TrackedSeries['status'], [string, string]> = {
  watching: ['在看', 'Watching'],
  planned: ['想看', 'Planned'],
  completed: ['已看', 'Completed'],
  on_hold: ['搁置', 'On hold'],
  dropped: ['抛弃', 'Dropped'],
}

export function statusLabel(status: string, en: boolean): string {
  const pair = STATUS_LABELS[status as TrackedSeries['status']]
  return pair ? (en ? pair[1] : pair[0]) : status
}

export function formatFriendlyError(
  err: unknown,
  en: boolean,
): Pick<ToastState, 'msg' | 'err' | 'actionLabel' | 'actionTab'> {
  const raw = err instanceof Error ? err.message : String(err)
  const low = raw.toLowerCase()
  const t = (zh: string, english: string) => (en ? english : zh)
  const withAction = (msg: string, actionLabel?: string, actionTab?: Tab) => ({
    msg,
    err: true,
    actionLabel,
    actionTab,
  })

  if (low.includes('mpv not found')) {
    return withAction(
      t('未找到 mpv 播放器。请先安装 mpv，或在「API 与设置」填写 mpv.exe / mpv 路径。', 'mpv was not found. Install mpv or set its path in Settings.'),
      t('去设置', 'Settings'),
      'settings',
    )
  }
  if (low.includes('dandanplay not found')) {
    return withAction(
      t('未找到弹弹play。请先安装弹弹play，或在「API 与设置」填写程序路径。', 'dandanplay was not found. Install it or set its path in Settings.'),
      t('去设置', 'Settings'),
      'settings',
    )
  }
  if (low.includes('http 429')) {
    return withAction(t('请求太频繁（429 限流）。请等 1 分钟后再试。', 'Rate limited (HTTP 429). Please wait a minute and retry.'))
  }
  if (low.includes('http 401') || low.includes('http 403')) {
    return withAction(
      t('Token 无效或已过期（401/403）。请到「API 与设置」重新填入并测试连接。', 'Token rejected (401/403). Update and test it in Settings.'),
      t('去设置', 'Settings'),
      'settings',
    )
  }
  if (low.includes('no token configured')) {
    return withAction(
      t('尚未配置该账号 Token。请先到「API 与设置」填入钥匙串。', 'No token configured yet. Add it in Settings first.'),
      t('去设置', 'Settings'),
      'settings',
    )
  }
  if (low.includes('failed to fetch bangumi-data')) {
    return withAction(
      t('暂时无法联网拉取 bangumi-data（可能离线或网络受限）。当前仍可继续使用缓存/示例数据。', 'Could not reach bangumi-data (offline or network restricted). Cached/demo data stays usable.'),
    )
  }
  if (low.includes('failed to fetch') || low.includes('timed out') || low.includes('timeout') || low.includes('urlopen error')) {
    return withAction(
      t(`网络或本地服务连接失败：${raw}。请检查网络或确认 animedesk serve 仍在运行。`, `Connection failed: ${raw}. Check network or ensure animedesk serve is running.`),
    )
  }
  if (low.includes('library folder does not exist')) {
    return withAction(
      t('输入的文件夹不存在，请检查盘符和绝对路径是否完整（如 D:\\Anime）。', 'Folder not found. Double-check the full absolute path.'),
    )
  }
  return withAction(raw)
}
