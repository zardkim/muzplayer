<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { usePlayer } from '../stores/player'
import { COVER_LOOKS, useUi } from '../stores/ui'
import CoverArt from './CoverArt.vue'

// The player page's cover: the cover as it is, a CD, a record (its tonearm on it while the song plays)
// or a cassette (its reels turning), turning only while the song plays.
// A press steps to the next look (kept with the other player options).
withDefaults(defineProps<{ albumId: number | null; hasCover: boolean; version?: number; size?: 'thumb' | 'large'; rounded?: string }>(), {
  size: 'large',
  rounded: 'rounded-2xl',
})
const { t } = useI18n()
const ui = useUi()
const player = usePlayer()
const look = computed(() => ui.playerPrefs.coverLook ?? 'cover')
// how far the song is: the cassette's tape goes from one reel to the other
const progress = computed(() => (player.duration > 0 ? Math.min(1, Math.max(0, player.currentTime / player.duration)) : 0))
const next = computed(() => COVER_LOOKS[(COVER_LOOKS.indexOf(look.value) + 1) % COVER_LOOKS.length])

function cycle() {
  ui.playerPrefs.coverLook = next.value
}
</script>

<template>
  <button
    type="button"
    class="cover-look relative block aspect-square flex-none"
    :class="[look, player.playing ? 'spinning' : '', look === 'cover' ? rounded : look === 'cassette' ? 'shadow-none!' : 'rounded-full']"
    :aria-label="t('player.coverLook', { look: t(`player.coverLooks.${look}`), next: t(`player.coverLooks.${next}`) })"
    :title="t('player.coverLook', { look: t(`player.coverLooks.${look}`), next: t(`player.coverLooks.${next}`) })"
    @click.stop="cycle"
  >
    <CoverArt v-if="look === 'cover'" :album-id="albumId" :has-cover="hasCover" :version="version" :size="size" :rounded="rounded" class="size-full" />
    <!-- the cassette: the cover as its label, two reels turning in its window -->
    <span v-else-if="look === 'cassette'" class="deck absolute inset-x-0 top-[17%] bottom-[17%] rounded-[7%]">
      <span class="absolute inset-x-[5%] top-[7%] h-[60%] overflow-hidden rounded-[5%]">
        <CoverArt :album-id="albumId" :has-cover="hasCover" :version="version" :size="size" rounded="rounded-none" class="absolute inset-x-0 top-1/2 w-full -translate-y-1/2" />
      </span>
      <span class="window absolute inset-x-[20%] top-[31%] h-[30%] overflow-hidden rounded-full">
        <!-- the tape wound on each side: from the left to the right as the song goes on -->
        <span class="tape turn" :style="{ left: '22%', height: `${118 - 48 * progress}%` }" />
        <span class="tape turn" :style="{ left: '78%', height: `${70 + 48 * progress}%` }" />
        <span class="ribbon" />
        <svg v-for="side in ['left', 'right']" :key="side" class="reel turn" :class="side" viewBox="0 0 20 20" aria-hidden="true">
          <circle cx="10" cy="10" r="9" fill="#f2f2f2" />
          <circle cx="10" cy="10" r="4.2" fill="#2b2b2b" />
          <rect v-for="a in [0, 60, 120, 180, 240, 300]" :key="a" x="9.2" y="4.4" width="1.6" height="2.4" fill="#f2f2f2" :transform="`rotate(${a} 10 10)`" />
        </svg>
      </span>
      <span class="foot absolute inset-x-[17%] bottom-0 h-[19%]" />
      <span v-for="x in ['left-[3%]', 'right-[3%]']" :key="x" class="absolute top-[3%] size-[3.5%] rounded-full bg-white/25" :class="x" />
    </span>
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
    <!-- the tonearm: on the record while the song plays, lifted aside when it stops -->
    <svg v-if="look === 'vinyl'" class="arm pointer-events-none absolute inset-0 size-full" viewBox="0 0 100 100" aria-hidden="true">
      <circle cx="89" cy="11" r="7" fill="#9a9a9a" stroke="#555" stroke-width="1" />
      <circle cx="89" cy="11" r="2.6" fill="#444" />
      <path d="M89 11 L83 60 L74 73" fill="none" stroke="#d9d9d9" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />
      <path d="M89 11 L83 60 L74 73" fill="none" stroke="#7a7a7a" stroke-width="0.8" stroke-linecap="round" stroke-linejoin="round" />
      <rect x="69.5" y="70" width="7" height="10" rx="1.2" fill="#555" stroke="#2a2a2a" stroke-width="0.6" transform="rotate(35 73 75)" />
    </svg>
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
.arm {
  transform-origin: 89% 11%;
  transform: rotate(-28deg);
  transition: transform 0.8s ease-in-out;
  filter: drop-shadow(0 2px 2px rgb(0 0 0 / 0.35));
}
.spinning .arm {
  transform: rotate(0deg);
}
.deck {
  background: linear-gradient(#333, #242424);
  box-shadow: 0 14px 34px rgb(0 0 0 / 0.35), inset 0 0 0 1px rgb(255 255 255 / 0.08);
}
.window {
  background: rgb(18 18 18 / 0.9);
  box-shadow: inset 0 0 0 1px rgb(255 255 255 / 0.15);
}
.tape {
  position: absolute;
  top: 50%;
  aspect-ratio: 1;
  border-radius: 9999px;
  translate: -50% -50%;
  /* wound tape: rings, and a sheen that shows it turning */
  background:
    conic-gradient(from 0deg, rgb(255 255 255 / 0.14), transparent 18%, transparent 50%, rgb(255 255 255 / 0.1) 62%, transparent 75%),
    repeating-radial-gradient(circle, #4d321c 0 1px, #5e3d22 1px 2px);
  transition: height 0.9s linear;
}
.ribbon {
  position: absolute;
  left: 22%;
  right: 22%;
  bottom: 6%;
  height: 4%;
  background: #4d321c;
}
.reel {
  position: absolute;
  top: 10%;
  height: 80%;
  aspect-ratio: 1;
  translate: -50% 0;
}
.reel.left {
  left: 22%;
}
.reel.right {
  left: 78%;
}
.deck .turn {
  animation: spin 4s linear infinite;
  animation-play-state: paused;
}
.spinning .deck .turn {
  animation-play-state: running;
}
.foot {
  background: #1c1c1c;
  clip-path: polygon(7% 0, 93% 0, 100% 100%, 0 100%);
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
  .arm {
    transition: none;
  }
}
</style>
