import { useState } from 'react'
import { FolderOpen, Play, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { fmtSize } from '../api'
import type { LibraryGroup, LibraryRoot, PlayerStatus } from '../types'

interface Props {
  roots: LibraryRoot[]
  library: LibraryGroup[]
  players: PlayerStatus
  en: boolean
  busy: string
  onScan: () => void
  onAddRoot: (path: string) => Promise<boolean>
  onRemoveRoot: (rootId: string) => void
  onPlay: (player: 'mpv' | 'dandanplay', path: string) => void
  onOpenDelete: (group: LibraryGroup) => void
  onGoSettings: () => void
}

export function LibraryTab({
  roots,
  library,
  players,
  en,
  busy,
  onScan,
  onAddRoot,
  onRemoveRoot,
  onPlay,
  onOpenDelete,
  onGoSettings,
}: Props) {
  const t = (zh: string, english: string) => (en ? english : zh)
  const [newRoot, setNewRoot] = useState('')
  const anyPlayer = players.mpv_found || players.dandanplay_found

  async function submitRoot() {
    const trimmed = newRoot.trim()
    if (!trimmed) return
    const ok = await onAddRoot(trimmed)
    if (ok) setNewRoot('')
  }

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>{t('本地片库（只读扫描 + 安全唤起播放）', 'Local library & external launcher')}</h2>
          <p className="sub">
            {t('自动识别字幕组命名、检测缺集与重复集数；绝不私自移动或修改原视频', 'Parses fansub names, flags gaps/duplicates, never touches originals unless asked')}
          </p>
        </div>
        <button disabled={busy === 'scan' || !roots.length} onClick={onScan}>
          <RefreshCw size={15} className={busy === 'scan' ? 'spin' : ''} />
          {busy === 'scan' ? t('扫描中…', 'Scanning…') : t('重新扫描', 'Rescan')}
        </button>
      </div>

      {!anyPlayer && (
        <div className="notice row-between">
          <span>
            {t('尚未检测到 mpv 或弹弹play。请先安装任一播放器，或在设置页填写可执行文件路径。', 'No mpv or dandanplay detected. Install one or configure its path in Settings.')}
          </span>
          <button className="sm" onClick={onGoSettings}>{t('去设置路径', 'Configure')}</button>
        </div>
      )}

      <div className="controls">
        <input
          className="grow"
          type="text"
          placeholder={t('输入动漫文件夹绝对路径（如 D:\\Anime 或 ~/Videos/Anime）', 'Enter absolute anime folder path (e.g. D:\\Anime)')}
          value={newRoot}
          onChange={(e) => setNewRoot(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') void submitRoot() }}
        />
        <button className="primary" disabled={busy === 'add-root' || !newRoot.trim()} onClick={() => void submitRoot()}>
          <Plus size={15} /> {t('添加目录', 'Add folder')}
        </button>
      </div>

      {roots.length > 0 && (
        <div className="list">
          {roots.map((r) => (
            <div key={r.id} className="list-row">
              <span className="mono">{r.path}</span>
              <button className="sm" disabled={busy === `rm-root-${r.id}`} onClick={() => onRemoveRoot(r.id)}>
                {t('取消挂载', 'Unlink')}
              </button>
            </div>
          ))}
        </div>
      )}

      {library.length ? (
        <div className="list">
          {library.map((g) => {
            const hasGap = g.missing_episodes.length > 0
            const hasDup = g.duplicate_episodes.length > 0
            return (
              <div key={g.series_key} className="list-row">
                <div className="row-main">
                  <div className="row-title-line">
                    <span className="anime-title">{g.series_title}</span>
                    {!hasGap && !hasDup && (
                      <span className="badge ok">{t('可播放', 'Ready')}</span>
                    )}
                    {hasGap && (
                      <span className="badge warn">
                        {t(`缺集 ${g.missing_episodes.length}`, `Missing ${g.missing_episodes.length}`)}
                      </span>
                    )}
                    {hasDup && (
                      <span className="badge warn">
                        {t(`重复 ${g.duplicate_episodes.length}`, `Duplicate ${g.duplicate_episodes.length}`)}
                      </span>
                    )}
                  </div>
                  <div className="sub">{g.file_count} {t('个文件', 'file(s)')} · {fmtSize(g.total_bytes)}</div>
                  {hasGap && (
                    <div className="warn-text">
                      {t(`缺少集数：${g.missing_episodes.join(', ')}`, `Missing episodes: ${g.missing_episodes.join(', ')}`)}
                    </div>
                  )}
                  {hasDup && (
                    <div className="warn-text">
                      {t(`重复集数：${g.duplicate_episodes.join(', ')}`, `Duplicate episodes: ${g.duplicate_episodes.join(', ')}`)}
                    </div>
                  )}
                </div>
                <div className="controls">
                  {g.files[0] && (
                    <>
                      <button className="sm primary" onClick={() => onPlay('mpv', g.files[0].path)}>
                        <Play size={13} /> mpv
                      </button>
                      <button className="sm" onClick={() => onPlay('dandanplay', g.files[0].path)}>
                        {t('弹弹play', 'dandanplay')}
                      </button>
                    </>
                  )}
                  <button className="sm danger" onClick={() => onOpenDelete(g)}>
                    <Trash2 size={13} /> {t('清理', 'Clean')}
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      ) : (
        <div className="empty">
          <FolderOpen size={20} className="txt-muted" />
          <p>
            {roots.length
              ? t('已挂载目录中暂未发现视频文件（支持 mkv/mp4/avi/webm）。', 'No video files found in linked folders yet.')
              : t('尚未添加本地视频目录。把你的番剧文件夹绝对路径粘贴到上方输入框即可扫描。', 'No local folders linked yet. Paste an anime folder path above to start scanning.')}
          </p>
        </div>
      )}
    </section>
  )
}
