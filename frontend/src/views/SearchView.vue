<script setup lang="ts">
import { genreLabel } from '../genreNames'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ChevronRight, Clock, RefreshCw, X } from '@lucide/vue'
import { api, query } from '../api'
import { appConfig } from '../config'
import type { Album, Artist, Book, Genre, Page, Track, VideoListItem } from '../types'
import { useSearchHistory } from '../searchHistory'
import { errorMessage } from '../i18n'
import { aliasHit } from '../listSearch'
import SearchBox from '../components/SearchBox.vue'
import { useUi } from '../stores/ui'
import VideoCard from '../components/VideoCard.vue'
import AlbumGrid from '../components/AlbumGrid.vue'
import ArtistPhoto from '../components/ArtistPhoto.vue'
import BookGrid from '../components/BookGrid.vue'
import PageHeader from '../components/PageHeader.vue'
import TrackList from '../components/TrackList.vue'
import LoadMore from '../components/LoadMore.vue'
import SectionTitle from '../components/SectionTitle.vue'
import ChoiceChip from '../components/ChoiceChip.vue'
import LoadingIndicator from '../components/LoadingIndicator.vue'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const q = typeof route.query.q === 'string' ? route.query.q.trim() : ''
const text = ref(q)
const tracks = ref<Track[]>([])
const albums = ref<Album[]>([])
const artists = ref<Artist[]>([])
const genres = ref<Genre[]>([])
const history = useSearchHistory()
const books = ref<Book[]>([])
const videos = ref<VideoListItem[]>([])
const ui = useUi()
const loaded = ref(false)


// search results, one tab per kind ("all" shows the first few of each)
type Kind = 'tracks' | 'albums' | 'artists' | 'videos' | 'books'
const PAGE: Record<Kind, number> = { tracks: 50, albums: 36, artists: 48, videos: 24, books: 36 }
const total = reactive<Record<Kind, number>>({ tracks: 0, albums: 0, artists: 0, videos: 0, books: 0 })
const busy = ref(false)
// (kept on the page, not in the URL: the page is kept alive per URL, so a tab change would reload it)
const tab = ref<Kind | 'all'>('all')
const tabs = computed(() =>
  (['tracks', 'albums', 'artists', 'videos', 'books'] as Kind[]).filter((k) => total[k] > 0).map((k) => ({ key: k, label: t(`search.tab_${k}`), n: total[k] })),
)
function pick(key: Kind | 'all') {
  tab.value = key
}

async function fetchKind(kind: Kind, offset: number) {
  const n = PAGE[kind]
  if (kind === 'tracks') return api<Page<Track>>(`/tracks${query({ q, limit: n, offset, sort: 'relevance' })}`)
  if (kind === 'albums') return api<Page<Album>>(`/albums${query({ q, limit: n, offset, sort: 'title' })}`)
  if (kind === 'artists') return api<Page<Artist>>(`/artists${query({ q, limit: n, offset })}`)
  if (kind === 'videos') return api<Page<VideoListItem>>(`/videos${query({ q, limit: n, offset })}`)
  return api<Page<Book>>(`/books${query({ q, limit: n, offset })}`)
}
const lists = { tracks, albums, artists, videos, books } as const
async function more(kind: Kind) {
  busy.value = true
  try {
    const r = await fetchKind(kind, lists[kind].value.length)
    ;(lists[kind].value as unknown[]).push(...r.items)
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  if (q) {
    history.add(q) // what was searched, from here or the top bar
    const kinds: Kind[] = appConfig.audiobooks ? ['tracks', 'albums', 'artists', 'videos', 'books'] : ['tracks', 'albums', 'artists', 'videos']
    await Promise.all(
      kinds.map(async (k) => {
        const r = await fetchKind(k, 0).catch(() => ({ items: [], total: 0 }))
        ;(lists[k].value as unknown[]) = r.items
        total[k] = r.total ?? r.items.length
      }),
    )
  } else {
    const [g, ar] = await Promise.all([
      api<{ items: Genre[] }>('/genres').catch(() => ({ items: [] })),
      api<Page<Artist>>('/artists?limit=500').catch(() => ({ items: [], total: 0 })),
    ])
    genres.value = [...g.items].sort((a, b) => b.track_count - a.track_count).slice(0, 16)
    artists.value = [...ar.items].sort((a, b) => b.track_count - a.track_count).slice(0, 12)
  }
  loaded.value = true
})

// ten songs of the whole library at random, to look through (nothing plays until one is tapped);
// "other songs" asks for ten more, without those shown lately. Kept as they are on coming back.
const PICKS = 10
const picks = ref<Track[]>([])
const picking = ref(false)
const picked = ref(false) // asked for, and answered
let shownLately: number[] = []
async function pickSongs() {
  if (picking.value) return
  picking.value = true
  try {
    const ask = () => api<{ tracks: Track[] }>(`/stations/library${query({ limit: PICKS, exclude: shownLately.join(',') || undefined })}`)
    let r = await ask()
    if (r.tracks.length < PICKS && shownLately.length) {
      shownLately = [] // a small library, all of it shown: from the start again
      r = await ask()
    }
    picks.value = r.tracks
    shownLately = [...shownLately, ...r.tracks.map((x) => x.id)].slice(-500)
  } catch (e) {
    ui.notify(errorMessage(e), true)
  } finally {
    picking.value = false
    picked.value = true
  }
}
if (!q) void pickSongs()

// a video plays in the video player, the other results after it
function playVideo(v: VideoListItem) {
  ui.videoQueue = { items: videos.value, start: videos.value.indexOf(v) }
}

function submit(q: string = text.value) {
  if (q.trim()) router.push({ name: 'search', query: { q: q.trim() } })
}
</script>

<template>
  <div class="flex flex-col gap-7">
    <PageHeader :title="t('explore.title')" />
    <SearchBox id="explore-search" v-model="text" large :placeholder="t('search.placeholder')" @submit="submit" />

    <template v-if="q">
      <SectionTitle :title="t('search.resultsFor', { q })" />
      <LoadingIndicator v-if="!loaded" size="page" />
      <p v-if="loaded && !tabs.length" class="font-light text-muted">{{ t('search.noResults') }}</p>
      <nav v-if="tabs.length" :aria-label="t('search.label')" class="-mx-5 -mt-3 flex gap-1.5 overflow-x-auto px-5 [scrollbar-width:none] md:mx-0 md:px-0">
        <ChoiceChip
          v-for="x in [{ key: 'all', label: t('search.tab_all'), n: 0 }, ...tabs]"
          :key="x.key"
          :active="tab === x.key"
          @click="pick(x.key as Kind | 'all')"
        >
          {{ x.label }}<span v-if="x.n" class="ml-1 font-display text-[13px] opacity-70">{{ x.n > 999 ? '999+' : x.n }}</span>
        </ChoiceChip>
      </nav>

      <!-- all: the first few of each, each with a way into its tab -->
      <template v-if="tab === 'all'">
        <section v-if="artists.length" class="flex flex-col gap-3">
          <button type="button" class="flex items-center gap-1 self-start text-lg font-bold" @click="pick('artists')">{{ t('search.tab_artists') }} <ChevronRight :size="18" :stroke-width="1.6" /></button>
          <div class="flex flex-wrap gap-2.5">
            <RouterLink v-for="a in artists.slice(0, 8)" :key="a.id" :to="{ name: 'artist', params: { id: a.id } }" class="flex h-11 items-center gap-2.5 rounded-full border border-line-strong pl-1.5 pr-[18px] font-light">
              <ArtistPhoto :artist-id="a.id" :name="a.name" :version="a.image_v" class="size-8 flex-none" />{{ a.name }}<span v-if="aliasHit(a, q)" class="text-[13px] text-muted">{{ aliasHit(a, q) }}</span>
            </RouterLink>
          </div>
        </section>
        <section v-if="tracks.length" class="flex flex-col gap-1">
          <button type="button" class="flex items-center gap-1 self-start text-lg font-bold" @click="pick('tracks')">{{ t('search.tab_tracks') }} <ChevronRight :size="18" :stroke-width="1.6" /></button>
          <TrackList :tracks="tracks.slice(0, 5)" />
        </section>
        <section v-if="albums.length" class="flex flex-col gap-3">
          <button type="button" class="flex items-center gap-1 self-start text-lg font-bold" @click="pick('albums')">{{ t('search.tab_albums') }} <ChevronRight :size="18" :stroke-width="1.6" /></button>
          <AlbumGrid :albums="albums.slice(0, 12)" row />
        </section>
        <section v-if="videos.length" class="flex flex-col gap-3">
          <button type="button" class="flex items-center gap-1 self-start text-lg font-bold" @click="pick('videos')">{{ t('search.tab_videos') }} <ChevronRight :size="18" :stroke-width="1.6" /></button>
          <ul class="grid grid-cols-1 gap-x-4 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
            <li v-for="v in videos.slice(0, 4)" :key="v.id"><VideoCard :video="v" @play="playVideo(v)" /></li>
          </ul>
        </section>
        <section v-if="books.length" class="flex flex-col gap-3">
          <button type="button" class="flex items-center gap-1 self-start text-lg font-bold" @click="pick('books')">{{ t('search.tab_books') }} <ChevronRight :size="18" :stroke-width="1.6" /></button>
          <BookGrid :books="books.slice(0, 12)" row />
        </section>
      </template>

      <TrackList v-else-if="tab === 'tracks'" :tracks="tracks" />
      <AlbumGrid v-else-if="tab === 'albums'" :albums="albums" />
      <ul v-else-if="tab === 'artists'" class="grid grid-cols-3 gap-x-4 gap-y-6 sm:grid-cols-[repeat(auto-fill,minmax(130px,1fr))]">
        <li v-for="a in artists" :key="a.id">
          <RouterLink :to="{ name: 'artist', params: { id: a.id } }" class="flex flex-col items-center gap-2.5 text-center">
            <ArtistPhoto :artist-id="a.id" :name="a.name" :version="a.image_v" size="thumb" class="w-full" />
            <span class="flex w-full min-w-0 flex-col">
              <span class="truncate text-[15px]">{{ a.name }}</span>
              <span class="truncate text-[13px] font-light text-muted">{{ aliasHit(a, q) ?? t('common.tracks', a.track_count) }}</span>
            </span>
          </RouterLink>
        </li>
      </ul>
      <ul v-else-if="tab === 'videos'" class="grid grid-cols-1 gap-x-4 gap-y-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <li v-for="v in videos" :key="v.id"><VideoCard :video="v" @play="playVideo(v)" /></li>
      </ul>
      <BookGrid v-else-if="tab === 'books'" :books="books" />
      <LoadMore v-if="tab !== 'all' && lists[tab].value.length < total[tab]" :loading="busy" @click="more(tab)" />
    </template>

    <template v-else>
      <!-- recent searches (this device) -->
      <section class="flex flex-col gap-3">
        <div class="flex items-center justify-between">
          <SectionTitle :title="t('search.recent')" />
          <button v-if="history.recent.value.length" type="button" class="text-[14px] text-muted hover:text-ink" @click="history.clear()">{{ t('search.clearRecent') }}</button>
        </div>
        <p v-if="!history.recent.value.length" class="font-light text-muted">{{ t('search.noRecent') }}</p>
        <div v-else class="flex flex-wrap gap-2">
          <span v-for="r in history.recent.value" :key="r" class="flex h-10 items-center rounded-full border border-line-strong pl-3.5 pr-1">
            <button type="button" class="flex items-center gap-1.5 text-[15px] font-light" @click="submit(r)"><Clock :size="14" :stroke-width="1.5" class="text-muted" />{{ r }}</button>
            <button type="button" class="ml-1 grid size-8 place-items-center rounded-full text-muted hover:text-ink" :aria-label="`${t('search.removeRecent')}: ${r}`" @click="history.remove(r)"><X :size="14" :stroke-width="1.6" /></button>
          </span>
        </div>
      </section>
      <!-- ten songs picked at random: a list to look through, not a queue -->
      <section v-if="picking || !picked || picks.length" class="flex flex-col gap-3">
        <div class="flex items-center justify-between gap-3">
          <SectionTitle :title="t('explore.picks')" />
          <button type="button" class="pill flex flex-none items-center gap-1.5 disabled:opacity-40" :disabled="picking" @click="pickSongs">
            <RefreshCw :size="15" :stroke-width="1.6" />{{ t('explore.otherPicks') }}
          </button>
        </div>
        <p class="-mt-2 text-[14px] font-light text-muted">{{ t('explore.picksHelp') }}</p>
        <LoadingIndicator v-if="picking" size="page" :label="t('explore.picking')" />
        <TrackList v-else :tracks="picks" />
      </section>
      <LoadingIndicator v-if="!loaded" />
      <section v-if="genres.length" class="flex flex-col gap-3.5">
        <SectionTitle :title="t('explore.genres')" to="/genres" />
        <div class="flex flex-wrap gap-2.5">
          <RouterLink
            v-for="g in genres"
            :key="g.id"
            :to="{ name: 'tracks', query: { genre: g.id } }"
            class="flex h-11 items-center rounded-full border border-line-strong px-[18px] text-base font-light hover:border-ink"
          >#{{ genreLabel(g.name) }}</RouterLink>
        </div>
      </section>
      <section v-if="artists.length" class="flex flex-col gap-3.5">
        <SectionTitle :title="t('explore.artists')" to="/artists" />
        <!-- one row of round photos (as on the artists page), scrolled sideways -->
        <ul class="-mx-5 flex gap-4 overflow-x-auto px-5 pb-1 [scrollbar-width:none] md:mx-0 md:px-0">
          <li v-for="a in artists" :key="a.id" class="w-[104px] flex-none md:w-[132px]">
            <RouterLink :to="{ name: 'artist', params: { id: a.id } }" class="flex flex-col items-center gap-2.5 text-center">
              <ArtistPhoto :artist-id="a.id" :name="a.name" :version="a.image_v" size="thumb" class="w-full" />
              <span class="flex w-full min-w-0 flex-col">
                <span class="truncate text-[15px]">{{ a.name }}</span>
                <span class="truncate text-[13px] font-light text-muted">{{ t('common.tracks', a.track_count) }}</span>
              </span>
            </RouterLink>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>
