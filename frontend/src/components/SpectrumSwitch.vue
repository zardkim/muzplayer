<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { AudioLines } from '@lucide/vue'
import SpectrumBars from './SpectrumBars.vue'
import { CYCLE } from '../spectrumColors'
import { useUi } from '../stores/ui'

// On the player: the bars that move with the music; a click on them goes to the next colour — the
// cover's one, two or three colours, a rainbow — then off (a small button stays to turn them on again).
// Their shape (dots or bars) and the other colours are in Settings → player.
defineProps<{ live?: boolean; dark?: boolean }>()
const { t } = useI18n()
const ui = useUi()
const now = computed(() => {
  const p = ui.playerPrefs
  if (p.spectrum === 'off') return 'off'
  return (CYCLE as readonly string[]).includes(p.spectrumColor) ? p.spectrumColor : 'cover' // one of Settings' plain ones: a single colour too
})
const next = computed(() => CYCLE[(CYCLE.indexOf(now.value as (typeof CYCLE)[number]) + 1) % CYCLE.length])
const name = (c: string) => t(c === 'off' ? 'settings.spectrum_off' : `spectrum.${c}`)

function go() {
  const p = ui.playerPrefs
  const to = next.value
  if (to === 'off') {
    if (p.spectrum !== 'off') p.spectrumShape = p.spectrum
    p.spectrum = 'off'
    return
  }
  if (p.spectrum === 'off') p.spectrum = p.spectrumShape ?? 'dots'
  p.spectrumColor = to
}
</script>

<template>
  <button
    type="button"
    class="flex min-w-0 items-end rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2"
    :aria-label="t('spectrum.cycle', { now: name(now), next: name(next) })"
    @click="go"
  >
    <SpectrumBars v-if="ui.playerPrefs.spectrum !== 'off'" :live="live" :dark="dark" :look="ui.playerPrefs.spectrum" class="h-full w-full" />
    <span v-else class="grid size-9 flex-none place-items-center rounded-full text-soft hover:bg-surface-2 hover:text-ink">
      <AudioLines :size="18" :stroke-width="1.5" />
    </span>
  </button>
</template>
