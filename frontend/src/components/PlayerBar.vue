<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ChevronDown, MicVocal, PictureInPicture2, Square } from '@lucide/vue'
import { appConfig } from '../config'
import { native } from '../native'
import { duration } from '../format'
import { useLyrics } from '../stores/lyrics'
import { usePlayer } from '../stores/player'
import { useOnAir } from '../radio'
import { openPlayer, togglePlayer } from '../playerNav'
import { useUi } from '../stores/ui'
import { useSwipe } from '../swipe'
import BookCover from './BookCover.vue'
import MiniCover from './MiniCover.vue'
import LikeButton from './LikeButton.vue'
import PlayerIcons from './PlayerIcons.vue'
import QueueIcon from './QueueIcon.vue'
import SeekBar from './SeekBar.vue'
import SkipIcon from './SkipIcon.vue'
import SpectrumBars from './SpectrumBars.vue'
import StationBadge from './StationBadge.vue'
import VolumeControl from './VolumeControl.vue'
import Marquee from './Marquee.vue'

// Desktop: floating pill at the bottom of the content column, the line being sung above it;
// it can be tucked away (App.vue then shows a small button to bring it back).
// Phone: floating mini player above the tab bar (see App.vue for placement).
defineProps<{ mobile?: boolean }>()
const { t } = useI18n()
const player = usePlayer()
const lyrics = useLyrics()
const ui = useUi()

// bars moving with the song (the PC player's page has its own, larger ones)
const bars = computed(() => (appConfig.spectrum && ui.playerPrefs.spectrum !== 'off' ? ui.playerPrefs.spectrum : null))

const preview = ref<number | null>(null)

const isBook = computed(() => player.mode === 'book' && !!player.book)
const live = computed(() => (player.mode === 'live' ? player.station : null))
const onAir = useOnAir(computed(() => live.value?.id)) // the programme on air, when its broadcaster says

// phone mini player: swipe sideways for the next / previous song, up to open the player, down (or
// the ∨ at its end) to tuck it away (App.vue then shows a small button; it comes back by itself
// when something starts)
const slide = ref(0)
const sliding = ref(false)
const swipe = useSwipe({
  axes: ['x', 'y'],
  allow: (axis) => axis === 'x' ? !isBook.value && !live.value && !!player.current : true,
  move: (axis, dx) => {
    if (axis === 'x') slide.value = dx * 0.6
  },
  end: ({ axis, dx, dy, fast }) => {
    if (axis === 'y') {
      if (dy < -30 && !live.value && (player.current || isBook.value)) ui.playerOpen = true
      else if (dy > 30) ui.barHidden = true
      return
    }
    const go = Math.abs(dx) > 70 || (fast && Math.abs(dx) > 25)
    if (go) (dx < 0 ? player.next() : player.prev())
    sliding.value = true
    slide.value = 0
    window.setTimeout(() => (sliding.value = false), 200)
  },
})
const segLength = computed(() => Math.max(0, player.segment.end - player.segment.start))
const segPos = computed(() => Math.min(segLength.value, Math.max(0, player.bookPos - player.segment.start)))
</script>

<template>
  <!-- phone mini player -->
  <div
    v-if="mobile"
    class="glass relative flex h-[60px] items-center gap-3 overflow-hidden rounded-full pl-2 pr-1.5"
    @touchstart="swipe.onTouchstart"
    @touchmove="swipe.onTouchmove"
    @touchend="swipe.onTouchend"
    @touchcancel="swipe.onTouchcancel"
  >
    <!-- live radio: the station; a tap opens the radio player -->
    <template v-if="live">
      <button type="button" class="flex min-w-0 flex-1 items-center gap-3 text-left" :aria-label="t('player.open')" @click="ui.playerOpen = true">
        <StationBadge :stn="live.stn" :logo="live.logo" class="size-11 text-[12px]" />
        <span class="flex min-w-0 flex-col">
          <Marquee :text="live.name" class="text-[15px]" />
          <span class="flex items-center gap-1.5 text-xs font-light text-muted"><span class="rounded bg-danger px-1 text-[10px] font-bold leading-4 text-white">LIVE</span><span class="truncate">{{ onAir?.title || t('radio.live') }}</span></span>
        </span>
      </button>
      <button type="button" class="grid size-11 place-items-center" :aria-label="player.playing ? t('player.pause') : t('player.play')" @click="player.toggle()">
        <PlayerIcons :name="player.playing ? 'pause' : 'play'" :size="24" :stroke="1.6" />
      </button>
      <button type="button" class="grid size-11 place-items-center" :aria-label="t('radio.stop')" @click="player.stopStation()"><Square :size="16" :stroke-width="2" /></button>
      <button type="button" class="grid w-8 flex-none place-items-center self-stretch text-muted" :aria-label="t('player.hideBar')" @click="ui.barHidden = true"><ChevronDown :size="18" :stroke-width="1.6" /></button>
    </template>
    <template v-else-if="isBook && player.book">
      <button type="button" class="flex min-w-0 flex-1 items-center gap-3 text-left" :aria-label="t('player.open')" @click="ui.playerOpen = true">
        <BookCover :book-id="player.book.id" :has-cover="player.book.has_cover" :version="player.book.cover_v" square rounded="rounded-full" class="size-11 flex-none" />
        <span class="flex min-w-0 flex-col">
          <Marquee :text="player.chapter?.title || player.book.title" class="text-[15px]" />
          <span class="truncate text-xs font-light text-muted">{{ player.chapter ? player.book.title : player.book.authors }}</span>
        </span>
      </button>
      <button type="button" class="grid size-11 place-items-center" :aria-label="player.playing ? t('player.pause') : t('player.play')" @click="player.toggle()">
        <PlayerIcons :name="player.playing ? 'pause' : 'play'" :size="24" :stroke="1.6" />
      </button>
      <button type="button" class="grid size-11 place-items-center" :aria-label="t('player.skipForward', { n: player.skipForward })" @click="player.skip(player.skipForward)">
        <SkipIcon :seconds="player.skipForward" forward :size="26" />
      </button>
      <button type="button" class="grid w-8 flex-none place-items-center self-stretch text-muted" :aria-label="t('player.hideBar')" @click="ui.barHidden = true"><ChevronDown :size="18" :stroke-width="1.6" /></button>
      <span class="absolute inset-x-6 bottom-0 h-[2px] bg-line">
        <span class="block h-full bg-accent" :style="{ width: player.book.duration ? `${(player.bookPos / player.book.duration) * 100}%` : '0%' }" />
      </span>
    </template>
    <template v-else-if="player.current">
      <!-- behind the title and the buttons, faint (the glass is a layer of its own) -->
      <SpectrumBars v-if="bars" small :look="bars" class="pointer-events-none absolute inset-x-7 bottom-[3px] -z-10 h-[46px] w-[calc(100%-3.5rem)] text-accent opacity-30" />
      <div
        class="flex min-w-0 flex-1 items-center gap-3"
        :class="sliding ? 'transition-transform duration-200' : ''"
        :style="slide ? { transform: `translateX(${slide}px)` } : undefined"
      >
        <!-- a press changes its look (cover, CD, record); the rest of the row opens the player -->
        <MiniCover :album-id="player.current.album_id" :has-cover="player.current.has_cover" :version="player.current.cover_v" class="size-11" />
        <button type="button" class="flex min-w-0 flex-1 flex-col self-stretch justify-center text-left" :aria-label="t('player.open')" @click="ui.playerOpen = true">
          <Marquee :text="player.current.title" class="text-[15px]" />
          <span class="truncate text-xs font-light text-muted">{{ player.current.artist || t('common.unknownArtist') }}</span>
        </button>
      </div>
      <button type="button" class="grid size-11 place-items-center" :aria-label="player.playing ? t('player.pause') : t('player.play')" @click="player.toggle()">
        <PlayerIcons :name="player.playing ? 'pause' : 'play'" :size="24" :stroke="1.6" />
      </button>
      <button type="button" class="grid size-11 place-items-center" :aria-label="t('player.queue')" @click="ui.queueOpen = true">
        <QueueIcon />
      </button>
      <button type="button" class="grid w-8 flex-none place-items-center self-stretch text-muted" :aria-label="t('player.hideBar')" @click="ui.barHidden = true"><ChevronDown :size="18" :stroke-width="1.6" /></button>
      <span class="absolute inset-x-6 bottom-0 h-[2px] bg-line">
        <span class="block h-full bg-accent" :style="{ width: player.duration ? `${(player.currentTime / player.duration) * 100}%` : '0%' }" />
      </span>
    </template>
    <template v-else>
      <span class="min-w-0 flex-1 truncate pl-3 text-[15px] font-light text-muted">{{ t('player.notPlaying') }}</span>
      <button type="button" class="grid size-11 place-items-center text-muted" :aria-label="t('player.hideBar')" @click="ui.barHidden = true"><ChevronDown :size="20" :stroke-width="1.6" /></button>
      <span class="grid size-11 place-items-center text-subtle"><PlayerIcons name="play" /></span>
      <button type="button" class="grid size-11 place-items-center" :aria-label="t('player.queue')" @click="ui.queueOpen = true"><QueueIcon /></button>
    </template>
  </div>

  <!-- desktop floating player: audiobook -->
  <!-- desktop: live radio -->
  <div v-else-if="live" :aria-label="t('player.nowPlaying')" class="glass flex h-[76px] items-center gap-4 rounded-full px-3.5">
    <button type="button" class="flex min-w-0 flex-1 items-center gap-3.5 text-left" :aria-label="t('player.open')" @click="ui.playerOpen = true">
      <StationBadge :stn="live.stn" :logo="live.logo" class="size-[52px] text-[14px]" />
      <span class="flex min-w-0 flex-col">
        <Marquee :text="live.name" class="text-[15px]" />
        <span class="flex items-center gap-1.5 text-[13px] font-light text-muted"><span class="rounded bg-danger px-1 text-[10px] font-bold leading-4 text-white">LIVE</span>{{ player.playing ? t('radio.onAir') : t('radio.paused') }}</span>
      </span>
    </button>
    <button type="button" class="grid size-12 place-items-center" :aria-label="player.playing ? t('player.pause') : t('player.play')" @click="player.toggle()">
      <PlayerIcons :name="player.playing ? 'pause' : 'play'" :size="28" :stroke="1.6" />
    </button>
    <button type="button" class="grid size-11 place-items-center" :aria-label="t('radio.stop')" :title="t('radio.stop')" @click="player.stopStation()"><Square :size="18" :stroke-width="2" /></button>
    <VolumeControl />
    <button type="button" class="grid size-9 place-items-center rounded-full text-muted hover:bg-surface hover:text-ink" :aria-label="t('player.hideBar')" :title="t('player.hideBar')" @click="ui.barHidden = true">
      <ChevronDown :size="18" :stroke-width="1.6" />
    </button>
  </div>
  <div v-else-if="isBook && player.book" :aria-label="t('player.nowPlaying')" class="glass flex h-[76px] items-center gap-4 rounded-full px-3.5">
    <button type="button" class="size-[52px] flex-none" :aria-label="t('player.open')" @click="ui.playerOpen = true">
      <BookCover :book-id="player.book.id" :has-cover="player.book.has_cover" :version="player.book.cover_v" square rounded="rounded-full" />
    </button>
    <RouterLink :to="{ name: 'book', params: { id: player.book.id } }" class="flex w-52 min-w-0 flex-col">
      <Marquee :text="player.chapter?.title || player.book.title" class="text-[15px]" />
      <span class="truncate text-[13px] font-light text-muted">{{ player.chapter ? player.book.title : player.book.authors }}</span>
    </RouterLink>
    <div class="flex items-center">
      <button type="button" class="grid size-11 place-items-center" :aria-label="t('player.skipBack', { n: player.skipBack })" @click="player.skip(-player.skipBack)"><SkipIcon :seconds="player.skipBack" :size="28" /></button>
      <button type="button" class="grid size-12 place-items-center" :aria-label="player.playing ? t('player.pause') : t('player.play')" @click="player.toggle()">
        <PlayerIcons :name="player.playing ? 'pause' : 'play'" :size="28" :stroke="1.6" />
      </button>
      <button type="button" class="grid size-11 place-items-center" :aria-label="t('player.skipForward', { n: player.skipForward })" @click="player.skip(player.skipForward)"><SkipIcon :seconds="player.skipForward" forward :size="28" /></button>
    </div>
    <div class="flex min-w-0 flex-1 items-center gap-2.5 font-display text-xs text-muted">
      <span class="w-12 text-right">{{ duration(preview ?? segPos) }}</span>
      <SeekBar :value="segPos" :max="segLength" :label="t('player.seek')" @change="(v) => player.seekBook(player.segment.start + v)" @preview="(v) => (preview = v)" />
      <span class="w-12">-{{ duration(segLength - (preview ?? segPos)) }}</span>
    </div>
    <button type="button" class="h-9 rounded-full border border-line-strong px-3 font-display text-[13px]" :aria-label="t('player.speed')" @click="ui.playerOpen = true">{{ player.rate }}×</button>
    <VolumeControl />
    <button type="button" class="grid size-9 place-items-center rounded-full text-muted hover:bg-surface hover:text-ink" :aria-label="t('player.hideBar')" :title="t('player.hideBar')" @click="ui.barHidden = true">
      <ChevronDown :size="18" :stroke-width="1.6" />
    </button>
  </div>

  <!-- desktop floating player, the line being sung (synced lyrics) on a line of its own above it;
       a click on the line opens the lyrics -->
  <div v-else-if="player.current" class="pointer-events-none flex flex-col items-center gap-2">
  <button
    v-if="lyrics.line"
    type="button"
    class="glass pointer-events-auto max-w-full truncate rounded-full px-5 py-2 text-[15px] text-accent hover:underline"
    :aria-label="t('player.showLyrics')"
    @click="openPlayer('lyrics')"
  >{{ lyrics.line }}</button>
  <div :aria-label="t('player.nowPlaying')" class="glass pointer-events-auto relative flex h-[76px] w-full items-center gap-3 rounded-full px-3.5 xl:gap-4">
    <MiniCover :album-id="player.current.album_id" :has-cover="player.current.has_cover" :version="player.current.cover_v" class="size-[52px]" />
    <div class="flex w-28 min-w-0 flex-col xl:w-52">
      <!-- the title opens the player (the cover changes its look) -->
      <button type="button" class="min-w-0 text-left" :aria-label="t('player.open')" :aria-pressed="$route.name === 'playing'" @click="togglePlayer()">
        <Marquee :text="player.current.title" class="text-[15px]" />
      </button>
      <RouterLink
        v-if="player.current.artist_id"
        :to="{ name: 'artist', params: { id: player.current.artist_id } }"
        class="truncate text-[13px] font-light text-muted hover:text-ink"
      >{{ player.current.artist }}</RouterLink>
      <span v-else class="truncate text-[13px] font-light text-muted">{{ player.current.artist || t('common.unknownArtist') }}</span>
    </div>
    <template v-if="bars && $route.name !== 'playing'">
      <SpectrumBars small :look="bars" class="hidden h-8 w-28 flex-none text-accent xl:block" />
      <!-- narrow PC windows: no room beside the title, so behind it all, as on the phone -->
      <SpectrumBars small :look="bars" class="pointer-events-none absolute inset-x-9 bottom-1 -z-10 h-14 w-[calc(100%-4.5rem)] text-accent opacity-30 xl:hidden" />
    </template>
    <LikeButton :track="player.current" :size="20" box="size-10" />
    <div class="flex items-center">
      <button type="button" class="grid size-11 place-items-center" :aria-label="t('player.prev')" @click="player.prev()"><PlayerIcons name="prev" :stroke="1.3" /></button>
      <button type="button" class="grid size-12 place-items-center" :aria-label="player.playing ? t('player.pause') : t('player.play')" @click="player.toggle()">
        <PlayerIcons :name="player.playing ? 'pause' : 'play'" :size="28" :stroke="1.6" />
      </button>
      <button type="button" class="grid size-11 place-items-center" :aria-label="t('player.next')" @click="player.next()"><PlayerIcons name="next" :stroke="1.3" /></button>
    </div>
    <div class="flex min-w-0 flex-1 flex-col justify-center">
      <div class="hidden items-center gap-2.5 font-display text-xs text-muted xl:flex">
        <span class="w-9 text-right">{{ duration(preview ?? player.currentTime) }}</span>
        <SeekBar :value="player.currentTime" :max="player.duration" :label="t('player.seek')" @change="player.seek" @preview="(v) => (preview = v)" />
        <span class="w-9">{{ duration(player.duration) }}</span>
      </div>
      <span class="hidden whitespace-nowrap text-center font-display text-xs text-muted lg:inline xl:hidden">{{ duration(preview ?? player.currentTime) }} / {{ duration(player.duration) }}</span>
    </div>
    <!-- narrow PC windows: the seek bar runs along the bottom edge instead -->
    <div class="absolute inset-x-10 -bottom-1.5 xl:hidden">
      <SeekBar :value="player.currentTime" :max="player.duration" :label="t('player.seek')" @change="player.seek" @preview="(v) => (preview = v)" />
    </div>
    <VolumeControl v-if="ui.playerPrefs.showVolume" class="hidden lg:block" />
    <button type="button" class="hidden size-10 place-items-center rounded-full hover:bg-surface xl:grid" :aria-label="t('player.lyrics')" :title="t('player.lyrics')" @click="openPlayer('lyrics')">
      <MicVocal :size="19" :stroke-width="1.3" />
    </button>
    <button type="button" class="grid size-10 place-items-center rounded-full hover:bg-surface" :aria-label="t('player.queue')" :title="t('player.queue')" @click="openPlayer('queue')">
      <QueueIcon />
    </button>
    <!-- the Windows / Mac app (0.6.0 and later): its mini player, above other windows -->
    <button v-if="native?.toggleMini" type="button" class="grid size-10 place-items-center rounded-full hover:bg-surface" :aria-label="t('player.miniPlayer')" :title="t('player.miniPlayer')" @click="native.toggleMini()">
      <PictureInPicture2 :size="19" :stroke-width="1.3" />
    </button>
    <button v-if="$route.name !== 'playing'" type="button" class="grid size-9 place-items-center rounded-full text-muted hover:bg-surface hover:text-ink" :aria-label="t('player.hideBar')" :title="t('player.hideBar')" @click="ui.barHidden = true">
      <ChevronDown :size="18" :stroke-width="1.6" />
    </button>
  </div>
  </div>
</template>
