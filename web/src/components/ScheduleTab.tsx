import { useMemo, useState } from 'react'
import { Check, ExternalLink, Plus, RefreshCw } from 'lucide-react'
import type { ScheduleItem, TrackedSeries } from '../types'

const PAGE_SIZE = 40
const WEEKDAYS_ZH = ['全部', '周一', '周二', '周三', '周四', '周五', '周六', '周日']
const WEEKDAYS_EN = ['All', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

interface Props {
  source: string
  items: ScheduleItem[]
  tracked: TrackedSeries[]
  en: boolean
  busy: string
  onRefresh: () => void
  onOpenUrl: (url: string, label: string) => void
  onAdd: (item: ScheduleItem) => void
}

export function ScheduleTab({ source, items, tracked, en, busy, onRefresh, onOpenUrl, onAdd }: Props) {
  const t = (zh: string, english: string) => (en ? english : zh)
  const [weekday, setWeekday] = useState(0)
  const [query, setQuery] = useState('')
  const [onlyOnair, setOnlyOnair] = useState(false)
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE)

  const weekdays = en ? WEEKDAYS_EN : WEEKDAYS_ZH

  const trackedIds = useMemo(() => {
    const bgm = new Set<number>()
    const al = new Set<number>()
    const titles = new Set<string>()
    for (const s of tracked) {
      if (s.bgm_id) bgm.add(s.bgm_id)
      if (s.anilist_id) al.add(s.anilist_id)
      titles.add(s.title.trim().toLowerCase())
    }
    return { bgm, al, titles }
  }, [tracked])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return items.filter((item) => {
      if (weekday && item.weekday !== weekday) return false
      if (onlyOnair && !item.onair.length) return false
      if (q) {
        const hay = `${item.title} ${item.title_orig} ${item.title_en}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [items, weekday, query, onlyOnair])

  const isTracked = (item: ScheduleItem) =>
    Boolean(
      (item.ids.bangumi && trackedIds.bgm.has(item.ids.bangumi)) ||
      (item.ids.anilist && trackedIds.al.has(item.ids.anilist)) ||
      trackedIds.titles.has(item.title.trim().toLowerCase()),
    )

  const visibleItems = filtered.slice(0, visibleCount)
  const remaining = filtered.length - visibleItems.length

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>{t('新番时间表与正版入口', 'On-air schedule & official links')}</h2>
          <p className="sub">
            {t('仅收录 bangumi-data 正版播出（onair）与资料 ID，已自动排除所有 BT/下载站', 'Official bangumi-data on-air links & IDs only (resource/BT sites excluded)')}
          </p>
        </div>
        <button className="primary" disabled={busy === 'schedule'} onClick={onRefresh}>
          <RefreshCw size={15} className={busy === 'schedule' ? 'spin' : ''} />
          {busy === 'schedule' ? t('正在刷新…', 'Refreshing…') : t('刷新新番表', 'Refresh schedule')}
        </button>
      </div>

      {source === 'demo' && (
        <div className="notice">
          {t('当前展示内置离线示例数据。点击上方「刷新新番表」即可下载真实 bangumi-data 到本地缓存。', 'Showing offline demo entries. Click Refresh schedule above to cache live bangumi-data locally.')}
        </div>
      )}

      <div className="controls">
        <input
          className="grow"
          type="search"
          placeholder={t('搜索番名 / 原名 / 英文名', 'Search title / original / English')}
          value={query}
          onChange={(e) => { setQuery(e.target.value); setVisibleCount(PAGE_SIZE) }}
        />
        <label className="inline-check">
          <input type="checkbox" checked={onlyOnair} onChange={(e) => { setOnlyOnair(e.target.checked); setVisibleCount(PAGE_SIZE) }} />
          {t('仅看有正版链接', 'Official links only')}
        </label>
      </div>

      <div className="days">
        {weekdays.map((w, i) => (
          <button key={w} className={`sm ${weekday === i ? 'active' : ''}`} onClick={() => { setWeekday(i); setVisibleCount(PAGE_SIZE) }}>
            {w}
          </button>
        ))}
      </div>

      <div className="grid2">
        {visibleItems.map((item) => {
          const already = isTracked(item)
          return (
            <article key={item.key} className="anime-card">
              <div className="poster">{item.title.slice(0, 1)}</div>
              <div className="anime-info">
                <div className="row-between">
                  <span className="anime-title">{item.title}</span>
                  <span className="sub">{item.weekday ? `${weekdays[item.weekday]} ${item.time_cst}` : item.season}</span>
                </div>
                {item.title_orig && item.title_orig !== item.title && <div className="sub">{item.title_orig}</div>}
                <div className="sites">
                  {item.onair.slice(0, 4).map((s) => (
                    <button key={`${s.site}-${s.url}`} className="site-chip" onClick={() => onOpenUrl(s.url, s.title)}>
                      <ExternalLink size={12} /> {s.title}
                    </button>
                  ))}
                  {!item.onair.length && <span className="sub">{t('暂无正版链接', 'No official link listed')}</span>}
                </div>
                <div className="row-between">
                  <span className="sub">BGM #{item.ids.bangumi || '—'} · AL #{item.ids.anilist || '—'}</span>
                  <button
                    className={`sm ${already ? '' : 'primary'}`}
                    disabled={busy === 'add' || already}
                    onClick={() => onAdd(item)}
                  >
                    {already ? <><Check size={13} /> {t('已追', 'Tracked')}</> : <><Plus size={13} /> {t('加入追番', 'Track')}</>}
                  </button>
                </div>
              </div>
            </article>
          )
        })}
      </div>

      {filtered.length > 0 && (
        <div className="row-between">
          <span className="sub">
            {t(
              `共 ${filtered.length} 条，当前显示 ${visibleItems.length} 条`,
              `Showing ${visibleItems.length} of ${filtered.length}`,
            )}
          </span>
          {remaining > 0 && (
            <button
              type="button"
              className="sm"
              onClick={() => setVisibleCount((c) => c + PAGE_SIZE)}
            >
              {t(
                `显示更多（+${Math.min(PAGE_SIZE, remaining)}）`,
                `Show more (+${Math.min(PAGE_SIZE, remaining)})`,
              )}
            </button>
          )}
        </div>
      )}

      {!filtered.length && (
        <div className="empty">
          <p>{t('没有匹配的番剧，试试清空搜索词或切换星期筛选。', 'No matching titles. Clear the search or pick another weekday.')}</p>
          {(query || weekday !== 0 || onlyOnair) && (
            <button className="sm" onClick={() => { setQuery(''); setWeekday(0); setOnlyOnair(false); setVisibleCount(PAGE_SIZE) }}>
              {t('重置筛选', 'Reset filters')}
            </button>
          )}
        </div>
      )}
    </section>
  )
}
