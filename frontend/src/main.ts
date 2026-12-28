import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { ApiError } from './api'
import { useUi } from './stores/ui'
import { useAuth } from './stores/auth'
import App from './App.vue'
import { router } from './router'
import { i18n, initLocale } from './i18n'
import { appConfig } from './config'
import { warmDownloadsPage } from './offline'
import { registerServiceWorker } from './pwa'
import './style.css'

const CONFIG_KEY = 'muz.config'

function showError(err: unknown) {
  // a failed request (offline, the server restarting, a 404) is the page's own business, not a broken page
  if (err instanceof ApiError || (err instanceof Error && ['AbortError', 'TypeError'].includes(err.name) && /fetch|abort|network/i.test(err.message))) return
  try {
    const text = err instanceof Error ? err.message : String(err)
    useUi().notify(i18n.global.t('errors.page', { text: text.slice(0, 160) }), true)
  } catch {
    /* before the stores are up */
  }
}

type Config = Record<string, unknown> & { version?: string; default_locale?: string; signup?: string }

function applyConfig(config: Config | null) {
  appConfig.audiobooks = !!config?.audiobooks
  appConfig.aiBanners = !!config?.ai_banners
  appConfig.youtubeSearch = !!config?.youtube_search
  appConfig.needsSetup = !!config?.needs_setup
  appConfig.transcode = !!config?.transcode
  appConfig.spectrum = !!config?.spectrum
  appConfig.signup = config?.signup === 'approval' || config?.signup === 'open' ? config.signup : 'off'
  ;(window as unknown as { __MUZ_VERSION__?: string }).__MUZ_VERSION__ = config?.version
}

async function start() {
  // the first page's code is fetched meanwhile too, not after the sign-in check
  for (const record of router.resolve(location.pathname + location.search).matched) {
    const load = record.components?.default
    if (typeof load === 'function') void (load as () => Promise<unknown>)().catch(() => {})
  }
  const pinia = createPinia()
  // who is signed in is asked at once, alongside the settings (the router's guard waits for the same answer)
  void useAuth(pinia).fetchMe()
  // runtime settings come from the server, not from build-time variables. The last ones this
  // device got start the app at once (and keep saved songs playing offline); the server's answer
  // replaces them when it comes. Only a first start waits for it.
  const fresh = fetch('/api/v1/config')
    .then((r) => (r.ok ? (r.json() as Promise<Config>) : null))
    .catch(() => null)
    .then((config) => {
      try {
        if (config) localStorage.setItem(CONFIG_KEY, JSON.stringify(config))
      } catch {
        /* storage unavailable */
      }
      return config
    })
  let config: Config | null = null
  try {
    config = JSON.parse(localStorage.getItem(CONFIG_KEY) || 'null')
  } catch {
    /* storage unavailable */
  }
  if (config) void fresh.then((c) => c && applyConfig(c))
  else config = await fresh
  await initLocale(config?.default_locale)
  applyConfig(config)

  const app = createApp(App).use(pinia).use(i18n).use(router)
  // an error on a page says so instead of leaving it blank or silently half-drawn (and its text
  // helps tell what happened)
  app.config.errorHandler = (err, _instance, info) => {
    console.error(err, info)
    showError(err)
  }
  window.addEventListener('unhandledrejection', (e) => console.error('unhandled', e.reason))
  app.mount('#app')
  registerServiceWorker()
  warmDownloadsPage() // after an update its file name changes
}

start()
