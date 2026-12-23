import { useEffect, useState } from 'react'
import { X } from 'lucide-react'
import { fmtSize } from '../api'
import type { DeleteTarget } from '../types'

interface Props {
  target: DeleteTarget
  en: boolean
  busy: boolean
  onClose: () => void
  onConfirm: (opts: { removeCloud: boolean; trashFiles: boolean }) => void
}

export function SafeDeleteModal({ target, en, busy, onClose, onConfirm }: Props) {
  const t = (zh: string, english: string) => (en ? english : zh)
  const [optCloud, setOptCloud] = useState(false)
  const [optDisk, setOptDisk] = useState(false)

  useEffect(() => {
    setOptCloud(false)
    setOptDisk(false)
  }, [target.id, target.series_key])

  const hasCloud = Boolean(target.bgm_id || target.anilist_id)
  const hasFiles = target.file_count > 0

  return (
    <div className="backdrop" onClick={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="modal sm-modal" role="dialog" aria-modal="true" aria-label={t('移除 / 删除确认', 'Confirm removal')}>
        <div className="row-between">
          <h3>{t('移除 / 删除确认', 'Confirm removal')}</h3>
          <button className="sm" aria-label={t('关闭', 'Close')} onClick={onClose}><X size={14} /></button>
        </div>
        <div className="sub">{target.title} · {target.subtitle}</div>

        <label className="check-card">
          <input type="checkbox" checked disabled />
          <div>
            <strong>{t('从本机追番列表移除（默认）', 'Remove from local tracking list (default)')}</strong>
            <span>{t('仅删除本机 SQLite 索引记录，不影响硬盘文件和云端收藏。', 'Removes only the local SQLite record.')}</span>
          </div>
        </label>

        <label className={`check-card ${!hasCloud ? 'disabled' : ''}`}>
          <input type="checkbox" checked={optCloud} disabled={!hasCloud} onChange={(e) => setOptCloud(e.target.checked)} />
          <div>
            <strong>{t('同步取消云端收藏（默认不勾）', 'Also update/remove cloud entry (unchecked by default)')}</strong>
            <span>{t('Bangumi 将标为“抛弃”，AniList 将删除对应条目。', 'Bangumi marks Dropped; AniList deletes the list entry.')}</span>
          </div>
        </label>

        <label className={`check-card danger-box ${!hasFiles ? 'disabled' : ''}`}>
          <input type="checkbox" checked={optDisk} disabled={!hasFiles} onChange={(e) => setOptDisk(e.target.checked)} />
          <div>
            <strong className="txt-danger">{t('将本地视频移入系统回收站（默认不勾）', 'Move local files to OS Trash (unchecked by default)')}</strong>
            <span>{hasFiles ? `${target.file_count} file(s) · ${fmtSize(target.total_bytes)}` : t('未关联本地文件', 'No linked local files')}</span>
          </div>
        </label>

        <div className="notice">
          {t('绝不执行静默永久删除；硬盘文件只会移入系统回收站。', 'No silent permanent deletion; disk files only go to OS Trash / Recycle Bin.')}
        </div>

        <div className="controls" style={{ justifyContent: 'flex-end' }}>
          <button onClick={onClose}>{t('取消', 'Cancel')}</button>
          <button
            className="danger-solid"
            disabled={busy}
            onClick={() => onConfirm({ removeCloud: optCloud, trashFiles: optDisk })}
          >
            {busy ? t('执行中…', 'Working…') : t('确认执行', 'Confirm')}
          </button>
        </div>
      </div>
    </div>
  )
}
