import { onUnmounted, ref, watch, type Ref } from 'vue'
import { api, query } from './api'
import { i18n } from './i18n'
import type { VideoListItem } from './types'
import { kindName } from './videoKinds'

// A pasted YouTube link checked as it is typed: the video registered with it already (a YouTube
// video is registered once, wherever it is), or null. Adding it again is refused anyway (video_exists).
export function useRegistered(link: Ref<string>) {
  const registered = ref<VideoListItem | null>(null)
  let timer: number | undefined
  let asked = 0
  watch(link, (v) => {
    clearTimeout(timer)
    registered.value = null
    const mine = ++asked
    if (v.trim().length < 11) return
    timer = window.setTimeout(async () => {
      const r = await api<{ video: VideoListItem | null }>(`/videos/youtube-check${query({ video: v.trim() })}`).catch(() => null)
      if (mine === asked) registered.value = r?.video ?? null
    }, 300)
  })
  onUnmounted(() => clearTimeout(timer))
  return registered
}

// "이미 등록된 영상입니다: ‘…’ (곡 ‘…’에 연결됨)"
export function registeredMessage(v: VideoListItem): string {
  const { t } = i18n.global
  const where = v.target
    ? t(v.target.type === 'album' ? 'videos.registeredOnAlbum' : 'videos.registeredOnSong', { name: v.target.artist ? `${v.target.title} · ${v.target.artist}` : v.target.title })
    : t('videos.registeredAlone', { kind: kindName(v.kind) })
  return t('videos.alreadyRegistered', { title: v.title, where })
}
