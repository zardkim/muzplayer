<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { FolderOpen, ListMusic, ListPlus, Sparkles } from '@lucide/vue'
import { api } from '../api'
import { appConfig } from '../config'
import { errorMessage } from '../i18n'
import { useAuth } from '../stores/auth'
import { useUi } from '../stores/ui'
import type { ChartDetail, CollectionBanner } from '../types'
import BannerCard from '../components/BannerCard.vue'
import BannerSheet from '../components/BannerSheet.vue'
import PlayActions from '../components/PlayActions.vue'
import MetadataRefresh from '../components/MetadataRefresh.vue'
import TrackList from '../components/TrackList.vue'
import LoadingIndicator from '../components/LoadingIndicator.vue'
import GroupPlay from '../components/GroupPlay.vue'

const props = defineProps<{ id: string }>()
const { t } = useI18n()
const auth = useAuth()
const ui = useUi()
const chart = ref<ChartDetail | null>(null)
// a theme in CD1 / CD2 folders: a heading before each disc's songs
const multiDisc = computed(() => new Set(chart.value?.tracks.map((x) => x.chart_disc ?? 0)).size > 1)
const error = ref('')
const editing = ref(false)

onMounted(async () => {
  try {
    chart.value = await api<ChartDetail>(`/charts/${props.id}`)
  } catch (e) {
    error.value = errorMessage(e)
  }
})

// admin: the chart's songs as a playlist for everyone (charts & themes page, home), or the one made already
const router = useRouter()
const making = ref(false)
async function makeShared() {
  if (!chart.value || making.value) return
  making.value = true
  try {
    const r = await api<{ id: number }>(`/charts/${chart.value.id}/shared-playlist`, { method: 'POST', body: {} })
    ui.notify(t('shared.made'))
    router.push({ name: 'playlist', params: { id: r.id } })
  } catch (e) {
    ui.notify(errorMessage(e), true)
  } finally {
    making.value = false
  }
}

function applied(banner: CollectionBanner | null) {
  if (chart.value) chart.value.banner = banner
  editing.value = false
}
</script>

<template>
  <p v-if="error" class="font-light text-muted">{{ error }}</p>
  <div v-else-if="chart" class="flex flex-col gap-5">
    <BannerCard :chart="chart" :link="false" size="header">
      <button
        v-if="appConfig.aiBanners && auth.user?.is_admin"
        type="button"
        class="absolute right-3 top-3 flex h-9 items-center gap-1.5 rounded-full bg-black/45 px-3 text-[13px] text-white backdrop-blur-sm"
        @click="editing = true"
      >
        <Sparkles :size="15" :stroke-width="1.8" />{{ t('banner.button') }}
      </button>
    </BannerCard>
    <h1 class="sr-only">{{ chart.title }}</h1>
    <!-- where it is in the library -->
    <p class="-mt-2 flex select-text items-start gap-1.5 break-all text-[13px] font-light text-muted" :title="t('trackInfo.folder')">
      <FolderOpen :size="14" :stroke-width="1.6" class="mt-0.5 flex-none" />{{ chart.folder.normalize('NFC') }}
    </p>
    <div class="flex flex-wrap gap-2">
      <PlayActions :tracks="chart.tracks" />
      <!-- into my playlist · the shared one: side by side on one line, a phone's too -->
      <div class="flex w-full min-w-0 gap-2 sm:w-auto">
        <button type="button" class="flex h-[38px] min-w-0 flex-1 items-center justify-center gap-1.5 rounded-full border border-line-strong px-3 text-[14px] sm:flex-none sm:px-4 sm:text-[15px]" @click="ui.playlistPicker = chart.tracks">
          <ListPlus :size="16" :stroke-width="1.5" class="flex-none" /><span class="truncate sm:hidden">{{ t('charts.copyShort') }}</span><span class="truncate max-sm:hidden">{{ t('charts.copyToPlaylist') }}</span>
        </button>
        <RouterLink v-if="chart.shared_playlist_id" :to="{ name: 'playlist', params: { id: chart.shared_playlist_id } }" class="flex h-[38px] min-w-0 flex-1 items-center justify-center gap-1.5 rounded-full border border-line-strong px-3 text-[14px] sm:flex-none sm:px-4 sm:text-[15px]">
          <ListMusic :size="16" :stroke-width="1.5" class="flex-none" /><span class="truncate sm:hidden">{{ t('shared.openShort') }}</span><span class="truncate max-sm:hidden">{{ t('shared.open') }}</span>
        </RouterLink>
        <button v-else-if="auth.user?.is_admin" type="button" class="flex h-[38px] min-w-0 flex-1 items-center justify-center gap-1.5 rounded-full border border-line-strong px-3 text-[14px] disabled:opacity-40 sm:flex-none sm:px-4 sm:text-[15px]" :disabled="making" @click="makeShared">
          <ListMusic :size="16" :stroke-width="1.5" class="flex-none" /><span class="truncate sm:hidden">{{ t('shared.makeShort') }}</span><span class="truncate max-sm:hidden">{{ t('shared.make') }}</span>
        </button>
      </div>
    </div>
    <!-- a theme in a category: the whole category, this one with the others -->
    <GroupPlay v-if="chart.kind === 'theme' && chart.group" :source="chart.group" :label="t('charts.playGroupNamed', { name: chart.group })" class="-mt-2 self-start" />
    <MetadataRefresh v-if="auth.user?.is_admin" :folders="[chart.folder]" class="-mt-2 self-start" @done="api<ChartDetail>(`/charts/${props.id}`).then((c) => (chart = c), () => {})" />
    <TrackList :tracks="chart.tracks" ranked :discs="multiDisc" />
    <BannerSheet v-if="editing" :chart="chart" @close="editing = false" @applied="applied" />
  </div>
  <LoadingIndicator v-else size="page" />
</template>
