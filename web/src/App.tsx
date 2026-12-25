import { useState } from 'react'
import { Calendar, FolderOpen, ListChecks, Settings, X } from 'lucide-react'
import { LibraryTab } from './components/LibraryTab'
import { SafeDeleteModal } from './components/SafeDeleteModal'
import { ScheduleTab } from './components/ScheduleTab'
import { SeriesDetailModal } from './components/SeriesDetailModal'
import { SettingsTab } from './components/SettingsTab'
import { StatusStrip } from './components/StatusStrip'
import { SyncPreviewModal } from './components/SyncPreviewModal'
import { TrackingTab } from './components/TrackingTab'
import type { Tab } from './types'
import { useAnimeDesk } from './useAnimeDesk'

const LANG_KEY = 'animedesk.lang'

function readInitialEn(): boolean {
  try {
    return window.localStorage.getItem(LANG_KEY) === 'en'
  } catch {
    return false
  }
}

export default function App() {
  const [en, setEn] = useState<boolean>(readInitialEn)
  const [tab, setTab] = useState<Tab>('schedule')
  const t = (zh: string, english: string) => (en ? english : zh)
  const vm = useAnimeDesk(en)

  const toggleLang = () => {
    const next = !en
    setEn(next)
    try {
      window.localStorage.setItem(LANG_KEY, next ? 'en' : 'zh')
    } catch {
      // Ignore storage errors (e.g. disabled storage or privacy mode).
    }
  }

  if (vm.loading) {
    return <div className="shell"><div className="card">{t('正在加载本地数据…', 'Loading local store…')}</div></div>
  }

  if (!vm.data) {
    return (
      <div className="shell">
        <div className="card">
          <h2>{t('无法连接本地 AnimeDesk 服务', 'Cannot reach local AnimeDesk server')}</h2>
          <p className="sub">
            {vm.toast?.msg || t('请确认终端中 animedesk serve 仍在运行，然后刷新页面。', 'Ensure animedesk serve is running and reload this page.')}
          </p>
          <div className="controls">
            <button className="primary" onClick={vm.retryBootstrap}>{t('重试连接', 'Retry')}</button>
          </div>
        </div>
      </div>
    )
  }

  const { data } = vm
  const bgmConnected = data.keychain.accounts.bangumi.connected
  const alConnected = data.keychain.accounts.anilist.connected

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
          <button className="sm" onClick={toggleLang}>{en ? '中文' : 'EN'}</button>
        </div>
      </header>

      <div className="layout">
        <nav className="sidebar" aria-label={t('主导航', 'Primary navigation')}>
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
            <div>{t('数据来源', 'Feed')}: <strong>{data.schedule.source}</strong></div>
            <div>{t('版本', 'Version')}: v{data.version}</div>
            <div>mpv: <strong>{data.players.mpv_found ? 'OK' : '—'}</strong></div>
            <div>dandanplay: <strong>{data.players.dandanplay_found ? 'OK' : '—'}</strong></div>
          </div>
        </nav>

        <main className="main">
          {vm.toast && (
            <div className={`toast ${vm.toast.err ? 'err' : ''}`} role="status">
              <span className="toast-msg">{vm.toast.msg}</span>
              <div className="controls toast-actions">
                {vm.toast.actionTab && vm.toast.actionLabel && (
                  <button className="sm" onClick={() => { setTab(vm.toast!.actionTab!); vm.setToast(null) }}>
                    {vm.toast.actionLabel}
                  </button>
                )}
                <button className="sm" aria-label={t('关闭提示', 'Dismiss')} onClick={() => vm.setToast(null)}>
                  <X size={14} />
                </button>
              </div>
            </div>
          )}

          <StatusStrip
            data={data}
            en={en}
            busy={vm.busy}
            onNavigate={setTab}
            onRefreshSchedule={() => void vm.refreshSchedule()}
          />

          {tab === 'schedule' && (
            <ScheduleTab
              source={data.schedule.source}
              items={data.schedule.items}
              tracked={data.tracked}
              en={en}
              busy={vm.busy}
              onRefresh={() => void vm.refreshSchedule()}
              onOpenUrl={(url, label) => void vm.openUrl(url, label)}
              onAdd={(item) => void vm.addFromSchedule(item)}
            />
          )}

          {tab === 'tracking' && (
            <TrackingTab
              tracked={data.tracked}
              library={data.library}
              en={en}
              busy={vm.busy}
              onPreviewSync={() => void vm.previewSync()}
              onBump={(s) => void vm.bump(s)}
              onOpenDetails={vm.setDetailSeries}
              onOpenDelete={vm.openDeleteForSeries}
              onGoSchedule={() => setTab('schedule')}
            />
          )}

          {tab === 'library' && (
            <LibraryTab
              roots={data.roots}
              library={data.library}
              players={data.players}
              en={en}
              busy={vm.busy}
              onScan={() => void vm.scanLibrary()}
              onAddRoot={vm.addRoot}
              onRemoveRoot={(id) => void vm.removeRoot(id)}
              onPlay={(player, path) => void vm.playFile(player, path)}
              onOpenDelete={vm.openDeleteForGroup}
              onGoSettings={() => setTab('settings')}
            />
          )}

          {tab === 'settings' && (
            <SettingsTab
              keychain={data.keychain}
              players={data.players}
              settings={data.settings}
              backupPreview={vm.backupPreview}
              en={en}
              busy={vm.busy}
              onSaveToken={vm.saveToken}
              onTestToken={(acct) => void vm.testToken(acct)}
              onSaveSettings={(draft) => void vm.saveSettings(draft)}
              onExportBackup={() => void vm.exportBackup()}
              onPreviewImport={(name, parsed) => void vm.previewImport(name, parsed)}
              onApplyImport={() => void vm.applyImport()}
              onCancelImport={() => vm.setBackupPreview(null)}
              onError={vm.notifyError}
            />
          )}
        </main>
      </div>

      {vm.detailSeries && (
        <SeriesDetailModal
          series={vm.detailSeries}
          localGroup={vm.filesForSeries(vm.detailSeries)}
          en={en}
          busy={vm.busy}
          onClose={() => vm.setDetailSeries(null)}
          onOpenUrl={(url, label) => void vm.openUrl(url, label)}
          onPlay={(player, path) => void vm.playFile(player, path)}
          onBump={(s) => void vm.bump(s)}
          onOpenDelete={vm.openDeleteForSeries}
        />
      )}

      {vm.deleteTarget && (
        <SafeDeleteModal
          target={vm.deleteTarget}
          en={en}
          busy={vm.busy === 'delete'}
          onClose={() => vm.setDeleteTarget(null)}
          onConfirm={(opts) => void vm.confirmDelete(opts)}
        />
      )}

      {vm.syncState && (
        <SyncPreviewModal
          plan={vm.syncState.plan}
          strategy={vm.syncState.strategy}
          connected={vm.syncState.connected}
          en={en}
          busy={vm.busy}
          onStrategyChange={(next) => void vm.previewSync(next)}
          onGoSettings={() => setTab('settings')}
          onClose={() => vm.setSyncState(null)}
          onApply={() => void vm.applySync()}
        />
      )}
    </div>
  )
}
