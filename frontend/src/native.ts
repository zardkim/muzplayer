import { ref, watch } from 'vue'
import { usePlayer } from './stores/player'
import { useLyrics } from './stores/lyrics'
import { COVER_LOOKS, type CoverLook, useUi } from './stores/ui'
import { Meter } from './spectrum'
import { barColors } from './spectrumColors'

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
  state(s: { title: string; artist: string; playing: boolean; position: number; duration: number; cover?: string; video?: boolean; seekable?: boolean }): void
  onCommand(handler: (cmd: Command) => void): void
  /** Since app 0.7.8: the mini player's time line was pressed (seconds, as `position` in state()). */
  onSeek?(handler: (seconds: number) => void): void
  /** Since app 0.3.0 (a Mac: 0.5.0): downloads the installer (a Mac: the zip), installs it and restarts in the new version. */
  update?(url: string): Promise<{ ok: boolean; error?: string }>
  onUpdateProgress?(handler: (fraction: number) => void): void
  /** Since app 0.6.0: the mini player's lyrics (the line sung and the next), its colours (the
   *  theme's), and opening or closing it from the page. */
  lyric?(l: { prev?: string; now: string; next: string; synced: boolean } | null): void
  theme?(colors: Record<string, string>): void
  toggleMini?(): void
  /** Since app 0.7.6: which of its windows can be seen, and the mini player's bars moving with the music. */
  onWindows?(handler: (w: { main: boolean; mini: boolean }) => void): void
  bars?(b: { look: 'dots' | 'bars'; bars: number[]; colors: string[] | null } | null): void
  /** Since app 0.8.3: the cover's look (cover, CD, record, cassette), the same on the player page and
   *  in the mini player: told at every change here, and a press on the mini player's cover told back. */
  coverLook?(look: string): void
  onCoverLook?(handler: (look: string) => void): void
}

export const native = (window as unknown as { muzNative?: MuzNative }).muzNative ?? null

/** The app's window can be seen (hidden in the tray, the page goes on as if it were). Always true in a browser. */
export const windowShown = ref(true)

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
      seekable: !live, // its time line can be pressed (onSeek)
      video: !!track?.has_video, // the mini player shows its music video button
      ...(cover ? { cover } : {}),
    })
    cover = undefined
  }
  native.onSeek?.((seconds) => {
    if (player.mode === 'live') return
    player.seek(seconds)
    send()
  })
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

  // its bars moving with the music: worked out here (a timer, not animation frames: this window may be
  // hidden), only while the mini player can be seen and something plays
  if (native.onWindows) {
    const ui = useUi()
    const mini = ref(false)
    native.onWindows((w) => {
      windowShown.value = w.main
      mini.value = w.mini
    })
    const meter = new Meter()
    let timer: number | undefined
    let last = 0
    const tick = () => {
      const now = performance.now()
      const look = ui.playerPrefs.spectrum
      const on = look !== 'off' && mini.value && meter.step(24, Math.min(0.1, (now - last) / 1000))
      last = now
      // (the cover's own colour, or its colours not known yet: the mini player's highlight colour)
      const colors = barColors(ui.playerPrefs.spectrumColor, 24, '', ui.coverPalette?.light ? ui.songPalette?.tonesLight : ui.songPalette?.tones)
      if (on) return native.bars!({ look, colors: colors[0] ? colors : null, bars: meter.bars.map((x) => Math.round(x * 100) / 100) })
      native.bars!(null)
      window.clearInterval(timer)
      timer = undefined
    }
    watch(() => [player.playing, mini.value, ui.playerPrefs.spectrum, ui.playerPrefs.spectrumColor, ui.songPalette], () => (timer ??= window.setInterval(tick, 33)), { immediate: true })
  }

  // the cover's look: one for the player page and the mini player, whichever was pressed
  if (native.coverLook && native.onCoverLook) {
    const ui = useUi()
    native.onCoverLook((look) => {
      if ((COVER_LOOKS as readonly string[]).includes(look) && ui.playerPrefs.coverLook !== look) ui.playerPrefs.coverLook = look as CoverLook
    })
    watch(() => ui.playerPrefs.coverLook, (look) => native.coverLook!(look ?? 'cover'), { immediate: true })
  }

  // its colours: the theme's, read off the page once the theme is applied
  if (native.theme) {
    const ui = useUi()
    const sendTheme = () => {
      const css = getComputedStyle(document.documentElement)
      const colors: Record<string, string> = {}
      for (const k of ['bg', 'surface', 'surface-2', 'ink', 'muted', 'line', 'accent']) colors[k] = css.getPropertyValue(`--color-${k}`).trim()
      // music on: the playing song's cover colours instead (Settings → player), here and in the lyrics window
      const p = ui.coverPalette
      if (p) Object.assign(colors, { bg: p.solid, surface: p.raised, 'surface-2': p.raised, ...(p.light ? { ink: '#111113', muted: '#6b6b74', line: '#e4e4e7' } : { ink: '#ffffff', muted: 'rgb(255 255 255 / 0.72)', line: 'rgb(255 255 255 / 0.14)' }), accent: p.accent })
      native.theme!(colors)
    }
    watch(() => [ui.theme, ui.coverPalette], () => window.setTimeout(sendTheme, 50), { immediate: true })
  }
}
