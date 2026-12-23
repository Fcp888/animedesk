import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Calendar,
  Download,
  ExternalLink,
  FolderOpen,
  ListChecks,
  Play,
  Plus,
  RefreshCw,
  Settings,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { apiGet, apiPost } from './api'
import type {
  BootstrapData,
  LibraryGroup,
  ScheduleItem,
  SyncAction,
  TrackedSeries,
} from './types'

type Tab = 'schedule' | 'tracking' | 'library' | 'settings'
type DeleteTarget = {
  id: string
  title: string
  subtitle: string
  series_key: string
  bgm_id: number
  anilist_id: number
  file_count: number
  total_bytes: number
}

const WEEKDAYS_ZH = ['全部', '周一', '周二', '周三', '周四', '周五', '周六', '周日']
const WEEKDAYS_EN = ['All', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function fmtSize(bytes: number) {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  return `${Math.max(0, Math.round(bytes / 1024))} KB`
}

function downloadJson(name: string, payload: unknown) {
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

export default function App() {
  const [en, setEn] = useState(false)
  const t = (zh: string, english: string) => (en ? english : zh)
  const [tab, setTab] = useState<Tab>('schedule')
  const [data, setData] = useState<BootstrapData | null>(null)
  const [loading, setLoading] = useState(true)
  const [toast, setToast] = useState<{ msg: string; err?: boolean } | null>(null)
  const [busy, setBusy] = useState('')

  // Schedule filters
  const [weekday, setWeekday] = useState(0)
  const [query, setQuery] = useState('')
  const [onlyOnair, setOnlyOnair] = useState(false)

  // Tracking filters
  const [statusFilter, setStatusFilter] = useState('all')

  // Library root input
  const [newRoot, setNewRoot] = useState('')

  // Settings drafts
  const [mpvPath, setMpvPath] = useState('')
  const [ddpPath, setDdpPath] = useState('')
  const [shaders, setShaders] = useState('')
  const [bgmToken, setBgmToken] = useState('')
  const [alToken, setAlToken] = useState('')

  // Modals
  const [detailSeries, setDetailSeries] = useState<TrackedSeries | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null)
  const [optCloud, setOptCloud] = useState(false)
  const [optDisk, setOptDisk] = useState(false)
  const [syncPlan, setSyncPlan] = useState<SyncAction[] | null>(null)
  const importRef = useRef<HTMLInputElement>(null)

  const notify = (msg: string, err = false) => setToast({ msg, err })

  async function refreshBootstrap() {
    const res = await apiGet<BootstrapData>('/api/bootstrap')
    setData(res)
    setMpvPath(res.settings.mpv_path || '')
    setDdpPath(res.settings.dandanplay_path || '')
    setShaders(res.settings.anime4k_shaders || '')
  }

  useEffect(() => {
    refreshBootstrap()
      .catch((e) => notify(String(e.message || e), true))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    document.documentElement.lang = en ? 'en' : 'zh-CN'
  }, [en])

  const filteredSchedule = useMemo(() => {
    if (!data) return []
    const q = query.trim().toLowerCase()
    return data.schedule.items.filter((item) => {
      if (weekday && item.weekday !== weekday) return false
      if (onlyOnair && !item.onair.length) return false
      if (q) {
        const hay = `${item.title} ${item.title_orig} ${item.title_en}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [data, weekday, query, onlyOnair])

  const filteredTracked = useMemo(() => {
    if (!data) return []
    return data.tracked.filter((item) => statusFilter === 'all' || item.status === statusFilter)
  }, [data, statusFilter])

  const filesForSeries = (s: TrackedSeries): LibraryGroup | undefined =>
    data?.library.find((g) => g.tracked_id === s.id)

  async function addFromSchedule(item: ScheduleItem) {
    setBusy('add')
    try {
      await apiPost('/api/tracked', {
        title: item.title,
        title_orig: item.title_orig,
        status: 'watching',
        watched: 0,
        total: 12,
        bgm_id: item.ids.bangumi,
        anilist_id: item.ids.anilist,
        season: item.season,
        weekday: item.weekday,
        time_cst: item.time_cst,
        onair: item.onair,
      })
      await refreshBootstrap()
      notify(t(`已加入追番：${item.title}`, `Added to tracking: ${item.title}`))
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    } finally {
      setBusy('')
    }
  }

  async function bump(series: TrackedSeries) {
    setBusy(series.id)
    try {
      const res = await apiPost<{ item: TrackedSeries; synced: string[] }>('/api/tracked/bump', {
        id: series.id,
        sync_cloud: Boolean(
          data?.keychain.accounts.bangumi.connected || data?.keychain.accounts.anilist.connected,
        ),
      })
      await refreshBootstrap()
      if (detailSeries?.id === series.id) setDetailSeries(res.item)
      const extra = res.synced.length ? ` (${res.synced.join(', ')})` : ''
      notify(
        t(
          `《${res.item.title}》进度已更新至 ${res.item.watched}/${res.item.total}${extra}`,
          `Updated ${res.item.title} to ${res.item.watched}/${res.item.total}${extra}`,
        ),
      )
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    } finally {
      setBusy('')
    }
  }

  async function openUrl(url: string, label: string) {
    try {
      await apiPost('/api/open-url', { url })
      notify(t(`已交给系统浏览器打开正版页面：${label}`, `Opened official page in browser: ${label}`))
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    }
  }

  async function playFile(player: 'mpv' | 'dandanplay', path: string) {
    try {
      await apiPost('/api/play', { player, path })
      notify(t(`已唤起 ${player}`, `Launched ${player}`))
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    }
  }

  function openDeleteForSeries(s: TrackedSeries) {
    const grp = filesForSeries(s)
    setOptCloud(false)
    setOptDisk(false)
    setDeleteTarget({
      id: s.id,
      title: s.title,
      subtitle: `${s.title_orig || s.title} · ${s.watched}/${s.total}`,
      series_key: grp?.series_key || '',
      bgm_id: s.bgm_id,
      anilist_id: s.anilist_id,
      file_count: grp?.file_count || 0,
      total_bytes: grp?.total_bytes || 0,
    })
  }

  function openDeleteForGroup(g: LibraryGroup) {
    setOptCloud(false)
    setOptDisk(false)
    setDeleteTarget({
      id: g.tracked_id || '',
      title: g.series_title,
      subtitle: `${g.file_count} files · ${fmtSize(g.total_bytes)}`,
      series_key: g.series_key,
      bgm_id: 0,
      anilist_id: 0,
      file_count: g.file_count,
      total_bytes: g.total_bytes,
    })
  }

  async function confirmDelete() {
    if (!deleteTarget) return
    setBusy('delete')
    try {
      const res = await apiPost<{
        removed_local: boolean
        cloud_removed: string[]
        cloud_errors: string[]
        trashed: string[]
        trash_errors: string[]
      }>('/api/tracked/remove', {
        id: deleteTarget.id,
        series_key: deleteTarget.series_key,
        remove_cloud: optCloud,
        trash_files: optDisk,
      })
      setDeleteTarget(null)
      setDetailSeries(null)
      await refreshBootstrap()
      const notes = [
        res.removed_local ? t('已移除本地列表记录', 'Removed from local list') : '',
        res.cloud_removed.length ? t(`云端：${res.cloud_removed.join(', ')}`, `Cloud: ${res.cloud_removed.join(', ')}`) : '',
        res.trashed.length ? t(`已移入系统回收站 ${res.trashed.length} 个文件`, `Moved ${res.trashed.length} file(s) to Trash`) : '',
      ].filter(Boolean)
      const errs = [...res.cloud_errors, ...res.trash_errors]
      notify(errs.length ? `${notes.join(' · ')} | ${errs.join('; ')}` : notes.join(' · ') || t('已完成', 'Done'), errs.length > 0)
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    } finally {
      setBusy('')
    }
  }

  async function refreshSchedule() {
    setBusy('schedule')
    try {
      const res = await apiPost<{ total: number }>('/api/schedule/refresh')
      await refreshBootstrap()
      notify(t(`已更新 bangumi-data 缓存（共 ${res.total} 条，已排除 BT/下载源）`, `Refreshed bangumi-data (${res.total} items, resource/BT sites excluded)`))
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    } finally {
      setBusy('')
    }
  }

  async function previewSync() {
    setBusy('sync')
    try {
      const res = await apiPost<{ plan: SyncAction[] }>('/api/sync/preview', { strategy: 'max_progress' })
      setSyncPlan(res.plan)
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    } finally {
      setBusy('')
    }
  }

  async function applySync() {
    setBusy('sync-apply')
    try {
      const res = await apiPost<{ applied: number }>('/api/sync/apply', { strategy: 'max_progress' })
      setSyncPlan(null)
      await refreshBootstrap()
      notify(t(`已执行 ${res.applied} 条进度同步`, `Applied ${res.applied} sync action(s)`))
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    } finally {
      setBusy('')
    }
  }

  async function saveSettings() {
    setBusy('settings')
    try {
      await apiPost('/api/settings', {
        mpv_path: mpvPath,
        dandanplay_path: ddpPath,
        anime4k_shaders: shaders,
      })
      await refreshBootstrap()
      notify(t('已保存播放器设置', 'Saved player settings'))
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    } finally {
      setBusy('')
    }
  }

  async function saveToken(account: 'bangumi' | 'anilist', token: string) {
    setBusy(`tok-${account}`)
    try {
      await apiPost('/api/token', { account, token })
      if (account === 'bangumi') setBgmToken('')
      else setAlToken('')
      await refreshBootstrap()
      notify(
        token.trim()
          ? t(`已将 ${account} Token 存入系统钥匙串`, `Stored ${account} token in OS keychain`)
          : t(`已清除 ${account} Token`, `Cleared ${account} token`),
      )
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    } finally {
      setBusy('')
    }
  }

  async function testToken(account: 'bangumi' | 'anilist') {
    try {
      const res = await apiPost<{ user: string }>('/api/token/test', { account })
      notify(t(`${account} 连接成功：${res.user}`, `${account} connected as ${res.user}`))
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true)
    }
  }

  if (loading) {
    return <div className="shell"><div className="card">{t('正在加载本地数据…', 'Loading local store…')}</div></div>
  }

  const weekdays = en ? WEEKDAYS_EN : WEEKDAYS_ZH
  const bgmConnected = Boolean(data?.keychain.accounts.bangumi.connected)
  const alConnected = Boolean(data?.keychain.accounts.anilist.connected)

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <img src="./mark.svg" alt="" />
          <div>
            <h1>AnimeDesk</h1>
            <small>{t('零服务器追番总控台 · 正版导航 + 同步 + 本地整理 + 唤起播放', 'Zero-server anime hub · Official links, sync, library & launcher')}</small>
          </div>
        </div>
        <div className="topbar-right">
          <span className={`pill ${bgmConnected ? 'ok' : ''}`}>Bangumi {bgmConnected ? '●' : '○'}</span>
          <span className={`pill ${alConnected ? 'ok' : ''}`}>AniList {alConnected ? '●' : '○'}</span>
          <button className="sm" onClick={() => setEn((v) => !v)}>{en ? '中文' : 'EN'}</button>
        </div>
      </header>

      <div className="layout">
        <nav className="sidebar">
          {([
            ['schedule', Calendar, t('新番时间表', 'Schedule')],
            ['tracking', ListChecks, t('我的追番', 'Tracking')],
            ['library', FolderOpen, t('本地片库', 'Library')],
            ['settings', Settings, t('API 与设置', 'Settings')],
          ] as const).map(([id, Icon, label]) => (
            <button key={id} className={`nav-btn ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
              <Icon size={16} /> {label}
            </button>
          ))}
          <div className="side-meta">
            <div>{t('数据来源', 'Feed')}: <strong>{data?.schedule.source}</strong></div>
            <div>{t('版本', 'Version')}: v{data?.version}</div>
            <div>mpv: <strong>{data?.players.mpv_found ? 'OK' : '—'}</strong></div>
            <div>dandanplay: <strong>{data?.players.dandanplay_found ? 'OK' : '—'}</strong></div>
          </div>
        </nav>

        <main className="main">
          {toast && (
            <div className={`toast ${toast.err ? 'err' : ''}`} role="status">
              <span>{toast.msg}</span>
              <button className="sm" onClick={() => setToast(null)}><X size={14} /></button>
            </div>
          )}

          {tab === 'schedule' && (
            <section className="card">
              <div className="card-head">
                <div>
                  <h2>{t('新番时间表与正版入口', 'On-air schedule & official links')}</h2>
                  <p className="sub">{t('仅收录 bangumi-data 正版播出（onair）与资料 ID，默认排除所有 BT/下载站', 'Official bangumi-data on-air links & metadata IDs only (resource/BT sites excluded)')}</p>
                </div>
                <button className="primary" disabled={busy === 'schedule'} onClick={refreshSchedule}>
                  <RefreshCw size={15} /> {t('拉取最新 bangumi-data', 'Refresh feed')}
                </button>
              </div>
              {data?.schedule.source === 'demo' && (
                <div className="notice">
                  {t('当前展示内置离线示例数据。点击右上角“拉取最新 bangumi-data”可下载真实新番时间表到本地缓存。', 'Showing offline demo entries. Click Refresh feed to download live bangumi-data into local cache.')}
                </div>
              )}
              <div className="controls">
                <input
                  className="grow"
                  type="search"
                  placeholder={t('搜索番名 / 原名 / 英文名', 'Search title / original / English')}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
                <label className="controls" style={{ fontSize: 12, color: 'var(--muted)' }}>
                  <input type="checkbox" checked={onlyOnair} onChange={(e) => setOnlyOnair(e.target.checked)} />
                  {t('仅看有正版链接', 'Official links only')}
                </label>
              </div>
              <div className="days">
                {weekdays.map((w, i) => (
                  <button key={w} className={`sm ${weekday === i ? 'active' : ''}`} onClick={() => setWeekday(i)}>{w}</button>
                ))}
              </div>
              <div className="grid2">
                {filteredSchedule.slice(0, 40).map((item) => (
                  <article key={item.key} className="anime-card">
                    <div className="poster">{item.title.slice(0, 1)}</div>
                    <div className="anime-info">
                      <div className="row-between">
                        <span className="anime-title">{item.title}</span>
                        <span className="sub">{item.weekday ? `${weekdays[item.weekday]} ${item.time_cst}` : item.season}</span>
                      </div>
                      <div className="sub">{item.title_orig}</div>
                      <div className="sites">
                        {item.onair.slice(0, 4).map((s) => (
                          <button key={`${s.site}-${s.url}`} className="site-chip" onClick={() => openUrl(s.url, s.title)}>
                            <ExternalLink size={12} /> {s.title}
                          </button>
                        ))}
                      </div>
                      <div className="row-between">
                        <span className="sub">BGM #{item.ids.bangumi || '—'} · AL #{item.ids.anilist || '—'}</span>
                        <button className="sm primary" disabled={busy === 'add'} onClick={() => addFromSchedule(item)}>
                          <Plus size={13} /> {t('加入追番', 'Track')}
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
              {!filteredSchedule.length && <div className="empty">{t('没有匹配的番剧', 'No matching titles')}</div>}
            </section>
          )}

          {tab === 'tracking' && (
            <section className="card">
              <div className="card-head">
                <div>
                  <h2>{t('我的追番（Bangumi ↔ AniList 双向同步）', 'Tracking & sync')}</h2>
                  <p className="sub">{t('点“同步预览”先看差异，再确认写入云端；点“删除”弹窗区分记录与本地文件', 'Preview sync diffs before writing to cloud APIs; Delete separates index records from disk files')}</p>
                </div>
                <div className="controls">
                  <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                    <option value="all">{t('全部状态', 'All')}</option>
                    <option value="watching">{t('在看', 'Watching')}</option>
                    <option value="planned">{t('想看', 'Planned')}</option>
                    <option value="completed">{t('已看', 'Completed')}</option>
                    <option value="on_hold">{t('搁置', 'On hold')}</option>
                  </select>
                  <button disabled={busy === 'sync'} onClick={previewSync}>
                    <RefreshCw size={15} /> {t('同步预览', 'Preview sync')}
                  </button>
                </div>
              </div>

              {filteredTracked.length ? (
                <div className="list">
                  {filteredTracked.map((s) => {
                    const pct = s.total > 0 ? Math.min(100, Math.round((s.watched / s.total) * 100)) : 0
                    const local = filesForSeries(s)
                    return (
                      <div key={s.id} className="list-row">
                        <div style={{ flex: '1 1 220px', minWidth: 0 }}>
                          <div className="anime-title">{s.title}</div>
                          <div className="sub">
                            {s.watched} / {s.total || '?'} · {s.status}
                            {local ? ` · ${local.file_count} ${t('个本地文件', 'local file(s)')}` : ''}
                          </div>
                          <div className="progress-track"><div className="progress-fill" style={{ width: `${pct}%` }} /></div>
                        </div>
                        <div className="controls">
                          <button className="sm primary" disabled={busy === s.id} onClick={() => bump(s)}>+1</button>
                          <button className="sm" onClick={() => setDetailSeries(s)}>{t('详情', 'Details')}</button>
                          <button className="sm danger" onClick={() => openDeleteForSeries(s)}><Trash2 size={13} /> {t('删除', 'Remove')}</button>
                        </div>
                      </div>
                    )
                  })}
                </div>
              ) : (
                <div className="empty">{t('还没有追番记录，去「新番时间表」加入吧。', 'No tracked series yet. Add one from Schedule.')}</div>
              )}
            </section>
          )}

          {tab === 'library' && (
            <section className="card">
              <div className="card-head">
                <div>
                  <h2>{t('本地片库（只读扫描 + 唤起外部播放器）', 'Local library & external launcher')}</h2>
                  <p className="sub">{t('自动识别字幕组命名、检测缺集与重复集数；绝不私自移动或修改原视频', 'Parses fansub names, flags gaps/duplicates, and never touches original files unless asked')}</p>
                </div>
                <button disabled={busy === 'scan'} onClick={async () => {
                  setBusy('scan')
                  try {
                    const res = await apiPost<{ scanned: number }>('/api/library/scan')
                    await refreshBootstrap()
                    notify(t(`已扫描 ${res.scanned} 个视频文件`, `Scanned ${res.scanned} video file(s)`))
                  } catch (e) {
                    notify(e instanceof Error ? e.message : String(e), true)
                  } finally {
                    setBusy('')
                  }
                }}>
                  <RefreshCw size={15} /> {t('重新扫描', 'Rescan')}
                </button>
              </div>
              <div className="controls">
                <input
                  className="grow"
                  type="text"
                  placeholder={t('输入本地动漫文件夹绝对路径（例如 D:\\Anime）', 'Enter absolute anime folder path')}
                  value={newRoot}
                  onChange={(e) => setNewRoot(e.target.value)}
                />
                <button className="primary" onClick={async () => {
                  if (!newRoot.trim()) return
                  try {
                    const res = await apiPost<{ scanned: number }>('/api/roots', { path: newRoot.trim() })
                    setNewRoot('')
                    await refreshBootstrap()
                    notify(t(`已添加目录并识别 ${res.scanned} 个视频`, `Added root and indexed ${res.scanned} video(s)`))
                  } catch (e) {
                    notify(e instanceof Error ? e.message : String(e), true)
                  }
                }}>
                  <Plus size={15} /> {t('添加目录', 'Add folder')}
                </button>
              </div>

              {data?.roots.length ? (
                <div className="list">
                  {data.roots.map((r) => (
                    <div key={r.id} className="list-row">
                      <span className="mono">{r.path}</span>
                      <button className="sm" onClick={async () => {
                        await apiPost('/api/roots/remove', { id: r.id })
                        await refreshBootstrap()
                      }}>{t('取消挂载', 'Unlink')}</button>
                    </div>
                  ))}
                </div>
              ) : null}

              {data?.library.length ? (
                <div className="list">
                  {data.library.map((g) => (
                    <div key={g.series_key} className="list-row">
                      <div style={{ flex: '1 1 240px', minWidth: 0 }}>
                        <div className="anime-title">{g.series_title}</div>
                        <div className="sub">{g.file_count} files · {fmtSize(g.total_bytes)}</div>
                        {g.missing_episodes.length > 0 && (
                          <div className="warn-text">{t(`缺集：${g.missing_episodes.join(', ')}`, `Missing ep: ${g.missing_episodes.join(', ')}`)}</div>
                        )}
                        {g.duplicate_episodes.length > 0 && (
                          <div className="warn-text">{t(`重复集数：${g.duplicate_episodes.join(', ')}`, `Duplicate ep: ${g.duplicate_episodes.join(', ')}`)}</div>
                        )}
                      </div>
                      <div className="controls">
                        {g.files[0] && (
                          <>
                            <button className="sm primary" onClick={() => playFile('mpv', g.files[0].path)}><Play size={13} /> mpv</button>
                            <button className="sm" onClick={() => playFile('dandanplay', g.files[0].path)}>{t('弹弹play', 'dandanplay')}</button>
                          </>
                        )}
                        <button className="sm danger" onClick={() => openDeleteForGroup(g)}><Trash2 size={13} /> {t('清理', 'Clean')}</button>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty">{t('尚未添加本地视频目录。', 'No local video folders linked yet.')}</div>
              )}
            </section>
          )}

          {tab === 'settings' && (
            <section className="card">
              <div>
                <h2>{t('API、钥匙串与播放器设置（零服务器）', 'APIs, OS keychain & players')}</h2>
                <p className="sub">{t(`凭据后端：${data?.keychain.backend || 'unknown'}（JSON 备份永不含任何 Token）`, `Keychain backend: ${data?.keychain.backend || 'unknown'} (backups never include tokens)`)}</p>
              </div>
              <div className="settings-grid">
                <div className="setting-box">
                  <h3>Bangumi API v0 Token</h3>
                  <div className="sub">{bgmConnected ? t('已连接', 'Connected') : t('未连接（也可设环境变量 BANGUMI_ACCESS_TOKEN）', 'Not connected (or set BANGUMI_ACCESS_TOKEN)')}</div>
                  <input type="password" placeholder="Access Token" value={bgmToken} onChange={(e) => setBgmToken(e.target.value)} />
                  <div className="controls">
                    <button className="sm primary" disabled={busy === 'tok-bangumi'} onClick={() => saveToken('bangumi', bgmToken)}>{t('存入钥匙串 / 清除', 'Save / Clear')}</button>
                    <button className="sm" disabled={!bgmConnected} onClick={() => testToken('bangumi')}>{t('测试连接', 'Test')}</button>
                  </div>
                </div>
                <div className="setting-box">
                  <h3>AniList GraphQL Token</h3>
                  <div className="sub">{alConnected ? t('已连接', 'Connected') : t('未连接（也可设环境变量 ANILIST_ACCESS_TOKEN）', 'Not connected (or set ANILIST_ACCESS_TOKEN)')}</div>
                  <input type="password" placeholder="Access Token" value={alToken} onChange={(e) => setAlToken(e.target.value)} />
                  <div className="controls">
                    <button className="sm primary" disabled={busy === 'tok-anilist'} onClick={() => saveToken('anilist', alToken)}>{t('存入钥匙串 / 清除', 'Save / Clear')}</button>
                    <button className="sm" disabled={!alConnected} onClick={() => testToken('anilist')}>{t('测试连接', 'Test')}</button>
                  </div>
                </div>
              </div>
              <div className="setting-box">
                <h3>{t('外部播放器与 Anime4K 着色器', 'External players & Anime4K shaders')}</h3>
                <label className="field">
                  mpv {t('路径（留空自动探测）', 'path (blank = auto-detect)')}
                  <input type="text" value={mpvPath} onChange={(e) => setMpvPath(e.target.value)} placeholder={data?.players.mpv_path || 'mpv'} />
                </label>
                <label className="field">
                  Anime4K GLSL {t('着色器参数', 'GLSL shader list')}
                  <input type="text" value={shaders} onChange={(e) => setShaders(e.target.value)} placeholder="~~/shaders/Anime4K_Upscale_CNN_x2_M.glsl" />
                </label>
                <label className="field">
                  {t('弹弹play 路径（留空自动探测）', 'dandanplay path (blank = auto-detect)')}
                  <input type="text" value={ddpPath} onChange={(e) => setDdpPath(e.target.value)} placeholder={data?.players.dandanplay_path || 'dandanplay'} />
                </label>
                <div className="controls">
                  <button className="primary sm" onClick={saveSettings}>{t('保存设置', 'Save settings')}</button>
                </div>
              </div>
              <div className="setting-box">
                <h3>{t('无密钥备份导入导出', 'Token-free backup')}</h3>
                <div className="controls">
                  <button className="sm" onClick={async () => {
                    const backup = await apiGet('/api/backup')
                    downloadJson('animedesk-backup.json', backup)
                    notify(t('已导出不含 Token 的备份 JSON', 'Exported token-free backup JSON'))
                  }}><Download size={14} /> {t('导出 JSON', 'Export JSON')}</button>
                  <button className="sm" onClick={() => importRef.current?.click()}><Upload size={14} /> {t('导入 JSON', 'Import JSON')}</button>
                  <input ref={importRef} hidden type="file" accept=".json,application/json" onChange={async (e) => {
                    const file = e.target.files?.[0]
                    e.target.value = ''
                    if (!file) return
                    try {
                      const parsed = JSON.parse(await file.text())
                      const res = await apiPost<{ added: number; updated: number; unchanged: number }>('/api/backup/import', { data: parsed, dry_run: false })
                      await refreshBootstrap()
                      notify(t(`导入完成：新增 ${res.added}，更新 ${res.updated}，未变 ${res.unchanged}`, `Imported: +${res.added}, updated ${res.updated}, unchanged ${res.unchanged}`))
                    } catch (err) {
                      notify(err instanceof Error ? err.message : String(err), true)
                    }
                  }} />
                </div>
              </div>
            </section>
          )}
        </main>
      </div>

      {/* Detail Modal */}
      {detailSeries && (
        <div className="backdrop" onClick={(e) => { if (e.target === e.currentTarget) setDetailSeries(null) }}>
          <div className="modal">
            <div className="row-between">
              <h3>{detailSeries.title}</h3>
              <button className="sm" onClick={() => setDetailSeries(null)}><X size={14} /></button>
            </div>
            <div className="sub">
              {detailSeries.title_orig} · {detailSeries.watched}/{detailSeries.total || '?'} · BGM #{detailSeries.bgm_id || '—'} · AL #{detailSeries.anilist_id || '—'}
            </div>
            <div className="sites">
              {detailSeries.onair.map((s) => (
                <button key={s.url} className="site-chip" onClick={() => openUrl(s.url, s.title)}>
                  <ExternalLink size={12} /> {s.title}
                </button>
              ))}
            </div>
            <div>
              <div className="sub" style={{ marginBottom: 6 }}>{t('已关联本地文件', 'Linked local files')}</div>
              {(() => {
                const grp = filesForSeries(detailSeries)
                if (!grp?.files.length) return <div className="empty">{t('尚未关联本地文件', 'No local files matched')}</div>
                return (
                  <div className="list">
                    {grp.files.map((f) => (
                      <div key={f.id} className="list-row">
                        <span className="mono">{f.episode ? `E${String(f.episode).padStart(2, '0')} ` : ''}{f.path.split(/[/\\]/).pop()}</span>
                        <div className="controls">
                          <span className="sub">{fmtSize(f.size_bytes)}</span>
                          <button className="sm" onClick={() => playFile('mpv', f.path)}><Play size={12} /> mpv</button>
                        </div>
                      </div>
                    ))}
                  </div>
                )
              })()}
            </div>
            <div className="row-between">
              <button className="primary sm" onClick={() => bump(detailSeries)}>+1 {t('集', 'ep')}</button>
              <button className="danger sm" onClick={() => openDeleteForSeries(detailSeries)}><Trash2 size={13} /> {t('移除 / 删除…', 'Remove / Delete…')}</button>
            </div>
          </div>
        </div>
      )}

      {/* Safe Delete Confirmation Modal */}
      {deleteTarget && (
        <div className="backdrop" onClick={(e) => { if (e.target === e.currentTarget) setDeleteTarget(null) }}>
          <div className="modal sm-modal" role="dialog" aria-modal="true" aria-label={t('移除 / 删除确认', 'Confirm removal')}>
            <div className="row-between">
              <h3>{t('移除 / 删除确认', 'Confirm removal')}</h3>
              <button className="sm" onClick={() => setDeleteTarget(null)}><X size={14} /></button>
            </div>
            <div className="sub">{deleteTarget.title} · {deleteTarget.subtitle}</div>
            <label className="check-card">
              <input type="checkbox" checked disabled />
              <div>
                <strong>{t('从本机追番列表移除（默认）', 'Remove from local tracking list (default)')}</strong>
                <span>{t('仅删除本机 SQLite 索引记录，不影响硬盘文件和云端收藏。', 'Removes only the local SQLite record.')}</span>
              </div>
            </label>
            <label className={`check-card ${!(deleteTarget.bgm_id || deleteTarget.anilist_id) ? 'disabled' : ''}`}>
              <input type="checkbox" checked={optCloud} disabled={!(deleteTarget.bgm_id || deleteTarget.anilist_id)} onChange={(e) => setOptCloud(e.target.checked)} />
              <div>
                <strong>{t('同步取消云端收藏（默认不勾）', 'Also update/remove cloud entry (unchecked by default)')}</strong>
                <span>{t('Bangumi 将标为“抛弃”，AniList 将删除对应条目。', 'Bangumi marks Dropped; AniList deletes the list entry.')}</span>
              </div>
            </label>
            <label className={`check-card danger-box ${!deleteTarget.file_count ? 'disabled' : ''}`}>
              <input type="checkbox" checked={optDisk} disabled={!deleteTarget.file_count} onChange={(e) => setOptDisk(e.target.checked)} />
              <div>
                <strong style={{ color: 'var(--danger)' }}>{t('将本地视频移入系统回收站（默认不勾）', 'Move local files to OS Trash (unchecked by default)')}</strong>
                <span>{deleteTarget.file_count ? `${deleteTarget.file_count} file(s) · ${fmtSize(deleteTarget.total_bytes)}` : t('未关联本地文件', 'No linked local files')}</span>
              </div>
            </label>
            <div className="notice">{t('绝不执行静默永久删除；硬盘文件只调用系统回收站。', 'No silent permanent deletion; disk files only go to OS Trash / Recycle Bin.')}</div>
            <div className="controls" style={{ justifyContent: 'flex-end' }}>
              <button onClick={() => setDeleteTarget(null)}>{t('取消', 'Cancel')}</button>
              <button className="danger-solid" disabled={busy === 'delete'} onClick={confirmDelete}>{t('确认执行', 'Confirm')}</button>
            </div>
          </div>
        </div>
      )}

      {/* Sync Diff Preview Modal */}
      {syncPlan && (
        <div className="backdrop" onClick={(e) => { if (e.target === e.currentTarget) setSyncPlan(null) }}>
          <div className="modal">
            <div className="row-between">
              <h3>{t('Bangumi ↔ AniList 同步差异预览', 'Sync diff preview')}</h3>
              <button className="sm" onClick={() => setSyncPlan(null)}><X size={14} /></button>
            </div>
            <div className="list">
              {syncPlan.map((step) => (
                <div key={step.id} className="list-row">
                  <div>
                    <div className="anime-title">{step.title}</div>
                    <div className="sub">
                      Local {step.local_watched} · BGM {step.bgm_watched ?? '—'} · AL {step.anilist_watched ?? '—'} → {step.target_watched} ({step.action})
                    </div>
                  </div>
                  <span className="pill">{step.writes.length ? step.writes.join(' + ') : t('无变更', 'No-op')}</span>
                </div>
              ))}
            </div>
            <div className="controls" style={{ justifyContent: 'flex-end' }}>
              <button onClick={() => setSyncPlan(null)}>{t('取消', 'Cancel')}</button>
              <button className="primary" disabled={busy === 'sync-apply' || !syncPlan.some((s) => s.action === 'sync')} onClick={applySync}>
                {t('确认同步', 'Apply sync')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
