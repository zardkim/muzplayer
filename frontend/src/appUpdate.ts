import { computed, ref } from 'vue'
import { api } from './api'
import { native } from './native'
import { isWindows } from './pwa'

// The desktop app's latest release (Windows installer, Mac zips; the server looks it up on its
// releases page, GET /apps/windows), and the app's own update. One copy for the whole page: Settings →
// add to home screen shows it in full, the sidebar (in the app) a notice above the account.

type Release = { url: string | null; size: number | null }
export type AppRelease = { page: string; version: string | null; url: string | null; size: number | null; mac?: Partial<Record<string, Release>> }

export const isMacApp = native?.platform === 'mac'
export const appRelease = ref<AppRelease | null>(null)
let asked = false

/** Looked up once (on a PC, or in the app); the server keeps it for an hour. */
export function loadAppRelease(): void {
  if (asked || !(isWindows || native)) return
  asked = true
  api<AppRelease>('/apps/windows')
    .then((r) => (appRelease.value = r))
    .catch(() => (asked = false))
}

export const newer = (a: string, b: string) => {
  const x = a.split('.').map(Number), y = b.split('.').map(Number)
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0)
  return false
}

/** What this app's update downloads: the installer, or the Mac zip for this chip. */
export const appUrl = computed(() => (isMacApp ? appRelease.value?.mac?.[native?.arch ?? '']?.url : appRelease.value?.url) ?? null)
/** In the app, and a newer one is out. */
export const appUpdateAvailable = computed(() => !!(native && appRelease.value?.version && newer(appRelease.value.version, native.version)))

// in the app (0.3.0 and later; a Mac 0.5.0): it downloads the installer itself, installs it and
// starts again; an older app only gets the download link
export const updating = ref<number | null>(null)
export const updateFailed = ref(false)
export async function updateApp(): Promise<void> {
  if (!native?.update || !appUrl.value || updating.value !== null) return
  updateFailed.value = false
  updating.value = 0
  native.onUpdateProgress?.((f) => (updating.value = f))
  const r = await native.update(appUrl.value).catch(() => ({ ok: false, error: 'download' }))
  if (!r.ok) {
    updating.value = null
    updateFailed.value = true
  }
}

// Settings → about, in the app: "check for updates" looks again (not the hour-old answer).
// 'latest': this is the newest; 'available': a newer one (update now); 'failed': the lookup failed.
export const checking = ref(false)
export const checkResult = ref<'latest' | 'available' | 'failed' | null>(null)
export async function checkAppUpdate(): Promise<void> {
  if (!native || checking.value) return
  checking.value = true
  checkResult.value = null
  try {
    const r = await api<AppRelease>('/apps/windows?fresh=1')
    appRelease.value = r
    checkResult.value = !r.version ? 'failed' : appUpdateAvailable.value ? 'available' : 'latest'
  } catch {
    checkResult.value = 'failed'
  } finally {
    checking.value = false
  }
}
