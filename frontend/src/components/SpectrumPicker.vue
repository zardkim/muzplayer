<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Palette } from '@lucide/vue'
import { SPECTRUM_COLORS, swatch } from '../spectrumColors'
import { useUi } from '../stores/ui'

// On the player: how the bars that move with the music look — dots or bars, their colour, or none.
defineProps<{ up?: boolean }>()
const { t } = useI18n()
const ui = useUi()
const open = ref(false)
const box = ref<HTMLElement | null>(null)
const outside = (e: Event) => {
  if (!box.value?.contains(e.target as Node)) open.value = false
}
const key = (e: KeyboardEvent) => e.key === 'Escape' && (open.value = false)
function stop() {
  document.removeEventListener('pointerdown', outside, true)
  document.removeEventListener('keydown', key)
}
watch(open, (on) => {
  stop()
  if (!on) return
  document.addEventListener('pointerdown', outside, true)
  document.addEventListener('keydown', key)
})
onUnmounted(stop)
</script>

<template>
  <div ref="box" class="relative flex-none">
    <button type="button" class="grid size-9 place-items-center rounded-full text-soft hover:bg-surface-2 hover:text-ink" :aria-label="t('spectrum.change')" :aria-expanded="open" @click="open = !open">
      <Palette :size="18" :stroke-width="1.5" />
    </button>
    <div v-if="open" class="absolute right-0 z-30 flex w-[252px] flex-col gap-3 rounded-2xl border border-line bg-bg p-4 shadow-xl" :class="up ? 'bottom-full mb-2' : 'top-full mt-2'" data-no-pull>
      <div class="flex gap-1.5" role="group" :aria-label="t('spectrum.shape')">
        <button
          v-for="x in (['dots', 'bars', 'off'] as const)"
          :key="x"
          type="button"
          class="h-8 flex-1 rounded-full border text-[13px]"
          :class="ui.playerPrefs.spectrum === x ? 'border-ink bg-ink text-on-ink' : 'border-line-strong'"
          :aria-pressed="ui.playerPrefs.spectrum === x"
          @click="ui.playerPrefs.spectrum = x"
        >{{ t(`settings.spectrum_${x}`) }}</button>
      </div>
      <div class="grid grid-cols-6 gap-2" role="group" :aria-label="t('spectrum.color')" :class="ui.playerPrefs.spectrum === 'off' ? 'pointer-events-none opacity-40' : ''">
        <button
          v-for="c in SPECTRUM_COLORS"
          :key="c"
          type="button"
          class="size-[30px] rounded-full border border-line-strong"
          :class="ui.playerPrefs.spectrumColor === c ? 'ring-2 ring-ink ring-offset-2 ring-offset-bg' : ''"
          :style="{ background: swatch(c) }"
          :aria-label="t(`spectrum.${c}`)"
          :aria-pressed="ui.playerPrefs.spectrumColor === c"
          @click="ui.playerPrefs.spectrumColor = c"
        />
      </div>
    </div>
  </div>
</template>
