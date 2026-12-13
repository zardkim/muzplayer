<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Maximize2, X } from '@lucide/vue'
import { youtubeEmbed } from '../pip'
import { useUi } from '../stores/ui'
import { bindFileVolume } from '../videoVolume'

// The floating picture-in-picture player (ui.pip; pip.ts, where the browser has no PiP window): a
// small video in the corner, above the player bar, staying while pages change. ⤢: the large player.
const { t } = useI18n()
const ui = useUi()
const pip = ui.pip!
function expand() {
  ui.videoQueue = { items: [pip.video], start: 0 }
  ui.pip = null
}
</script>

<template>
  <div
    class="fixed bottom-[calc(env(safe-area-inset-bottom)+180px)] right-3 z-40 w-[min(62vw,340px)] overflow-hidden rounded-xl bg-black shadow-2xl ring-1 ring-black/20 md:bottom-28 md:right-6 md:w-[360px]"
    role="region"
    :aria-label="t('videos.pip')"
  >
    <div class="relative aspect-video">
      <iframe
        v-if="pip.video.youtube_id"
        :src="youtubeEmbed(pip.video.youtube_id, pip.start)"
        :title="pip.video.title"
        allow="autoplay; encrypted-media; fullscreen; picture-in-picture"
        allowfullscreen
        referrerpolicy="strict-origin-when-cross-origin"
        class="absolute inset-0 h-full w-full border-0"
      />
      <video
        v-else
        :src="`/api/v1/videos/${pip.video.id}/file#t=${pip.start}`"
        controls
        autoplay
        playsinline
        class="absolute inset-0 h-full w-full"
        @loadstart="bindFileVolume($event.target as HTMLVideoElement)"
        @ended="ui.pip = null"
      />
      <div class="absolute right-1.5 top-1.5 flex gap-1">
        <button type="button" class="grid size-8 place-items-center rounded-full bg-black/60 text-white" :aria-label="t('videos.openLarge')" :title="t('videos.openLarge')" @click="expand">
          <Maximize2 :size="15" />
        </button>
        <button type="button" class="grid size-8 place-items-center rounded-full bg-black/60 text-white" :aria-label="t('videos.pipClose')" :title="t('videos.pipClose')" @click="ui.pip = null">
          <X :size="16" />
        </button>
      </div>
    </div>
    <p class="truncate px-3 py-1.5 text-[12px] text-white/80">{{ pip.video.title }}</p>
  </div>
</template>
