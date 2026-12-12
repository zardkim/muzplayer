import { watch } from 'vue'
import { usePlayer } from './stores/player'

// The desktop app (muzplayer-windows, Electron; Windows and macOS) shows this web app in its window
// and adds a tray / menu bar icon, global shortcuts and a mini player. When it does, its preload
// puts window.muzNative here: we tell it what plays (the tray's menu, the taskbar's progress, the
// mini player) and run its commands. In a browser there is no window.muzNative and none of this runs.

type Command = 'toggle' | 'next' | 'prev'
interface MuzNative {
  platform: string // 'windows' | 'mac'
  version: string
  arch?: string // since app 0.5.0: 'x64' | 'arm64' (which Mac zip its update takes)
  /** `cover` (a data: URL, for the mini player) comes only when it changes; older apps ignore it. */
  state(s: { title: string; artist: string; playing: boolean; position: number; duration: number; cover?: string }): void
  onCommand(handler: (cmd: Command) => void): void
  /** Since app 0.3.0 (a Mac: 0.5.0): downloads the installer (a Mac: the zip), installs it and restarts in the new version. */
  update?(url: string): Promise<{ ok: boolean; error?: string }>
  onUpdateProgress?(handler: (fraction: number) => void): void
}

export const native = (window as unknown as { muzNative?: MuzNative }).muzNative ?? null

export function connectNative() {
  if (!native) return
  const player = usePlayer()
  native.onCommand((cmd) => {
    if (cmd === 'toggle') player.toggle()
    else if (cmd === 'next') player.next()
    else if (cmd === 'prev') player.prev()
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
      ...(cover ? { cover } : {}),
    })
    cover = undefined
  }
  // on every change of song or play state, and every few seconds for the taskbar's progress
  watch(() => [player.mode, player.current?.id, player.station?.id, player.book?.id, player.chapter?.title, player.playing], () => (send(), loadCover()), { immediate: true })
  watch(() => player.currentTime, () => {
    if (Date.now() - lastSent > 5000) send()
  })
}
