<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Shuffle } from '@lucide/vue'
import { api, query } from '../api'
import { errorMessage } from '../i18n'
import { usePlayer } from '../stores/player'
import { useUi } from '../stores/ui'
import type { Track } from '../types'
import PlayerIcons from './PlayerIcons.vue'

// Play a whole theme category (every theme folder in it, in the list's order), or shuffle it.
// The songs are fetched on the press, not with the page.
const props = defineProps<{ source: string; kind?: 'theme' | 'chart'; label?: string }>()
const { t } = useI18n()
const player = usePlayer()
const ui = useUi()
const busy = ref(false)

async function play(shuffle: boolean) {
  if (busy.value) return
  busy.value = true
  try {
    const r = await api<{ tracks: Track[] }>(`/charts/group-tracks${query({ kind: props.kind ?? 'theme', source: props.source })}`)
    if (!r.tracks.length) return ui.notify(t('charts.groupEmpty'), true)
    player.playTracks(r.tracks, 0, { shuffle, anywhere: true })
  } catch (e) {
    ui.notify(errorMessage(e), true)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <span class="flex items-center gap-2">
    <button
      type="button"
      class="flex h-[38px] items-center gap-1.5 rounded-full bg-ink pl-3.5 pr-4 text-[14px] text-on-ink disabled:opacity-50"
      :disabled="busy"
      :title="t('charts.playGroup')"
      @click="play(false)"
    >
      <PlayerIcons name="play" :size="15" :stroke="2" /><span class="max-w-[60vw] truncate">{{ label ?? t('charts.playGroup') }}</span>
    </button>
    <button
      type="button"
      class="grid size-[38px] flex-none place-items-center rounded-full border border-line-strong hover:border-ink disabled:opacity-50"
      :disabled="busy"
      :aria-label="t('charts.shuffleGroup')"
      :title="t('charts.shuffleGroup')"
      @click="play(true)"
    >
      <Shuffle :size="18" :stroke-width="1.5" />
    </button>
  </span>
</template>
