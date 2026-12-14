<script lang="ts">
import { ref } from 'vue'
// the card whose YouTube video plays (one at a time; the same video may be on a page twice)
const playingCard = ref<symbol | null>(null)
</script>

<script setup lang="ts">
import { onDeactivated, onUnmounted, watch } from 'vue'
import { usePlayer } from '../stores/player'
import { useUi } from '../stores/ui'
import type { VideoListItem } from '../types'
import { youtubeApi, type YTPlayer } from '../youtube'

// A YouTube video's card on a phone or a tablet (VideoCard): YouTube's own player in place of the
// picture, so its play button starts it at once with the sound on (a picture of ours first, then
// YouTube's player, took a second press: the browser lets only a press on the player itself start
// it with sound). The frame loads when the card nears the screen. One plays at a time; the music
// pauses while it plays, and it stops when the large player opens or the page is left.
const props = defineProps<{ video: VideoListItem }>()
const ui = useUi()
const player = usePlayer()
const me = Symbol()
const src = `https://www.youtube-nocookie.com/embed/${props.video.youtube_id}?playsinline=1&rel=0&enablejsapi=1&origin=${encodeURIComponent(location.origin)}`
let yt: YTPlayer | null = null

// its events (playing, ended) through YouTube's API, once the frame has loaded
async function attach(e: Event) {
  if (yt) return
  const frame = e.target as HTMLIFrameElement
  const YT = await youtubeApi()
  if (!frame.isConnected) return
  yt = new YT.Player(frame, {
    events: {
      onStateChange: (ev: { data: number }) => {
        if (ev.data !== YT.PlayerState.PLAYING) return
        playingCard.value = me
        ui.inlineVideo = null // a NAS file playing in its card stops
        if (player.playing) player.toggle()
      },
    },
  })
}
function stop() {
  yt?.pauseVideo?.()
  if (playingCard.value === me) playingCard.value = null
}
watch(playingCard, (card) => card !== me && card !== null && yt?.pauseVideo?.())
watch(() => ui.inlineVideo, (id) => id !== null && stop())
watch(() => ui.videoQueue, (q) => q && stop())
onDeactivated(stop)
onUnmounted(() => {
  if (playingCard.value === me) playingCard.value = null
  yt = null // (not destroy(): that takes the frame out, and the frame is Vue's)
})
</script>

<template>
  <iframe
    :src="src"
    :title="video.title"
    loading="lazy"
    allow="autoplay; encrypted-media; fullscreen; picture-in-picture"
    allowfullscreen
    referrerpolicy="strict-origin-when-cross-origin"
    class="aspect-video w-full overflow-hidden rounded-xl border-0 bg-black"
    @load="attach"
  />
</template>
