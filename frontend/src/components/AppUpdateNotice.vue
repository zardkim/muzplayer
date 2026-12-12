<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ArrowUpCircle, ExternalLink, X } from '@lucide/vue'
import { appRelease, appUpdateAvailable, appUrl, loadAppRelease, updateApp, updateFailed, updating } from '../appUpdate'
import { native } from '../native'

// In the Windows / Mac app: a newer app is out (appUpdate.ts). Above the account at the sidebar's
// foot: "update now" (the app downloads, installs and opens it again) and the download page on GitHub.
// Closed, it stays away until a newer one again. Collapsed sidebar: just the icon, with a dot.
defineProps<{ collapsed?: boolean }>()
const { t } = useI18n()
const DOWNLOADS = 'https://github.com/zardkim/muzplayer-app/releases/latest'
const KEY = 'muz.appUpdate.dismissed'
const dismissed = ref(read())
function read(): string | null {
  try {
    return localStorage.getItem(KEY)
  } catch {
    return null
  }
}
function dismiss() {
  dismissed.value = appRelease.value?.version ?? null
  try {
    localStorage.setItem(KEY, dismissed.value ?? '')
  } catch {
    /* storage unavailable: hidden until the page reloads */
  }
}
const shown = computed(() => appUpdateAvailable.value && dismissed.value !== appRelease.value?.version)
const canInstall = computed(() => !!(native?.update && appUrl.value))
onMounted(loadAppRelease)
</script>

<template>
  <div v-if="shown" class="mb-2 flex-none">
    <!-- collapsed sidebar: the icon only (its title says what) -->
    <button
      v-if="collapsed"
      type="button"
      class="relative mx-auto grid size-10 place-items-center rounded-full bg-accent-soft text-accent"
      :aria-label="t('appUpdate.title', { v: appRelease!.version })"
      :title="t('appUpdate.title', { v: appRelease!.version })"
      @click="canInstall ? updateApp() : undefined"
    >
      <ArrowUpCircle :size="20" :stroke-width="1.6" />
      <span class="absolute right-1 top-1 size-2 rounded-full bg-accent" aria-hidden="true" />
    </button>
    <div v-else class="relative flex flex-col gap-2 rounded-2xl border border-accent/40 bg-accent-soft p-3 text-[13px]" role="status">
      <button type="button" class="absolute right-1.5 top-1.5 grid size-7 place-items-center rounded-full text-muted hover:bg-bg/60 hover:text-ink" :aria-label="t('common.close')" :title="t('appUpdate.later')" @click="dismiss">
        <X :size="14" :stroke-width="1.8" />
      </button>
      <span class="flex items-center gap-2 pr-6 font-medium text-ink">
        <ArrowUpCircle :size="17" :stroke-width="1.8" class="flex-none text-accent" />{{ t('appUpdate.title', { v: appRelease!.version }) }}
      </span>
      <span class="font-light text-muted">{{ t('appUpdate.current', { v: native!.version }) }}</span>
      <button
        v-if="canInstall"
        type="button"
        class="flex h-9 items-center justify-center rounded-full bg-ink px-3 text-[13px] text-on-ink disabled:opacity-70"
        :disabled="updating !== null"
        @click="updateApp"
      >
        {{ updating === null ? t('settings.windowsUpdate') : updating >= 1 ? t('settings.windowsInstalling') : t('settings.windowsUpdating', { n: Math.round(updating * 100) }) }}
      </button>
      <span v-if="updating !== null" class="h-1 w-full rounded-full bg-line"><span class="block h-full rounded-full bg-accent transition-[width]" :style="{ width: `${Math.round(updating * 100)}%` }" /></span>
      <p v-if="updateFailed" class="text-danger">{{ t('settings.windowsUpdateFailed') }}</p>
      <a :href="DOWNLOADS" target="_blank" rel="noopener" class="flex items-center gap-1 self-start text-accent underline">
        {{ t('appUpdate.downloads') }}<ExternalLink :size="12" :stroke-width="1.8" />
      </a>
    </div>
  </div>
</template>
