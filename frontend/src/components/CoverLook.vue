<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { usePlayer } from '../stores/player'
import { COVER_LOOKS, useUi } from '../stores/ui'
import CoverArt from './CoverArt.vue'

// The player page's cover: the cover as it is, a CD or a record turning while the song plays.
// A press steps to the next look (kept with the other player options).
withDefaults(defineProps<{ albumId: number | null; hasCover: boolean; version?: number; size?: 'thumb' | 'large'; rounded?: string }>(), {
  size: 'large',
  rounded: 'rounded-2xl',
})
const { t } = useI18n()
const ui = useUi()
const player = usePlayer()
const look = computed(() => ui.playerPrefs.coverLook ?? 'cover')
const next = computed(() => COVER_LOOKS[(COVER_LOOKS.indexOf(look.value) + 1) % COVER_LOOKS.length])

function cycle() {
  ui.playerPrefs.coverLook = next.value
}
</script>

<template>
  <button
    type="button"
    class="cover-look relative block aspect-square flex-none"
    :class="[look, player.playing ? 'spinning' : '', look === 'cover' ? rounded : 'rounded-full']"
    :aria-label="t('player.coverLook', { look: t(`player.coverLooks.${look}`), next: t(`player.coverLooks.${next}`) })"
    :title="t('player.coverLook', { look: t(`player.coverLooks.${look}`), next: t(`player.coverLooks.${next}`) })"
    @click.stop="cycle"
  >
    <CoverArt v-if="look === 'cover'" :album-id="albumId" :has-cover="hasCover" :version="version" :size="size" :rounded="rounded" class="size-full" />
    <span v-else class="disc absolute inset-0 overflow-hidden rounded-full">
      <!-- the record: grooves, the cover as its label -->
      <template v-if="look === 'vinyl'">
        <span class="turn grooves absolute inset-0 rounded-full" />
        <span class="turn absolute inset-[26%]"><CoverArt :album-id="albumId" :has-cover="hasCover" :version="version" :size="size" rounded="rounded-full" class="size-full" /></span>
      </template>
      <!-- the CD: the cover printed on it, a shine and the hole -->
      <template v-else>
        <CoverArt :album-id="albumId" :has-cover="hasCover" :version="version" :size="size" rounded="rounded-full" class="size-full" />
        <span class="shine absolute inset-0 rounded-full" />
        <span class="absolute inset-[34%] rounded-full bg-white/35 ring-1 ring-black/10" />
      </template>
      <span class="hole absolute inset-[43%] rounded-full bg-bg ring-1 ring-black/20" />
    </span>
  </button>
</template>

<style scoped>
.grooves {
  background:
    radial-gradient(circle, transparent 30%, rgb(255 255 255 / 0.10) 31%, transparent 33%),
    repeating-radial-gradient(circle, #141414 0 1.5px, #262626 1.5px 3px);
  box-shadow: inset 0 0 0 1px rgb(255 255 255 / 0.08);
}
.vinyl .disc::after {
  /* the light on the record stays still while it turns */
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 9999px;
  background: conic-gradient(from 30deg, transparent 0 10%, rgb(255 255 255 / 0.12) 14%, transparent 20% 60%, rgb(255 255 255 / 0.10) 64%, transparent 70%);
  pointer-events: none;
}
.shine {
  background: conic-gradient(from 0deg, rgb(255 255 255 / 0) 0%, rgb(255 255 255 / 0.35) 8%, rgb(255 255 255 / 0) 18%, rgb(255 255 255 / 0) 50%, rgb(255 255 255 / 0.3) 58%, rgb(255 255 255 / 0) 68%);
  mix-blend-mode: soft-light;
}
.cd .disc {
  box-shadow: inset 0 0 0 1px rgb(255 255 255 / 0.25);
}
.cd .disc,
.vinyl .turn {
  animation: spin 4.8s linear infinite;
  animation-play-state: paused;
}
.vinyl .turn {
  animation-duration: 3.6s;
}
.spinning .disc,
.spinning .turn {
  animation-play-state: running;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .disc,
  .turn {
    animation: none !important;
  }
}
</style>
