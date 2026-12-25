import { useState } from 'react'
import { CheckCircle2, ChevronDown, ChevronUp, FolderOpen, KeyRound, PlayCircle, RefreshCw } from 'lucide-react'
import type { BootstrapData, Tab } from '../types'

interface Props {
  data: BootstrapData
  en: boolean
  busy: string
  onNavigate: (tab: Tab) => void
  onRefreshSchedule: () => void
}

export function StatusStrip({ data, en, busy, onNavigate, onRefreshSchedule }: Props) {
  const t = (zh: string, english: string) => (en ? english : zh)
  const bgmOk = data.keychain.accounts.bangumi.connected
  const alOk = data.keychain.accounts.anilist.connected
  const tokenCount = Number(bgmOk) + Number(alOk)
  const liveFeed = data.schedule.source !== 'demo'
  const rootCount = data.roots.length
  const anyPlayer = data.players.mpv_found || data.players.dandanplay_found
  const allReady = liveFeed && rootCount > 0 && anyPlayer

  const [collapsed, setCollapsed] = useState(allReady)

  const cards = [
    {
      key: 'feed',
      ok: liveFeed,
      optional: false,
      icon: RefreshCw,
      title: t('新番表', 'Schedule'),
      status: liveFeed
        ? t(`实时缓存 · ${data.schedule.total} 条`, `Live · ${data.schedule.total}`)
        : t('离线示例', 'Demo data'),
      hint: liveFeed
        ? t('点此可刷新最新正版表', 'Click to refresh feed')
        : t('点此联网拉取新番表', 'Click to fetch live feed'),
      onClick: onRefreshSchedule,
      disabled: busy === 'schedule',
    },
    {
      key: 'tokens',
      ok: true,
      optional: true,
      icon: KeyRound,
      title: t('云端账号', 'Sync tokens'),
      status: tokenCount === 2
        ? t('已连 2/2', '2/2 linked')
        : tokenCount === 1
          ? t('已连 1/2', '1/2 linked')
          : t('未连接（可选）', 'Not linked (optional)'),
      hint: tokenCount === 2
        ? 'Bangumi + AniList'
        : t('可选：设置页填入 Token 开启云同步', 'Optional: add token in Settings to sync'),
      onClick: () => onNavigate('settings'),
      disabled: false,
    },
    {
      key: 'library',
      ok: rootCount > 0,
      optional: false,
      icon: FolderOpen,
      title: t('本地片库', 'Local folder'),
      status: rootCount > 0 ? t(`${rootCount} 个目录`, `${rootCount} folder(s)`) : t('未配置', 'Not set'),
      hint: rootCount > 0
        ? t(`已索引 ${data.library.length} 部番`, `${data.library.length} series indexed`)
        : t('去添加放动漫的文件夹', 'Add your anime folder'),
      onClick: () => onNavigate('library'),
      disabled: false,
    },
    {
      key: 'players',
      ok: anyPlayer,
      optional: false,
      icon: PlayCircle,
      title: t('外部播放器', 'Players'),
      status: anyPlayer
        ? [data.players.mpv_found ? 'mpv' : '', data.players.dandanplay_found ? t('弹弹play', 'dandanplay') : '']
            .filter(Boolean)
            .join(' + ')
        : t('未检测到', 'Not detected'),
      hint: anyPlayer
        ? t('可一键安全唤起播放', 'Ready to launch safely')
        : t('装 mpv 或在设置填路径', 'Install mpv or set path'),
      onClick: () => onNavigate('settings'),
      disabled: false,
    },
  ]

  const requiredCards = cards.filter((c) => !c.optional)
  const readyCount = requiredCards.filter((c) => c.ok).length

  return (
    <section className="status-wrap" aria-label={t('快速开始状态', 'Quick-start status')}>
      <div className="status-head">
        <div className="status-summary">
          <CheckCircle2 size={14} className={allReady ? 'txt-ok' : 'txt-muted'} />
          <span>
            {allReady
              ? t('已就绪：新番表、片库与播放器均已配置（云同步可选）', 'All set: schedule, library & player ready (cloud sync optional)')
              : t(`快速开始（${readyCount}/${requiredCards.length} 必选已就绪，云同步可选）— 点任意卡片可直接配置`, `Quick start (${readyCount}/${requiredCards.length} required ready, sync optional) — click any item to configure`)}
          </span>
        </div>
        <button className="sm ghost-btn" onClick={() => setCollapsed((v) => !v)}>
          {collapsed ? <ChevronDown size={14} /> : <ChevronUp size={14} />}
          {collapsed ? t('展开状态', 'Show') : t('收起', 'Hide')}
        </button>
      </div>
      {!collapsed && (
        <div className="status-grid">
          {cards.map(({ key, ok, icon: Icon, title, status, hint, onClick, disabled }) => (
            <button
              key={key}
              type="button"
              className={`status-card ${ok ? 'ok' : ''}`}
              disabled={disabled}
              onClick={onClick}
            >
              <div className="status-card-top">
                <Icon size={14} />
                <span className="status-title">{title}</span>
                <span className={`dot ${ok ? 'ok' : ''}`} aria-hidden="true" />
              </div>
              <div className="status-val">{status}</div>
              <div className="status-hint">{hint}</div>
            </button>
          ))}
        </div>
      )}
    </section>
  )
}
