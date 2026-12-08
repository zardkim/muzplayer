import { computed, reactive, type Component } from 'vue'
import { Camera, Clapperboard, Film, Footprints, Guitar, MessagesSquare, MicVocal, Shapes, Tv, Video } from '@lucide/vue'
import { api } from './api'
import { i18n } from './i18n'

// The kinds music videos are sorted by (video_kinds): the six built in and any an admin added, in
// the admin's order (VideoKindsSheet.vue). A video holds its kind's key; the name is looked up here.
export interface VideoKindItem {
  key: string
  name: string | null // null: a built-in kind, named by the app in the viewer's language
  count: number
  fixed: boolean // "other": where a removed kind's videos go, so it stays
}

export const videoKinds = reactive({ list: [] as VideoKindItem[] })
export const kindKeys = computed(() => videoKinds.list.map((k) => k.key))

let loading: Promise<void> | null = null
/** Once a session (again with fresh: after the admin changed them). */
export function loadVideoKinds(fresh = false): Promise<void> {
  if (!loading || fresh) {
    loading = api<VideoKindItem[]>('/video-kinds')
      .then((list) => void (videoKinds.list = list))
      .catch(() => void (loading = null))
  }
  return loading
}

/** A kind's name: the one given, else a built-in kind's own in this language, else its key. */
export function kindName(key: string): string {
  const kind = videoKinds.list.find((k) => k.key === key)
  if (kind?.name) return kind.name
  const id = `videos.kinds.${key}`
  return i18n.global.te(id) || i18n.global.te(id, 'ko') ? i18n.global.t(id) : key
}

/** The kind picked first when adding videos: music videos, or the first there is. */
export function firstKind(): string {
  return kindKeys.value.includes('mv') ? 'mv' : (kindKeys.value[0] ?? 'other')
}

// Each kind's icon and colour (VideosView's sections, a video's kind): the built-in kinds their own;
// an admin's kind by what its name says ("라이브", "Dance"…), else a colour of its own from its key.
const BUILT_IN: Record<string, { icon: Component; tint: string }> = {
  mv: { icon: Clapperboard, tint: '#e5484d' },
  concert: { icon: Guitar, tint: '#f76b15' },
  tv: { icon: Tv, tint: '#3e63dd' },
  fan: { icon: Camera, tint: '#d6409f' },
  cover: { icon: MicVocal, tint: '#8e4ec6' },
  other: { icon: Shapes, tint: '#8b8d98' },
}
const BY_NAME: [RegExp, Component, string][] = [
  [/뮤직\s*비디오|뮤비|\bm\/?v\b|music\s*video/i, Clapperboard, '#e5484d'],
  [/콘서트|공연|라이브|live|concert|tour|투어/i, Guitar, '#f76b15'],
  [/방송|예능|음악\s*방송|\btv\b|show|stage|무대/i, Tv, '#3e63dd'],
  [/직캠|fan\s*cam|팬/i, Camera, '#d6409f'],
  [/커버|cover|노래방|karaoke/i, MicVocal, '#8e4ec6'],
  [/댄스|안무|dance|choreo/i, Footprints, '#12a594'],
  [/인터뷰|interview|토크|talk|비하인드|behind/i, MessagesSquare, '#0090ff'],
  [/다큐|영화|movie|film|documentary/i, Film, '#a18072'],
]
const SPARE = ['#30a46c', '#0090ff', '#ffb224', '#12a594', '#e93d82', '#6e56cf', '#a18072']

export function kindStyle(key: string): { icon: Component; tint: string } {
  if (BUILT_IN[key]) return BUILT_IN[key]
  const name = kindName(key)
  const hit = BY_NAME.find(([rx]) => rx.test(name))
  if (hit) return { icon: hit[1], tint: hit[2] }
  const n = [...key].reduce((a, c) => a + c.charCodeAt(0), 0)
  return { icon: Video, tint: SPARE[n % SPARE.length] }
}
