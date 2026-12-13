// The music videos' volume: one for all of them, NAS files and YouTube ones alike, kept as set
// (this browser). The browser's <video> tells when it changes; YouTube's player doesn't (its
// controls are in its own frame), so it is read every second while one is open.
import type { YTPlayer } from './youtube'

const KEY = 'muz_video_volume'
type Volume = { volume: number; muted: boolean } // volume 0..1

function load(): Volume {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || 'null')
    if (v && typeof v.volume === 'number' && v.volume >= 0 && v.volume <= 1) return { volume: v.volume, muted: !!v.muted }
  } catch {
    /* none kept */
  }
  return { volume: 1, muted: false }
}

const state = load()

function save(volume: number, muted: boolean) {
  if (Math.abs(volume - state.volume) < 0.005 && muted === state.muted) return
  state.volume = volume
  state.muted = muted
  try {
    localStorage.setItem(KEY, JSON.stringify(state))
  } catch {
    /* kept for this page only */
  }
}

/** A NAS file's <video>: given the kept volume, and what the person sets is kept. */
export function bindFileVolume(el: HTMLVideoElement) {
  el.volume = state.volume
  el.muted = state.muted
  el.addEventListener('volumechange', () => save(el.volume, el.muted))
}

/** YouTube's player, when ready: given the kept volume, and what the person sets is kept. On a
 * phone or a tablet the volume is the device's and the player starts muted on purpose (to start by
 * itself), so there only the volume is given and nothing is kept. Returns the stop. */
export function bindYoutubeVolume(yt: YTPlayer, touch: boolean): () => void {
  yt.setVolume?.(Math.round(state.volume * 100))
  if (touch) return () => {}
  if (state.muted) yt.mute?.()
  else yt.unMute?.()
  const timer = window.setInterval(() => {
    const v = yt.getVolume?.()
    const m = yt.isMuted?.()
    if (typeof v === 'number' && typeof m === 'boolean') save(v / 100, m)
  }, 1000)
  return () => window.clearInterval(timer)
}
