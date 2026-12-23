import { ExternalLink, Play, Trash2, X } from 'lucide-react'
import { fmtSize, statusLabel } from '../api'
import type { LibraryGroup, TrackedSeries } from '../types'

interface Props {
  series: TrackedSeries
  localGroup?: LibraryGroup
  en: boolean
  busy: string
  onClose: () => void
  onOpenUrl: (url: string, label: string) => void
  onPlay: (player: 'mpv' | 'dandanplay', path: string) => void
  onBump: (series: TrackedSeries) => void
  onOpenDelete: (series: TrackedSeries) => void
}

export function SeriesDetailModal({
  series,
  localGroup,
  en,
  busy,
  onClose,
  onOpenUrl,
  onPlay,
  onBump,
  onOpenDelete,
}: Props) {
  const t = (zh: string, english: string) => (en ? english : zh)

  return (
    <div className="backdrop" onClick={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={series.title}>
        <div className="row-between">
          <h3>{series.title}</h3>
          <button className="sm" aria-label={t('关闭', 'Close')} onClick={onClose}><X size={14} /></button>
        </div>
        <div className="sub">
          {series.title_orig ? `${series.title_orig} · ` : ''}
          {statusLabel(series.status, en)} · {series.watched}/{series.total || '?'} · BGM #{series.bgm_id || '—'} · AL #{series.anilist_id || '—'}
        </div>

        {series.onair.length > 0 && (
          <div className="sites">
            {series.onair.map((s) => (
              <button key={s.url} className="site-chip" onClick={() => onOpenUrl(s.url, s.title)}>
                <ExternalLink size={12} /> {s.title}
              </button>
            ))}
          </div>
        )}

        <div>
          <div className="sub" style={{ marginBottom: 6 }}>{t('已关联本地文件', 'Linked local files')}</div>
          {localGroup?.files.length ? (
            <div className="list">
              {localGroup.files.map((f) => (
                <div key={f.id} className="list-row">
                  <span className="mono">{f.episode ? `E${String(f.episode).padStart(2, '0')} ` : ''}{f.path.split(/[/\\]/).pop()}</span>
                  <div className="controls">
                    <span className="sub">{fmtSize(f.size_bytes)}</span>
                    <button className="sm" onClick={() => onPlay('mpv', f.path)}><Play size={12} /> mpv</button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty">{t('尚未关联本地文件', 'No local files matched')}</div>
          )}
        </div>

        <div className="row-between">
          <button className="primary sm" disabled={busy === series.id || (series.total > 0 && series.watched >= series.total)} onClick={() => onBump(series)}>
            +1 {t('集', 'ep')}
          </button>
          <button className="danger sm" onClick={() => onOpenDelete(series)}>
            <Trash2 size={13} /> {t('移除 / 删除…', 'Remove / Delete…')}
          </button>
        </div>
      </div>
    </div>
  )
}
