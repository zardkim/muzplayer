import { bindFileVolume } from './videoVolume'
import { usePlayer } from './stores/player'
import { useUi } from './stores/ui'
import type { VideoListItem } from './types'

// A music video in picture-in-picture, from `start` seconds (where it was playing): in a window of its
// own that stays above other windows and apps (Chrome and Edge on a computer: Document
// Picture-in-Picture), else in the app's floating player (PipFloat.vue, ui.pip), which stays while
// pages change (a NAS file there has the browser's own PiP button too). Call it straight from a
// click: the window may be opened only then. The music pauses, as for any video.
type DocPip = { requestWindow(o: { width: number; height: number }): Promise<Window>; window: Window | null }
const docPip = () => (window as unknown as { documentPictureInPicture?: DocPip }).documentPictureInPicture

// YouTube's player wants to know the site it is on (else error 153): the origin, and a Referer
export const youtubeEmbed = (id: string, start: number) =>
  `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&playsinline=1&rel=0&start=${Math.floor(start)}&origin=${encodeURIComponent(location.origin)}`

export async function openPip(video: VideoListItem, start = 0): Promise<void> {
  const ui = useUi()
  const player = usePlayer()
  if (player.playing) player.toggle()
  const api = docPip()
  if (api) {
    try {
      api.window?.close() // one at a time
      const w = await api.requestWindow({ width: 480, height: 270 })
      fill(w, video, start)
      ui.pip = null
      return
    } catch {
      /* refused (not from a click, or closed at once): the floating player */
    }
  }
  ui.pip = { video, start }
}

function fill(w: Window, video: VideoListItem, start: number) {
  const d = w.document
  d.title = video.title
  d.body.style.cssText = 'margin:0;background:#000;overflow:hidden'
  let el: HTMLIFrameElement | HTMLVideoElement
  if (video.youtube_id) {
    // the PiP window has no address of its own, so no Referer: YouTube's player opened from a page of the app
    el = d.createElement('iframe')
    el.src = `${location.origin}/pip-youtube.html?v=${encodeURIComponent(video.youtube_id)}&t=${Math.floor(start)}`
    el.allow = 'autoplay; encrypted-media; fullscreen; picture-in-picture'
    el.setAttribute('allowfullscreen', '')
  } else {
    const v = d.createElement('video')
    v.src = `${location.origin}/api/v1/videos/${video.id}/file`
    v.controls = true
    v.autoplay = true
    v.playsInline = true
    bindFileVolume(v)
    if (start > 0) v.addEventListener('loadedmetadata', () => (v.currentTime = start), { once: true })
    el = v
  }
  el.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;border:0;background:#000'
  d.body.replaceChildren(el)
}
