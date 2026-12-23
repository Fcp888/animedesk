import { useEffect, useRef, useState } from 'react'
import { Download, Upload } from 'lucide-react'
import type { BackupPreview, KeychainStatus, PlayerStatus } from '../types'

interface Props {
  keychain: KeychainStatus
  players: PlayerStatus
  settings: Record<string, string>
  backupPreview: BackupPreview | null
  en: boolean
  busy: string
  onSaveToken: (account: 'bangumi' | 'anilist', token: string) => Promise<boolean>
  onTestToken: (account: 'bangumi' | 'anilist') => void
  onSaveSettings: (draft: { mpv_path: string; dandanplay_path: string; anime4k_shaders: string }) => void
  onExportBackup: () => void
  onPreviewImport: (fileName: string, parsed: unknown) => void
  onApplyImport: () => void
  onCancelImport: () => void
  onError: (err: unknown) => void
}

export function SettingsTab({
  keychain,
  players,
  settings,
  backupPreview,
  en,
  busy,
  onSaveToken,
  onTestToken,
  onSaveSettings,
  onExportBackup,
  onPreviewImport,
  onApplyImport,
  onCancelImport,
  onError,
}: Props) {
  const t = (zh: string, english: string) => (en ? english : zh)
  const [mpvPath, setMpvPath] = useState(settings.mpv_path || '')
  const [ddpPath, setDdpPath] = useState(settings.dandanplay_path || '')
  const [shaders, setShaders] = useState(settings.anime4k_shaders || '')
  const [bgmToken, setBgmToken] = useState('')
  const [alToken, setAlToken] = useState('')
  const importRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    setMpvPath(settings.mpv_path || '')
    setDdpPath(settings.dandanplay_path || '')
    setShaders(settings.anime4k_shaders || '')
  }, [settings.mpv_path, settings.dandanplay_path, settings.anime4k_shaders])

  const bgm = keychain.accounts.bangumi
  const al = keychain.accounts.anilist

  async function save(account: 'bangumi' | 'anilist', value: string) {
    if (!value.trim()) return
    const ok = await onSaveToken(account, value.trim())
    if (ok) {
      if (account === 'bangumi') setBgmToken('')
      else setAlToken('')
    }
  }

  return (
    <section className="card">
      <div>
        <h2>{t('API、钥匙串与播放器设置（零服务器）', 'APIs, OS keychain & players')}</h2>
        <p className="sub">
          {t(`凭据后端：${keychain.backend}（Token 仅存系统钥匙串或环境变量，JSON 备份永不含密钥）`, `Keychain backend: ${keychain.backend} (tokens stay in OS keychain / env vars, never in backups)`)}
        </p>
      </div>

      <div className="settings-grid">
        <div className="setting-box">
          <div className="row-between">
            <h3>Bangumi API v0</h3>
            <span className={`badge ${bgm.connected ? 'ok' : ''}`}>
              {bgm.connected ? (bgm.via_env ? t('环境变量', 'Env var') : t('已连接', 'Connected')) : t('未连接', 'Not linked')}
            </span>
          </div>
          <div className="sub">
            {t('怎么获取：登录 Bangumi 后在官方开发者页 next.bgm.tv/demo/access-token 生成 Access Token（或设环境变量 BANGUMI_ACCESS_TOKEN）。', 'Generate a token at next.bgm.tv/demo/access-token, or set BANGUMI_ACCESS_TOKEN.')}
          </div>
          <input type="password" placeholder="Bangumi Access Token" value={bgmToken} onChange={(e) => setBgmToken(e.target.value)} />
          <div className="controls">
            <button className="sm primary" disabled={busy === 'tok-bangumi' || !bgmToken.trim()} onClick={() => void save('bangumi', bgmToken)}>
              {t('保存到钥匙串', 'Save token')}
            </button>
            <button className="sm" disabled={!bgm.connected} onClick={() => onTestToken('bangumi')}>{t('测试连接', 'Test')}</button>
            {bgm.connected && !bgm.via_env && (
              <button className="sm danger" disabled={busy === 'tok-bangumi'} onClick={() => void onSaveToken('bangumi', '')}>
                {t('清除', 'Clear')}
              </button>
            )}
          </div>
        </div>

        <div className="setting-box">
          <div className="row-between">
            <h3>AniList GraphQL</h3>
            <span className={`badge ${al.connected ? 'ok' : ''}`}>
              {al.connected ? (al.via_env ? t('环境变量', 'Env var') : t('已连接', 'Connected')) : t('未连接', 'Not linked')}
            </span>
          </div>
          <div className="sub">
            {t('怎么获取：登录 AniList → Settings → Developer 创建应用获取 OAuth Access Token（或设环境变量 ANILIST_ACCESS_TOKEN）。', 'Create an OAuth token under AniList Settings → Developer, or set ANILIST_ACCESS_TOKEN.')}
          </div>
          <input type="password" placeholder="AniList Access Token" value={alToken} onChange={(e) => setAlToken(e.target.value)} />
          <div className="controls">
            <button className="sm primary" disabled={busy === 'tok-anilist' || !alToken.trim()} onClick={() => void save('anilist', alToken)}>
              {t('保存到钥匙串', 'Save token')}
            </button>
            <button className="sm" disabled={!al.connected} onClick={() => onTestToken('anilist')}>{t('测试连接', 'Test')}</button>
            {al.connected && !al.via_env && (
              <button className="sm danger" disabled={busy === 'tok-anilist'} onClick={() => void onSaveToken('anilist', '')}>
                {t('清除', 'Clear')}
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="setting-box">
        <div className="row-between">
          <h3>{t('外部播放器与 Anime4K 着色器', 'External players & Anime4K shaders')}</h3>
          <div className="controls">
            <span className={`badge ${players.mpv_found ? 'ok' : ''}`}>mpv: {players.mpv_found ? 'OK' : t('未找到', 'Missing')}</span>
            <span className={`badge ${players.dandanplay_found ? 'ok' : ''}`}>{t('弹弹play', 'dandanplay')}: {players.dandanplay_found ? 'OK' : t('未找到', 'Missing')}</span>
          </div>
        </div>
        <label className="field">
          mpv {t('路径（留空自动探测系统 PATH 与常见安装目录）', 'path (blank = auto-detect)')}
          <input type="text" value={mpvPath} onChange={(e) => setMpvPath(e.target.value)} placeholder={players.mpv_path || 'mpv'} />
        </label>
        <label className="field">
          Anime4K GLSL {t('着色器参数（可选）', 'GLSL shader list (optional)')}
          <input type="text" value={shaders} onChange={(e) => setShaders(e.target.value)} placeholder="~~/shaders/Anime4K_Upscale_CNN_x2_M.glsl" />
        </label>
        <label className="field">
          {t('弹弹play 路径（留空自动探测）', 'dandanplay path (blank = auto-detect)')}
          <input type="text" value={ddpPath} onChange={(e) => setDdpPath(e.target.value)} placeholder={players.dandanplay_path || 'dandanplay'} />
        </label>
        <div className="controls">
          <button
            className="primary sm"
            disabled={busy === 'settings'}
            onClick={() => onSaveSettings({ mpv_path: mpvPath, dandanplay_path: ddpPath, anime4k_shaders: shaders })}
          >
            {t('保存设置', 'Save settings')}
          </button>
        </div>
      </div>

      <div className="setting-box">
        <h3>{t('无密钥备份导入导出（先预览、再写入）', 'Token-free backup (preview before import)')}</h3>
        <div className="controls">
          <button className="sm" onClick={onExportBackup}>
            <Download size={14} /> {t('导出 JSON', 'Export JSON')}
          </button>
          <button className="sm" onClick={() => importRef.current?.click()}>
            <Upload size={14} /> {t('选择备份预览导入', 'Preview import JSON')}
          </button>
          <input
            ref={importRef}
            hidden
            type="file"
            accept=".json,application/json"
            onChange={async (e) => {
              const file = e.target.files?.[0]
              e.target.value = ''
              if (!file) return
              try {
                const parsed = JSON.parse(await file.text())
                onPreviewImport(file.name, parsed)
              } catch (err) {
                onError(err)
              }
            }}
          />
        </div>
        {backupPreview && (
          <div className="notice row-between">
            <span>
              {t(
                `预览「${backupPreview.fileName}」：将新增 ${backupPreview.added} 条、更新 ${backupPreview.updated} 条、未变 ${backupPreview.unchanged} 条。`,
                `Preview "${backupPreview.fileName}": +${backupPreview.added} new, ${backupPreview.updated} updated, ${backupPreview.unchanged} unchanged.`,
              )}
            </span>
            <div className="controls">
              <button className="sm" onClick={onCancelImport}>{t('取消', 'Cancel')}</button>
              <button className="sm primary" disabled={busy === 'import'} onClick={onApplyImport}>
                {t('确认导入', 'Apply import')}
              </button>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
