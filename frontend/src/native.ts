import { watch } from 'vue'
import { usePlayer } from './stores/player'
import { useLyrics } from './stores/lyrics'
import { useUi } from './stores/ui'

// The desktop app (muzplayer-windows, Electron; Windows and macOS) shows this web app in its window
// and adds a tray / menu bar icon, global shortcuts and a mini player. When it does, its preload
// puts window.muzNative here: we tell it what plays (the tray's menu, the taskbar's progress, the
// mini player) and run its commands. In a browser there is no window.muzNative and none of this runs.

type Command = 'toggle' | 'next' | 'prev' | 'video' // video: the song's music videos (since app 0.7.3)
interface MuzNative {
  platform: string // 'windows' | 'mac'
  version: string
  arch?: string // since app 0.5.0: 'x64' | 'arm64' (which Mac zip its update takes)
  /** `cover` (a data: URL, for the mini player) comes only when it changes; older apps ignore it. */
  state(s: { title: string; artist: string; playing: boolean; position: number; duration: number; cover?: string; video?: boolean }): void
  onCommand(handler: (cmd: Command) => void): void
  /** Since app 0.3.0 (a Mac: 0.5.0): downloads the installer (a Mac: the zip), installs it and restarts in the new version. */
  update?(url: string): Promise<{ ok: boolean; error?: string }>
  onUpdateProgress?(handler: (fraction: number) => void): void
  /** Since app 0.6.0: the mini player's lyrics (the line sung and the next), its colours (the
   *  theme's), and opening or closing it from the page. */
  lyric?(l: { prev?: string; now: string; next: string; synced: boolean } | null): void
  theme?(colors: Record<string, string>): void
  toggleMini?(): void
}

export const native = (window as unknown as { muzNative?: MuzNative }).muzNative ?? null

export function connectNative() {
  if (!native) return
  const player = usePlayer()
  native.onCommand((cmd) => {
    if (cmd === 'toggle') player.toggle()
    else if (cmd === 'next') player.next()
    else if (cmd === 'prev') player.prev()
    else if (cmd === 'video') {
      // the song's music videos (the mini player's video button): the list to pick one from
      const tr = player.mode === 'music' ? player.current : null
      if (tr?.has_video) useUi().videoTarget = { trackId: tr.id, title: tr.title, artist: tr.artist }
    }
  })
  let lastSent = 0
  let lastCover = ''
  let cover: string | undefined // the next state carries it
  // the artwork the store gave the Media Session (a song's album, a station's logo, a book's cover),
  // read once it is set, as a data: URL: the app's mini player page can't send the server's cookie
  const loadCover = () =>
    window.setTimeout(async () => {
      const src = navigator.mediaSession?.metadata?.artwork?.[0]?.src ?? ''
      if (!src || src === lastCover) return
      lastCover = src
      try {
        const blob = await (await fetch(src, { credentials: 'same-origin' })).blob()
        cover = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader()
          reader.onload = () => resolve(String(reader.result))
          reader.onerror = () => reject(reader.error)
          reader.readAsDataURL(blob)
        })
        send()
      } catch {
        /* no cover: the mini player keeps its placeholder */
      }
    }, 200)
  const send = () => {
    lastSent = Date.now()
    const live = player.mode === 'live' ? player.station : null
    const book = player.mode === 'book' ? player.book : null
    const track = player.mode === 'music' ? player.current : null
    native.state({
      title: live?.name ?? player.chapter?.title ?? book?.title ?? track?.title ?? '',
      artist: live ? 'LIVE' : book ? book.authors ?? '' : track?.artist ?? '',
      playing: player.playing,
      position: book ? player.bookPos : player.currentTime,
      duration: live ? 0 : book ? book.duration ?? 0 : player.duration,
      video: !!track?.has_video, // the mini player shows its music video button
      ...(cover ? { cover } : {}),
    })
    cover = undefined
  }
  // on every change of song or play state, and every second while it plays (the taskbar's progress,
  // and the mini player stays right even if a change got lost)
  watch(() => [player.mode, player.current?.id, player.station?.id, player.book?.id, player.chapter?.title, player.playing], () => (send(), loadCover()), { immediate: true })
  watch(() => player.currentTime, () => {
    if (Date.now() - lastSent > 1000) send()
  })

  // the mini player's lyrics: the line being sung, the one before and the one after (synced), or none
  if (native.lyric) {
    const lyrics = useLyrics()
    const first = (text: string | undefined) => (text ?? '').split('\n')[0]
    watch(
      () => [player.mode, lyrics.lyrics, lyrics.activeIndex] as const,
      () => {
        const synced = player.mode === 'music' ? lyrics.lyrics?.synced : null
        if (!synced?.length) return native.lyric!(null)
        const i = lyrics.activeIndex
        native.lyric!({ prev: i > 0 ? first(synced[i - 1][1]) : '', now: i >= 0 ? first(synced[i][1]) || '♪' : '', next: first(synced[i + 1]?.[1]), synced: true })
      },
      { immediate: true },
    )
  }

  // its colours: the theme's, read off the page once the theme is applied
  if (native.theme) {
    const ui = useUi()
    const sendTheme = () => {
      const css = getComputedStyle(document.documentElement)
      const colors: Record<string, string> = {}
      for (const k of ['bg', 'surface', 'surface-2', 'ink', 'muted', 'line', 'accent']) colors[k] = css.getPropertyValue(`--color-${k}`).trim()
      native.theme!(colors)
    }
    watch(() => ui.theme, () => window.setTimeout(sendTheme, 50), { immediate: true })
  }
}
