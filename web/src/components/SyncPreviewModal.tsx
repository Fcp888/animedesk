import { X } from 'lucide-react'
import { statusLabel } from '../api'
import type { SyncAction } from '../types'

interface Props {
  plan: SyncAction[]
  strategy: 'max_progress' | 'local_wins'
  connected: { bangumi: boolean; anilist: boolean }
  en: boolean
  busy: string
  onStrategyChange: (strategy: 'max_progress' | 'local_wins') => void
  onGoSettings: () => void
  onClose: () => void
  onApply: () => void
}

export function SyncPreviewModal({
  plan,
  strategy,
  connected,
  en,
  busy,
  onStrategyChange,
  onGoSettings,
  onClose,
  onApply,
}: Props) {
  const t = (zh: string, english: string) => (en ? english : zh)
  const writeCount = plan.filter((s) => s.action === 'sync').length
  const anyConnected = connected.bangumi || connected.anilist

  return (
    <div className="backdrop" onClick={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={t('同步差异预览', 'Sync diff preview')}>
        <div className="row-between">
          <h3>{t('Bangumi ↔ AniList 同步差异预览', 'Sync diff preview')}</h3>
          <button className="sm" aria-label={t('关闭', 'Close')} onClick={onClose}><X size={14} /></button>
        </div>

        <div className="row-between">
          <div className="controls">
            <span className={`badge ${connected.bangumi ? 'ok' : ''}`}>Bangumi {connected.bangumi ? '●' : '○'}</span>
            <span className={`badge ${connected.anilist ? 'ok' : ''}`}>AniList {connected.anilist ? '●' : '○'}</span>
          </div>
          <label className="inline-check">
            <span>{t('冲突策略', 'Strategy')}</span>
            <select
              value={strategy}
              disabled={busy === 'sync'}
              onChange={(e) => onStrategyChange(e.target.value as 'max_progress' | 'local_wins')}
            >
              <option value="max_progress">{t('取更大集数', 'Max progress')}</option>
              <option value="local_wins">{t('以本机为准', 'Local wins')}</option>
            </select>
          </label>
        </div>

        {!anyConnected && (
          <div className="notice row-between">
            <span>{t('当前未连接 Bangumi 或 AniList 账号，仅展示本地差异。', 'Neither Bangumi nor AniList is connected yet; showing local plan only.')}</span>
            <button className="sm" onClick={() => { onClose(); onGoSettings() }}>{t('去连接账号', 'Connect')}</button>
          </div>
        )}

        {plan.length ? (
          <div className="list">
            {plan.map((step) => (
              <div key={step.id} className="list-row">
                <div className="row-main">
                  <div className="anime-title">{step.title}</div>
                  <div className="sub">
                    {t('本机', 'Local')} {step.local_watched} · BGM {step.bgm_watched ?? '—'} · AL {step.anilist_watched ?? '—'} → {step.target_watched} ({statusLabel(step.target_status, en)})
                  </div>
                </div>
                <span className={`badge ${step.action === 'sync' ? 'ok' : step.action === 'unmapped' ? 'warn' : ''}`}>
                  {step.action === 'unmapped'
                    ? t('未绑定 ID', 'Unmapped')
                    : step.writes.length
                      ? step.writes.join(' + ')
                      : t('已一致', 'In sync')}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <div className="empty">{t('追番列表为空，暂无可同步条目。', 'No tracked series to sync.')}</div>
        )}

        <div className="controls" style={{ justifyContent: 'flex-end' }}>
          <button onClick={onClose}>{t('取消', 'Cancel')}</button>
          <button className="primary" disabled={busy === 'sync-apply' || busy === 'sync' || writeCount === 0} onClick={onApply}>
            {busy === 'sync-apply'
              ? t('正在同步…', 'Syncing…')
              : t(`确认同步（${writeCount} 条）`, `Apply sync (${writeCount})`)}
          </button>
        </div>
      </div>
    </div>
  )
}
