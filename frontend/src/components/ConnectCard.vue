<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Copy, KeyRound, RefreshCw, Trash2 } from '@lucide/vue'
import { api } from '../api'
import { errorMessage } from '../i18n'
import { dateTime } from '../format'
import { deviceName, receiving, remoteStatus, setDeviceName, setReceiving, thisDevice } from '../remote'
import { useUi } from '../stores/ui'
import ToggleRow from './ToggleRow.vue'

// Settings → connect: other devices and assistants playing music here (remote.ts, api/remote.py)
// and the personal API tokens they call the API with (api/tokens.py; the wiki's 외부-연동 page).
const { t } = useI18n()
const ui = useUi()

// ---- this device, and the devices open now ----
const receive = ref(receiving())
function toggleReceive(on: boolean) {
  receive.value = on
  setReceiving(on)
  window.setTimeout(loadDevices, 800)
}
const name = ref(deviceName())
function saveName() {
  setDeviceName(name.value)
  name.value = deviceName()
  ui.notify(t('connect.nameSaved'))
  window.setTimeout(loadDevices, 800)
}
type Device = { device_id: string; device_name: string; receive: boolean; last_seen: string; state: { playing?: boolean; track?: { title: string; artist: string } | null } | null }
const devices = ref<Device[] | null>(null)
async function loadDevices() {
  devices.value = (await api<{ devices: Device[] }>('/remote/devices').catch(() => ({ devices: [] }))).devices
}

// ---- API tokens ----
type Token = { id: number; name: string; prefix: string; scopes: string[]; created_at: string; expires_at: string; last_used_at: string | null; expired: boolean }
const tokens = ref<Token[]>([])
const tokenName = ref('')
const control = ref(true)
const write = ref(false)
const days = ref<30 | 90 | 365>(90)
const made = ref<string | null>(null) // shown once
const error = ref('')
async function loadTokens() {
  tokens.value = (await api<{ items: Token[] }>('/me/tokens')).items
}
async function makeToken() {
  error.value = ''
  try {
    const scopes = ['read', ...(control.value ? ['control'] : []), ...(write.value ? ['write'] : [])]
    const r = await api<Token & { token: string }>('/me/tokens', { method: 'POST', body: { name: tokenName.value.trim(), scopes, days: days.value } })
    made.value = r.token
    tokenName.value = ''
    await loadTokens()
  } catch (e) {
    error.value = errorMessage(e)
  }
}
async function revoke(tk: Token) {
  if (!confirm(t('connect.revokeConfirm', { name: tk.name }))) return
  try {
    await api(`/me/tokens/${tk.id}`, { method: 'DELETE' })
    await loadTokens()
  } catch (e) {
    ui.notify(errorMessage(e), true)
  }
}
async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    ui.notify(t('connect.copied'))
  } catch {
    /* no clipboard (an http page): the text is there to select */
  }
}
const apiBase = `${location.origin}/api/v1`
const DOC = 'https://github.com/zardkim/muzplayer/wiki/%EC%99%B8%EB%B6%80-%EC%97%B0%EB%8F%99'
onMounted(() => {
  void loadDevices()
  loadTokens().catch((e) => (error.value = errorMessage(e)))
})
</script>

<template>
  <div class="flex flex-col gap-8">
    <!-- remote playback: this device, and the open ones -->
    <div class="flex flex-col gap-2">
      <h3 class="font-medium">{{ t('connect.remoteTitle') }}</h3>
      <p class="text-[13px] font-light leading-relaxed text-muted">{{ t('connect.remoteHint') }}</p>
      <p class="flex items-center gap-2 text-[13px]" role="status">
        <span class="size-2 flex-none rounded-full" :class="remoteStatus === 'connected' ? 'bg-[#30a46c]' : remoteStatus === 'failing' ? 'bg-danger' : 'bg-subtle'" />
        <span :class="remoteStatus === 'failing' ? 'text-danger' : 'text-muted'">{{ t(`connect.status_${remoteStatus}`) }}</span>
      </p>
      <ToggleRow :model-value="receive" :title="t('connect.receive')" :hint="t('connect.receiveHint')" @update:model-value="toggleReceive" />
      <form class="flex items-center gap-2" @submit.prevent="saveName">
        <label class="flex min-w-0 flex-1 flex-col gap-1.5 text-[13px] text-muted">
          {{ t('connect.deviceName') }}
          <input v-model="name" maxlength="80" class="field h-11 px-4" />
        </label>
        <button type="submit" class="mt-6 h-11 flex-none rounded-full border border-line-strong px-4 text-[14px]">{{ t('common.save') }}</button>
      </form>
      <div class="mt-2 flex items-center justify-between">
        <span class="text-[13px] text-muted">{{ t('connect.devicesNow') }}</span>
        <button type="button" class="grid size-9 place-items-center rounded-full hover:bg-surface" :aria-label="t('connect.refresh')" :title="t('connect.refresh')" @click="loadDevices">
          <RefreshCw :size="16" :stroke-width="1.6" />
        </button>
      </div>
      <p v-if="devices && !devices.length" class="text-[13px] font-light text-muted">{{ t('connect.noDevices') }}</p>
      <ul v-else-if="devices" class="flex flex-col divide-y divide-line rounded-2xl bg-surface px-4">
        <li v-for="d in devices" :key="d.device_id" class="flex items-center gap-3 py-3">
          <span class="flex min-w-0 flex-1 flex-col">
            <span class="truncate text-[15px]">{{ d.device_name || d.device_id }}<span v-if="d.device_id === thisDevice()" class="text-muted"> · {{ t('connect.thisDevice') }}</span></span>
            <span class="truncate text-[12px] font-light text-muted">
              {{ d.state?.track ? `${d.state.playing ? '▶ ' : ''}${d.state.track.title} · ${d.state.track.artist}` : t('connect.idle') }}
            </span>
          </span>
          <span class="flex-none rounded-full px-2.5 py-0.5 text-[12px]" :class="d.receive ? 'bg-accent-soft text-accent' : 'bg-bg text-muted'">
            {{ d.receive ? t('connect.receiving') : t('connect.notReceiving') }}
          </span>
        </li>
      </ul>
    </div>

    <!-- API tokens -->
    <div class="flex flex-col gap-3">
      <h3 class="font-medium">{{ t('connect.tokensTitle') }}</h3>
      <p class="text-[13px] font-light leading-relaxed text-muted">{{ t('connect.tokensHint') }}</p>
      <div class="flex flex-col gap-1 rounded-2xl bg-surface px-4 py-3 text-[13px]">
        <span class="text-muted">{{ t('connect.apiBase') }}</span>
        <button type="button" class="flex items-center gap-2 self-start font-mono text-[13px] hover:text-accent" @click="copy(apiBase)">{{ apiBase }}<Copy :size="14" /></button>
        <a :href="DOC" target="_blank" rel="noopener" class="mt-1 self-start text-accent underline">{{ t('connect.docLink') }}</a>
      </div>

      <!-- the one just made: shown this once -->
      <div v-if="made" class="flex flex-col gap-2 rounded-2xl border border-accent bg-accent-soft p-4" role="status">
        <span class="text-[13px] font-medium">{{ t('connect.madeOnce') }}</span>
        <code class="break-all rounded-lg bg-bg px-3 py-2 text-[13px]">{{ made }}</code>
        <div class="flex gap-2">
          <button type="button" class="flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-[14px] text-on-ink" @click="copy(made)"><Copy :size="15" />{{ t('connect.copy') }}</button>
          <button type="button" class="h-9 rounded-full px-4 text-[14px] text-muted hover:bg-bg" @click="made = null">{{ t('common.close') }}</button>
        </div>
      </div>

      <form class="flex flex-col gap-3 rounded-2xl border border-line p-4" @submit.prevent="makeToken">
        <label class="flex flex-col gap-1.5 text-[13px] text-muted">
          {{ t('connect.tokenName') }}
          <input v-model="tokenName" required maxlength="80" :placeholder="t('connect.tokenNamePlaceholder')" class="field h-11 px-4" />
        </label>
        <fieldset class="flex flex-col gap-1.5">
          <legend class="mb-1 text-[13px] text-muted">{{ t('connect.scopes') }}</legend>
          <label class="flex items-start gap-2.5 text-[14px] opacity-70"><input type="checkbox" checked disabled class="mt-1" /><span>{{ t('connect.scopeRead') }}</span></label>
          <label class="flex items-start gap-2.5 text-[14px]"><input v-model="control" type="checkbox" class="mt-1" /><span>{{ t('connect.scopeControl') }}</span></label>
          <label class="flex items-start gap-2.5 text-[14px]"><input v-model="write" type="checkbox" class="mt-1" /><span>{{ t('connect.scopeWrite') }}</span></label>
          <p class="text-[12px] font-light text-muted">{{ t('connect.scopeNever') }}</p>
        </fieldset>
        <label class="flex items-center gap-3 text-[13px] text-muted">
          {{ t('connect.expires') }}
          <select v-model="days" class="pill-select">
            <option v-for="d in [30, 90, 365] as const" :key="d" :value="d">{{ t('connect.days', { n: d }) }}</option>
          </select>
        </label>
        <p v-if="error" role="alert" class="text-[13px] text-danger">{{ error }}</p>
        <button type="submit" class="flex h-11 items-center gap-1.5 self-start rounded-full bg-ink px-5 text-[15px] text-on-ink disabled:opacity-50" :disabled="!tokenName.trim()">
          <KeyRound :size="16" />{{ t('connect.make') }}
        </button>
      </form>

      <ul v-if="tokens.length" class="flex flex-col divide-y divide-line">
        <li v-for="tk in tokens" :key="tk.id" class="flex items-center gap-3 py-3" :class="tk.expired ? 'opacity-60' : ''">
          <span class="flex min-w-0 flex-1 flex-col gap-0.5">
            <span class="truncate text-[15px]">{{ tk.name }} <span class="font-mono text-[12px] text-muted">{{ tk.prefix }}…</span></span>
            <span class="text-[12px] font-light text-muted">
              {{ tk.scopes.map((s) => t(`connect.scope_${s}`)).join(' · ') }} ·
              {{ tk.expired ? t('connect.expired') : t('connect.until', { date: dateTime(tk.expires_at) }) }} ·
              {{ tk.last_used_at ? t('connect.lastUsed', { date: dateTime(tk.last_used_at) }) : t('connect.neverUsed') }}
            </span>
          </span>
          <button type="button" class="grid size-10 flex-none place-items-center rounded-full text-muted hover:bg-surface hover:text-danger" :aria-label="`${t('connect.revoke')}: ${tk.name}`" :title="t('connect.revoke')" @click="revoke(tk)">
            <Trash2 :size="17" :stroke-width="1.5" />
          </button>
        </li>
      </ul>
    </div>
  </div>
</template>
