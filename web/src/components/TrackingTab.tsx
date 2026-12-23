import { useMemo, useState } from 'react'
import { Calendar, RefreshCw, Trash2 } from 'lucide-react'
import { statusLabel } from '../api'
import type { LibraryGroup, TrackedSeries } from '../types'

interface Props {
  tracked: TrackedSeries[]
  library: LibraryGroup[]
  en: boolean
  busy: string
  onPreviewSync: () => void
  onBump: (series: TrackedSeries) => void
  onOpenDetails: (series: TrackedSeries) => void
  onOpenDelete: (series: TrackedSeries) => void
  onGoSchedule: () => void
}

export function TrackingTab({
  tracked,
  library,
  en,
  busy,
  onPreviewSync,
  onBump,
  onOpenDetails,
  onOpenDelete,
  onGoSchedule,
}: Props) {
  const t = (zh: string, english: string) => (en ? english : zh)
  const [statusFilter, setStatusFilter] = useState('all')

  const filtered = useMemo(
    () => tracked.filter((item) => statusFilter === 'all' || item.status === statusFilter),
    [tracked, statusFilter],
  )

  const localByTrackedId = useMemo(() => {
    const map = new Map<string, LibraryGroup>()
    for (const g of library) {
      if (g.tracked_id) map.set(g.tracked_id, g)
    }
    return map
  }, [library])

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>{t('我的追番（Bangumi ↔ AniList 双向同步）', 'Tracking & cloud sync')}</h2>
          <p className="sub">
            {t('点「同步预览」先看差异再写入云端；点「删除」可分别决定本地记录、云端与硬盘文件', 'Preview diffs before writing to cloud APIs; Delete separates list record, cloud & disk files')}
          </p>
        </div>
        <div className="controls">
          <select aria-label={t('按状态筛选', 'Filter by status')} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">{t('全部状态', 'All statuses')}</option>
            <option value="watching">{t('在看', 'Watching')}</option>
            <option value="planned">{t('想看', 'Planned')}</option>
            <option value="completed">{t('已看', 'Completed')}</option>
            <option value="on_hold">{t('搁置', 'On hold')}</option>
            <option value="dropped">{t('抛弃', 'Dropped')}</option>
          </select>
          <button disabled={busy === 'sync'} onClick={onPreviewSync}>
            <RefreshCw size={15} className={busy === 'sync' ? 'spin' : ''} />
            {busy === 'sync' ? t('拉取差异…', 'Checking…') : t('同步预览', 'Preview sync')}
          </button>
        </div>
      </div>

      {filtered.length ? (
        <div className="list">
          {filtered.map((s) => {
            const pct = s.total > 0 ? Math.min(100, Math.round((s.watched / s.total) * 100)) : 0
            const local = localByTrackedId.get(s.id)
            const hasGap = Boolean(local?.missing_episodes.length)
            const hasDup = Boolean(local?.duplicate_episodes.length)
            return (
              <div key={s.id} className="list-row">
                <div className="row-main">
                  <div className="row-title-line">
                    <span className="anime-title">{s.title}</span>
                    <span className={`badge ${s.status === 'completed' ? 'ok' : s.status === 'dropped' ? 'danger' : ''}`}>
                      {statusLabel(s.status, en)}
                    </span>
                    {local && (
                      <span className={`badge ${hasGap || hasDup ? 'warn' : 'ok'}`}>
                        {t(`本地 ${local.file_count} 集`, `${local.file_count} local`)}
                        {hasGap ? t(' · 缺集', ' · gap') : ''}
                        {hasDup ? t(' · 重复', ' · dup') : ''}
                      </span>
                    )}
                  </div>
                  <div className="sub">
                    {s.watched} / {s.total || '?'}
                    {s.bgm_id ? ` · BGM #${s.bgm_id}` : ''}
                    {s.anilist_id ? ` · AL #${s.anilist_id}` : ''}
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${pct}%` }} />
                  </div>
                </div>
                <div className="controls">
                  <button className="sm primary" disabled={busy === s.id || (s.total > 0 && s.watched >= s.total)} onClick={() => onBump(s)}>
                    +1
                  </button>
                  <button className="sm" onClick={() => onOpenDetails(s)}>{t('详情', 'Details')}</button>
                  <button className="sm danger" onClick={() => onOpenDelete(s)}>
                    <Trash2 size={13} /> {t('删除', 'Remove')}
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      ) : (
        <div className="empty">
          <p>
            {tracked.length
              ? t('当前筛选状态下没有番剧。', 'No series match this status filter.')
              : t('还没有追番记录，去「新番时间表」挑几部开始追吧。', 'No tracked series yet. Pick one from Schedule.')}
          </p>
          {tracked.length ? (
            <button className="sm" onClick={() => setStatusFilter('all')}>{t('显示全部', 'Show all')}</button>
          ) : (
            <button className="sm primary" onClick={onGoSchedule}><Calendar size={14} /> {t('浏览新番时间表', 'Open Schedule')}</button>
          )}
        </div>
      )}
    </section>
  )
}
