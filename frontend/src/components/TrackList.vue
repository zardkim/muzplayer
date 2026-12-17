<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ArrowDown, ArrowUp, Ban, Clapperboard, Disc3, EllipsisVertical, Flame, Heart, Info, ListEnd, ListPlus, ListStart, MicVocal, Star, Trash2, TriangleAlert } from '@lucide/vue'
import { errorMessage } from '../i18n'
import { duration } from '../format'
import { openPlayer } from '../playerNav'
import { useProgressive } from '../progressive'
import { useAuth } from '../stores/auth'
import { useLibrary } from '../stores/library'
import { usePlayer } from '../stores/player'
import { useUi } from '../stores/ui'
import type { Track } from '../types'
import { useLongPress, useSwipe } from '../swipe'
import CoverArt from './CoverArt.vue'
import StarRating from './StarRating.vue'
import TrackInfoSheet from './TrackInfoSheet.vue'
import YoutubeIcon from './YoutubeIcon.vue'

const props = withDefaults(
  defineProps<{
    tracks: Track[]
    showCover?: boolean
    showAlbum?: boolean
    numbered?: boolean // show track_no instead of the list position
    discs?: boolean // more than one disc (an album's, a theme's CD folders): a heading before each disc's songs
    ranked?: boolean // chart or theme: show chart_position, or the list position when some are missing or the same
    editable?: boolean // playlist mode: remove / move up / move down
    excludable?: boolean // a smart playlist made from my taste: "not in my smart playlists"
    videoButtons?: boolean // album page: every song gets the YouTube button (grey: none yet, find and add)
  }>(),
  { showCover: true, showAlbum: true },
)
const emit = defineEmits<{ remove: [index: number]; move: [index: number, dir: -1 | 1]; transfer: [indexes: number[]]; exclude: [index: number] }>()

const { t } = useI18n()
const player = usePlayer()
const library = useLibrary()
const ui = useUi()
const isAdmin = computed(() => !!useAuth().user?.is_admin) // only an admin finds and adds videos
// rows (i stays the index into props.tracks: play, select and the menu use the whole list)
const shown = useProgressive(() => props.tracks)
// a song's disc: a chart's or theme's CD folder, else its tag
const discOf = (tr: Track) => tr.chart_disc ?? tr.disc_no ?? 1
// the ranks are shown only when every song has its own on its disc ("1-01", "1-02", "2-01" read as 1, 1, 2 were disc numbers)
const ranks = computed(() => {
  const p = props.tracks.map((tr) => tr.chart_position)
  const keys = props.tracks.map((tr) => `${props.discs ? discOf(tr) : 0}-${tr.chart_position}`)
  return p.every((n) => n != null) && new Set(keys).size === keys.length
})
// row labels looked up once per list, not several times per row (a long list spent much of its time here)
const L = computed(() => ({
  select: t('common.select'), scanError: t('common.scanError'), play: t('common.play'), videos: t('videos.play'), findVideos: t('videos.trackVideo'), lyrics: t('lyricsSheet.show'), missing: t('common.missingFile'),
  unknownArtist: t('common.unknownArtist'), unknownAlbum: t('common.unknownAlbum'),
  favAdd: t('common.favoriteAdd'), popular: t('common.popular'), favRemove: t('common.favoriteRemove'), more: t('common.moreActions'),
}))
const menuOpen = ref<number | null>(null)
const infoOf = ref<Track | null>(null) // the song menu's "info": its file, encoding and tags
const menuUp = ref(false) // rows low on the screen open their menu upwards, clear of the player bar

// ---- multi-select (checkbox column on wider screens) ----
const selected = ref(new Set<number>())
watch(() => props.tracks, () => selected.value.clear())
const selectedTracks = computed(() => props.tracks.filter((tr, i) => selected.value.has(i) && !tr.missing))
const allSelected = computed(() => props.tracks.length > 0 && selected.value.size === props.tracks.length)
function toggleSelect(i: number) {
  const s = new Set(selected.value)
  if (s.has(i)) s.delete(i)
  else s.add(i)
  selected.value = s
}
function toggleAll() {
  selected.value = allSelected.value ? new Set() : new Set(props.tracks.map((_, i) => i))
}
function bulk(fn: (tracks: Track[]) => void) {
  fn(selectedTracks.value)
  selected.value = new Set()
}

function play(i: number) {
  if (props.tracks[i].missing) return
  player.playTracks(props.tracks, i)
}

async function fav(track: Track) {
  try {
    await library.toggleFavorite(track)
  } catch (e) {
    ui.notify(errorMessage(e), true)
  }
}

async function rate(track: Track, stars: number | null) {
  try {
    await library.rate(track, stars)
  } catch (e) {
    ui.notify(errorMessage(e), true)
  }
}

function videos(track: Track) {
  menuOpen.value = null
  ui.videoTarget = { trackId: track.id, title: track.title, artist: track.artist }
}

// the icons before the heart: the song's lyrics; play a video added to it (or, without one, find and add one)
function playVideo(track: Track) {
  ui.videoTarget = { trackId: track.id, title: track.title, artist: track.artist, play: track.has_video ? 'first' : undefined }
}
// the icon columns line up: a row without lyrics (or a video) keeps the room when another row has them
const lyricsColumn = computed(() => props.tracks.some((tr) => tr.has_lyrics && !tr.missing))
const videoColumn = computed(() => (props.videoButtons && isAdmin.value) || props.tracks.some((tr) => tr.has_video && !tr.missing))
// videos added or removed in the video sheet: the mark follows
watch(
  () => ui.videoChanged,
  (c) => {
    if (!c) return
    for (const tr of props.tracks) if (tr.id === c.trackId) tr.has_video = c.has
  },
)
function showLyrics(track: Track) {
  if (isCurrent(track) && player.mode === 'music') {
    ui.lyricsOpen = true // the song playing: its lyrics in time, in the player
    openPlayer('lyrics')
  } else ui.lyricsTarget = { trackId: track.id, title: track.title, artist: track.artist }
}

const isCurrent = (track: Track) => player.current?.id === track.id

function openMenu(e: MouseEvent, i: number) {
  menuUp.value = (e.currentTarget as HTMLElement).getBoundingClientRect().top > window.innerHeight / 2
  menuOpen.value = menuOpen.value === i ? null : i
}

function action(fn: () => void) {
  menuOpen.value = null
  fn()
}
function closeMenu(e: MouseEvent) {
  if (!(e.target as HTMLElement).closest('[data-track-menu]')) menuOpen.value = null
}

// phones: swipe a row right to play it next, left to like it; hold it for its menu. One set of
// handlers for the whole list (rows are many); the row is found from the touch.
let row: HTMLElement | null = null
function release(el: HTMLElement) {
  el.style.transition = 'transform 0.18s ease-out'
  el.style.transform = el.style.background = ''
  window.setTimeout(() => (el.style.transition = ''), 200)
}
const rowSwipe = useSwipe({
  axes: ['x'],
  allow: () => !!row && !props.tracks[Number(row.dataset.i)]?.missing,
  move: (_, dx) => {
    if (!row) return
    row.style.transform = `translateX(${Math.max(-100, Math.min(100, dx * 0.6))}px)`
    row.style.background = dx > 0 ? 'var(--color-accent-soft)' : 'color-mix(in srgb, var(--color-like) 14%, transparent)'
  },
  end: ({ dx, fast }) => {
    const el = row
    if (!el) return
    release(el)
    if (Math.abs(dx) < 110 && !(fast && Math.abs(dx) > 40)) return
    const track = props.tracks[Number(el.dataset.i)]
    if (dx > 0) {
      player.playNext([track])
      ui.notify(t('common.playNextDone', { title: track.title }))
    } else void fav(track)
  },
})
const hold = useLongPress((target) => {
  const li = target.closest<HTMLElement>('li[data-i]')
  if (!li || props.tracks[Number(li.dataset.i)]?.missing) return
  menuUp.value = li.getBoundingClientRect().top > window.innerHeight / 2
  menuOpen.value = Number(li.dataset.i)
})
function touchstart(e: TouchEvent) {
  row = (e.target as Element).closest<HTMLElement>('li[data-i]')
  if ((e.target as Element).closest('[data-track-menu]')) row = null // the open menu scrolls and taps as usual
  if (!row) return
  rowSwipe.onTouchstart(e)
  hold.onTouchstart(e)
}
function touchmove(e: TouchEvent) {
  if (!row) return
  hold.onTouchmove(e)
  rowSwipe.onTouchmove(e)
}
function touchend(e: TouchEvent) {
  if (!row) return
  hold.onTouchend()
  rowSwipe.onTouchend(e)
}

onMounted(() => document.addEventListener('click', closeMenu))
onUnmounted(() => document.removeEventListener('click', closeMenu))
</script>

<template>
  <div class="flex flex-col">
    <!-- bulk action bar -->
    <div
      v-if="selected.size"
      class="sticky top-0 z-20 mb-2 hidden h-[52px] items-center gap-1 rounded-xl bg-ink pl-4 pr-2 text-sm text-on-ink md:flex"
    >
      <span class="flex-1">{{ t('common.selected', { n: selected.size }) }}</span>
      <button type="button" class="h-9 rounded-full px-3.5 hover:bg-on-ink/10" @click="bulk((x) => player.playTracks(x, 0))">{{ t('common.playSelected') }}</button>
      <button type="button" class="h-9 rounded-full px-3.5 hover:bg-on-ink/10" @click="bulk((x) => player.playNext(x))">{{ t('common.playNext') }}</button>
      <button type="button" class="h-9 rounded-full px-3.5 hover:bg-on-ink/10" @click="bulk((x) => player.addToQueue(x))">{{ t('common.addToQueue') }}</button>
      <button type="button" class="h-9 rounded-full px-3.5 hover:bg-on-ink/10" @click="bulk((x) => (ui.playlistPicker = x))">{{ t('common.addToPlaylist') }}</button>
      <button v-if="editable" type="button" class="h-9 rounded-full px-3.5 hover:bg-on-ink/10" @click="(emit('transfer', [...selected]), (selected = new Set()))">{{ t('transfer.title') }}</button>
      <button type="button" class="h-9 rounded-full bg-on-ink/15 px-3.5" @click="selected = new Set()">{{ t('common.clearSelection') }}</button>
    </div>

    <div v-if="tracks.length > 1" class="hidden h-10 items-center gap-3 border-b border-line px-2.5 text-[13px] text-muted md:flex">
      <input type="checkbox" class="size-[18px] accent-ink" :checked="allSelected" :aria-label="t('common.selectAll')" @change="toggleAll" />
      <span>{{ t('common.selectAll') }}</span>
    </div>

    <ol class="flex flex-col" @touchstart="touchstart" @touchmove="touchmove" @touchend="touchend" @touchcancel="touchend" @click.capture="hold.onClickCapture">
      <template v-for="(track, i) in shown" :key="`${track.id}-${i}`">
        <li
          v-if="discs && (i === 0 || discOf(track) !== discOf(shown[i - 1]))"
          class="px-2.5 pb-2 pt-5 text-[13px] font-medium text-muted"
        >{{ t('common.discN', { n: discOf(track) }) }}</li>
        <li
          :data-i="i"
          class="group relative flex [-webkit-touch-callout:none] min-h-[68px] items-center gap-3 border-b border-surface md:px-2.5"
          :class="[
            // rows off screen skip layout and paint; not the one with its menu open (it would be clipped)
            menuOpen === i ? '' : '[contain-intrinsic-size:auto_69px] [content-visibility:auto]',
            isCurrent(track) ? 'bg-accent-soft' : selected.has(i) ? 'bg-surface' : 'md:hover:bg-surface/60',
            track.missing ? 'opacity-40' : '',
          ]"
        >
          <input
            type="checkbox"
            class="hidden size-[18px] flex-none accent-ink md:block"
            :checked="selected.has(i)"
            :aria-label="`${L.select}: ${track.title}`"
            @change="toggleSelect(i)"
          />
          <span
            v-if="!showCover || numbered || ranked"
            class="w-7 flex-none text-center font-display text-[15px]"
            :class="isCurrent(track) ? 'text-accent' : ranked ? 'font-medium text-ink' : 'text-muted'"
          >{{ ranked ? (ranks ? track.chart_position : i + 1) : numbered ? (track.track_no ?? '–') : i + 1 }}</span>

          <button
            type="button"
            class="flex min-w-0 flex-1 items-center gap-3.5 py-1.5 text-left"
            :disabled="track.missing"
            :aria-label="`${L.play}: ${track.title}`"
            @click="play(i)"
          >
            <CoverArt v-if="showCover" :album-id="track.album_id" :has-cover="track.has_cover" :version="track.cover_v" rounded="rounded-md" class="size-[52px] flex-none" />
            <span class="flex min-w-0 flex-col">
              <span class="flex min-w-0 items-center gap-1.5">
                <span class="truncate text-[16px]" :class="isCurrent(track) ? 'font-medium text-accent' : ''">{{ track.title }}</span>
                <span v-if="track.popular && ui.playerPrefs.showPopular" class="flex flex-none items-center gap-0.5 rounded-full bg-accent-soft px-1.5 text-[11px] font-medium leading-[18px] text-accent"><Flame :size="11" :stroke-width="2" />{{ L.popular }}</span>
                <!-- the last scan could not read the file again (admin → library lists why) -->
                <span v-if="track.scan_error" class="flex flex-none items-center gap-0.5 rounded-full bg-danger/10 px-1.5 text-[11px] font-medium leading-[18px] text-danger" :title="track.scan_error"><TriangleAlert :size="11" :stroke-width="2.2" />{{ L.scanError }}</span>
              </span>
              <span class="truncate text-[14px] font-light text-muted">
                <template v-if="track.missing">{{ L.missing }}</template>
                <template v-else>{{ track.artist || L.unknownArtist }}<template v-if="showAlbum"> · {{ track.album || L.unknownAlbum }}</template></template>
              </span>
            </span>
          </button>

          <span class="hidden w-10 flex-none items-center gap-0.5 text-[13px] text-muted md:flex">
            <template v-if="library.rating(track)"><Star :size="13" fill="currentColor" class="text-accent" />{{ library.rating(track) }}</template>
          </span>
          <span class="hidden w-14 flex-none font-display text-[14px] text-muted md:block">{{ duration(track.duration) }}</span>

          <span class="flex flex-none items-center">
            <!-- before the heart: lyrics, then YouTube -->
            <button v-if="track.has_lyrics && !track.missing" type="button" class="grid size-9 place-items-center text-muted hover:text-ink md:size-10" :aria-label="`${L.lyrics}: ${track.title}`" :title="L.lyrics" @click="showLyrics(track)">
              <MicVocal :size="19" :stroke-width="1.4" />
            </button>
            <span v-else-if="lyricsColumn" class="size-9 flex-none md:size-10" aria-hidden="true" />
            <button
              v-if="(track.has_video || (videoButtons && isAdmin)) && !track.missing"
              type="button"
              class="grid size-9 place-items-center md:size-10"
              :class="track.has_video ? '' : 'opacity-35 grayscale hover:opacity-70'"
              :aria-label="`${track.has_video ? L.videos : L.findVideos}: ${track.title}`"
              :title="track.has_video ? L.videos : L.findVideos"
              @click="playVideo(track)"
            >
              <YoutubeIcon :size="22" />
            </button>
            <span v-else-if="videoColumn" class="size-9 flex-none md:size-10" aria-hidden="true" />
            <button
              type="button"
              class="grid size-11 place-items-center"
              :class="library.isFavorite(track) ? 'text-like' : 'text-ink'"
              :aria-label="library.isFavorite(track) ? L.favRemove : L.favAdd"
              :aria-pressed="library.isFavorite(track)"
              @click="fav(track)"
            >
              <Heart :size="20" :stroke-width="1.3" :fill="library.isFavorite(track) ? 'currentColor' : 'none'" />
            </button>
            <span class="relative" data-track-menu>
              <button
                type="button"
                class="grid size-11 place-items-center text-ink"
                :aria-label="L.more"
                :aria-expanded="menuOpen === i"
                @click="(e) => openMenu(e, i)"
              >
                <EllipsisVertical :size="20" :stroke-width="1.3" />
              </button>
              <div
                v-if="menuOpen === i"
                class="absolute right-0 z-30 flex w-56 flex-col overflow-hidden rounded-2xl border border-line bg-bg py-1.5 text-[15px] shadow-xl"
                :class="menuUp ? 'bottom-11' : 'top-11'"
              >
                <template v-if="!track.missing">
                  <StarRating :value="library.rating(track)" :size="18" class="px-2.5" @rate="(n) => rate(track, n)" />
                  <div class="my-1 border-t border-line" />
                  <button type="button" :data-tip="t('tips.playNext')" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="action(() => player.playNext([track]))"><ListStart :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('common.playNext') }}</button>
                  <button type="button" :data-tip="t('tips.addToQueue')" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="action(() => player.addToQueue([track]))"><ListEnd :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('common.addToQueue') }}</button>
                  <button type="button" :data-tip="t('tips.addToPlaylist')" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="action(() => (ui.playlistPicker = [track]))"><ListPlus :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('common.addToPlaylist') }}</button>
                  <button v-if="track.has_video || isAdmin" type="button" :data-tip="t('tips.watchVideos')" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="videos(track)"><Clapperboard :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('common.watchVideos') }}</button>
                </template>
                <button type="button" :data-tip="t('tips.trackInfo')" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="action(() => (infoOf = track))"><Info :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('trackInfo.menu') }}</button>
                <RouterLink v-if="track.album_id && track.album_kind !== 'chart'" :to="{ name: 'album', params: { id: track.album_id } }" :data-tip="t('tips.goToAlbum')" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="menuOpen = null"><Disc3 :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('common.goToAlbum') }}</RouterLink>
                <!-- each of its artists (feat. too); one: just "go to artist" -->
                <template v-if="(track.artists?.length ?? 0) > 1">
                  <RouterLink v-for="a in track.artists" :key="a.id" :to="{ name: 'artist', params: { id: a.id } }" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="menuOpen = null"><MicVocal :size="17" :stroke-width="1.6" class="flex-none text-muted" /><span class="truncate">{{ t('common.goToArtistNamed', { name: a.name }) }}</span></RouterLink>
                </template>
                <RouterLink v-else-if="track.artist_id" :to="{ name: 'artist', params: { id: track.artist_id } }" :data-tip="t('tips.goToArtist')" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="menuOpen = null"><MicVocal :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('common.goToArtist') }}</RouterLink>
                <template v-if="excludable">
                  <div class="my-1 border-t border-line" />
                  <button type="button" :data-tip="t('tips.exclude')" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface" @click="action(() => emit('exclude', i))"><Ban :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('smart.exclude') }}</button>
                </template>
                <template v-if="editable">
                  <div class="my-1 border-t border-line" />
                  <button type="button" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface disabled:opacity-40" :disabled="i === 0" @click="action(() => emit('move', i, -1))"><ArrowUp :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('common.moveUp') }}</button>
                  <button type="button" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface disabled:opacity-40" :disabled="i === tracks.length - 1" @click="action(() => emit('move', i, 1))"><ArrowDown :size="17" :stroke-width="1.6" class="flex-none text-muted" />{{ t('common.moveDown') }}</button>
                  <button type="button" class="flex items-center gap-3 px-4 py-3 text-left hover:bg-surface text-danger" @click="action(() => emit('remove', i))"><Trash2 :size="17" :stroke-width="1.6" class="flex-none" />{{ t('common.remove') }}</button>
                </template>
              </div>
            </span>
          </span>
        </li>
      </template>
    </ol>
    <TrackInfoSheet v-if="infoOf" :track="infoOf" @close="infoOf = null" />
  </div>
</template>
