import { useEffect, useState } from 'react'
import { apiGet, apiPost, downloadJson, fmtSize, formatFriendlyError } from './api'
import type {
  BackupPreview,
  BootstrapData,
  DeleteTarget,
  LibraryGroup,
  ScheduleItem,
  SyncAction,
  ToastState,
  TrackedSeries,
} from './types'

export interface SyncModalState {
  plan: SyncAction[]
  strategy: 'max_progress' | 'local_wins'
  connected: { bangumi: boolean; anilist: boolean }
}

export function useAnimeDesk(en: boolean) {
  const t = (zh: string, english: string) => (en ? english : zh)
  const [data, setData] = useState<BootstrapData | null>(null)
  const [loading, setLoading] = useState(true)
  const [toast, setToast] = useState<ToastState | null>(null)
  const [busy, setBusy] = useState('')
  const [detailSeries, setDetailSeries] = useState<TrackedSeries | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null)
  const [syncState, setSyncState] = useState<SyncModalState | null>(null)
  const [backupPreview, setBackupPreview] = useState<BackupPreview | null>(null)

  const notify = (msg: string, err = false) => setToast({ msg, err })
  const notifyError = (err: unknown) => setToast(formatFriendlyError(err, en))

  async function refreshBootstrap() {
    const res = await apiGet<BootstrapData>('/api/bootstrap')
    setData(res)
  }

  useEffect(() => {
    refreshBootstrap()
      .catch((e) => setToast(formatFriendlyError(e, false)))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    document.documentElement.lang = en ? 'en' : 'zh-CN'
  }, [en])

  async function runAction<T>(busyKey: string, task: () => Promise<T>): Promise<T | undefined> {
    if (busyKey) setBusy(busyKey)
    try {
      return await task()
    } catch (e) {
      notifyError(e)
      return undefined
    } finally {
      if (busyKey) setBusy('')
    }
  }

  const filesForSeries = (s: TrackedSeries): LibraryGroup | undefined =>
    data?.library.find((g) => g.tracked_id === s.id)

  const refreshSchedule = () =>
    runAction('schedule', async () => {
      const res = await apiPost<{ total: number }>('/api/schedule/refresh')
      await refreshBootstrap()
      notify(t(`已刷新 bangumi-data（共 ${res.total} 条，已排除 BT/下载源）`, `Refreshed bangumi-data (${res.total} items, BT/resource sites excluded)`))
    })

  const addFromSchedule = (item: ScheduleItem) =>
    runAction('add', async () => {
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
    })

  const bump = (series: TrackedSeries) =>
    runAction(series.id, async () => {
      const res = await apiPost<{ item: TrackedSeries; synced: string[]; cloud_errors?: string[] }>(
        '/api/tracked/bump',
        {
          id: series.id,
          sync_cloud: Boolean(
            data?.keychain.accounts.bangumi.connected || data?.keychain.accounts.anilist.connected,
          ),
        },
      )
      await refreshBootstrap()
      if (detailSeries?.id === series.id) setDetailSeries(res.item)
      const extra = res.synced.length ? ` (${res.synced.join(', ')})` : ''
      const base = t(
        `《${res.item.title}》进度已更新至 ${res.item.watched}/${res.item.total}${extra}`,
        `Updated ${res.item.title} to ${res.item.watched}/${res.item.total}${extra}`,
      )
      const errs = res.cloud_errors ?? []
      if (errs.length) {
        notify(
          t(
            `${base}，但云端同步失败：${errs.join('; ')}`,
            `${base}, but cloud sync failed: ${errs.join('; ')}`,
          ),
          true,
        )
      } else {
        notify(base)
      }
    })

  const openUrl = (url: string, label: string) =>
    runAction('', async () => {
      await apiPost('/api/open-url', { url })
      notify(t(`已交给系统浏览器打开正版页面：${label}`, `Opened official page in browser: ${label}`))
    })

  const playFile = (player: 'mpv' | 'dandanplay', path: string) =>
    runAction('', async () => {
      await apiPost('/api/play', { player, path })
      notify(t(`已唤起 ${player}`, `Launched ${player}`))
    })

  function openDeleteForSeries(s: TrackedSeries) {
    const grp = filesForSeries(s)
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

  const confirmDelete = (opts: { removeCloud: boolean; trashFiles: boolean }) =>
    runAction('delete', async () => {
      if (!deleteTarget) return
      const res = await apiPost<{
        removed_local: boolean
        cloud_removed: string[]
        cloud_errors: string[]
        trashed: string[]
        trash_errors: string[]
      }>('/api/tracked/remove', {
        id: deleteTarget.id,
        series_key: deleteTarget.series_key,
        remove_cloud: opts.removeCloud,
        trash_files: opts.trashFiles,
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
    })

  const previewSync = (strategy: 'max_progress' | 'local_wins' = 'max_progress') =>
    runAction('sync', async () => {
      const res = await apiPost<{ plan: SyncAction[]; connected: { bangumi: boolean; anilist: boolean } }>(
        '/api/sync/preview',
        { strategy },
      )
      setSyncState({ plan: res.plan, strategy, connected: res.connected })
    })

  const applySync = () =>
    runAction('sync-apply', async () => {
      if (!syncState) return
      const res = await apiPost<{ applied: number }>('/api/sync/apply', { strategy: syncState.strategy })
      setSyncState(null)
      await refreshBootstrap()
      notify(t(`已执行 ${res.applied} 条进度同步`, `Applied ${res.applied} sync action(s)`))
    })

  const scanLibrary = () =>
    runAction('scan', async () => {
      const res = await apiPost<{ scanned: number }>('/api/library/scan')
      await refreshBootstrap()
      notify(t(`已扫描 ${res.scanned} 个视频文件`, `Scanned ${res.scanned} video file(s)`))
    })

  const addRoot = async (path: string): Promise<boolean> => {
    const res = await runAction('add-root', async () => {
      const out = await apiPost<{ scanned: number }>('/api/roots', { path })
      await refreshBootstrap()
      notify(t(`已添加目录并识别 ${out.scanned} 个视频`, `Added folder and indexed ${out.scanned} video(s)`))
      return true
    })
    return Boolean(res)
  }

  const removeRoot = (rootId: string) =>
    runAction(`rm-root-${rootId}`, async () => {
      await apiPost('/api/roots/remove', { id: rootId })
      await refreshBootstrap()
      notify(t('已取消挂载该目录（未删除硬盘文件）', 'Unlinked folder (disk files untouched)'))
    })

  const saveSettings = (draft: { mpv_path: string; dandanplay_path: string; anime4k_shaders: string }) =>
    runAction('settings', async () => {
      await apiPost('/api/settings', draft)
      await refreshBootstrap()
      notify(t('已保存播放器设置', 'Saved player settings'))
    })

  const saveToken = async (account: 'bangumi' | 'anilist', token: string): Promise<boolean> => {
    const res = await runAction(`tok-${account}`, async () => {
      await apiPost('/api/token', { account, token })
      await refreshBootstrap()
      notify(
        token.trim()
          ? t(`已将 ${account} Token 存入系统钥匙串`, `Stored ${account} token in OS keychain`)
          : t(`已清除 ${account} Token`, `Cleared ${account} token`),
      )
      return true
    })
    return Boolean(res)
  }

  const testToken = (account: 'bangumi' | 'anilist') =>
    runAction('', async () => {
      const res = await apiPost<{ user: string }>('/api/token/test', { account })
      notify(t(`${account} 连接成功：${res.user}`, `${account} connected as ${res.user}`))
    })

  const exportBackup = () =>
    runAction('', async () => {
      const backup = await apiGet('/api/backup')
      downloadJson('animedesk-backup.json', backup)
      notify(t('已导出不含 Token 的备份 JSON', 'Exported token-free backup JSON'))
    })

  const previewImport = (fileName: string, parsed: unknown) =>
    runAction('import', async () => {
      const res = await apiPost<{ added: number; updated: number; unchanged: number }>('/api/backup/import', {
        data: parsed,
        dry_run: true,
      })
      setBackupPreview({ data: parsed, fileName, added: res.added, updated: res.updated, unchanged: res.unchanged })
    })

  const applyImport = () =>
    runAction('import', async () => {
      if (!backupPreview) return
      const res = await apiPost<{ added: number; updated: number; unchanged: number }>('/api/backup/import', {
        data: backupPreview.data,
        dry_run: false,
      })
      setBackupPreview(null)
      await refreshBootstrap()
      notify(t(`导入完成：新增 ${res.added}，更新 ${res.updated}，未变 ${res.unchanged}`, `Imported: +${res.added}, updated ${res.updated}, unchanged ${res.unchanged}`))
    })

  const retryBootstrap = () => {
    setLoading(true)
    void refreshBootstrap().catch(notifyError).finally(() => setLoading(false))
  }

  return {
    data, loading, toast, setToast, busy,
    detailSeries, setDetailSeries,
    deleteTarget, setDeleteTarget,
    syncState, setSyncState,
    backupPreview, setBackupPreview,
    notifyError, filesForSeries, retryBootstrap,
    refreshSchedule, addFromSchedule, bump, openUrl, playFile,
    openDeleteForSeries, openDeleteForGroup, confirmDelete,
    previewSync, applySync, scanLibrary, addRoot, removeRoot,
    saveSettings, saveToken, testToken, exportBackup, previewImport, applyImport,
  }
}
