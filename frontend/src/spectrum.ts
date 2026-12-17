import { readSpectrum } from './audioGraph'
import { appConfig } from './config'
import { usePlayer } from './stores/player'

// What the bars that move with the music show (SpectrumBars, the desktop app's mini player). Two ways
// to know the sound: look at it as it plays (`live`, the PC player's page: needs Web Audio), or the
// song's levels worked out by the server (backend spectrum.py), read at the place being played. The
// second leaves the playing itself alone: phones (an iPhone would stop the music when the screen
// locks) and the small players use it.

const LOW = 45 // Hz; the same range in tools/spectrum.c
const HIGH = 15000
const RANGE = 48 // dB from an empty bar to a full one
const calm = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

interface Levels { fps: number; bands: number; data: Uint8Array }
const songs = new Map<number, Levels | null>() // the last few songs'; null: asked, or none to be had
const asked = new Map<number, number>() // when the song was first wanted

/** The playing song's levels, asked for once it has played a moment (skipping through songs asks for none). */
function levelsOf(id: number): Levels | null {
  const hit = songs.get(id)
  if (hit !== undefined || !appConfig.spectrum) return hit ?? null
  const now = performance.now()
  const since = asked.get(id)
  if (since === undefined) {
    asked.clear()
    asked.set(id, now)
    return null
  }
  if (now - since < 700) return null
  asked.delete(id)
  songs.set(id, null)
  for (const k of songs.keys()) if (songs.size > 4) songs.delete(k)
  fetch(`/api/v1/tracks/${id}/spectrum`, { credentials: 'same-origin' })
    .then(async (r) => {
      if (!r.ok) return
      const d = new Uint8Array(await r.arrayBuffer())
      if (d.length > 8 && String.fromCharCode(...d.subarray(0, 4)) === 'MZS1') songs.set(id, { fps: d[4], bands: d[5], data: d.subarray(8) })
    })
    .catch(() => window.setTimeout(() => songs.delete(id), 10_000)) // the network gone: again later
  return null
}

/** One set of bars following the music: their heights and the peak marks over them (0-1). */
export class Meter {
  bars: number[] = []
  peaks: number[] = []
  private top = -30 // the loudest lately (dB): quiet songs fill the bars too
  private bass = 0 // the low end's running average (power): a beat stands out of it
  private pulse = 0
  private player = usePlayer()
  private live: boolean

  constructor(live = false) {
    this.live = live
  }

  /** On by `dt` seconds, `n` bars wide. False when they have settled and nothing plays. */
  step(n: number, dt: number): boolean {
    if (this.bars.length !== n) [this.bars, this.peaks] = [Array(n).fill(0), Array(n).fill(0)]
    const next = this.player.playing && this.player.mode === 'music' && this.player.volume > 0 ? this.read(n, dt) : null
    let moving = false
    for (let i = 0; i < n; i++) {
      const to = next?.[i] ?? 0
      this.bars[i] += (to - this.bars[i]) * (1 - Math.exp(-dt * (to > this.bars[i] ? 48 : 17))) // up at once, down softly
      this.peaks[i] = Math.max(this.bars[i], this.peaks[i] - 0.6 * dt)
      if (this.peaks[i] > 0.004) moving = true
    }
    return moving || this.player.playing
  }

  private read(n: number, dt: number): number[] | null {
    const db = (this.live && this.fromSound(n, dt)) || this.fromLevels(n, dt)
    if (!db) return null
    const loudest = Math.max(...db)
    this.top = loudest > this.top ? loudest : Math.max(-62, this.top - 6 * dt)
    this.pulse *= Math.exp(-dt * 10)
    return db.map((x) => Math.min(1, Math.max(0, 1 - (this.top - x) / RANGE) * (0.82 + 0.18 * this.pulse)))
  }

  /** A beat: the low end well above its average lifts all the bars a little. */
  private beat(power: number, dt: number) {
    if (!calm && power > 1e-6 && power > this.bass * 1.5 && this.pulse < 0.35) this.pulse = 1
    this.bass += (power - this.bass) * Math.min(1, dt * 2.5)
  }

  private fromSound(n: number, dt: number): number[] | null {
    const s = readSpectrum()
    if (!s) return null
    const per = s.rate / 2 / s.db.length // Hz a bin
    const gain = -20 * Math.log10(this.player.volume) // the bars show the song, not the volume
    const at = (hz: number) => {
      const x = Math.min(s.db.length - 2, hz / per)
      const i = Math.floor(x)
      return s.db[i] + (s.db[i + 1] - s.db[i]) * (x - i)
    }
    const out: number[] = []
    for (let i = 0; i < n; i++) {
      const from = LOW * Math.pow(HIGH / LOW, i / n)
      const to = LOW * Math.pow(HIGH / LOW, (i + 1) / n)
      let db = at((from + to) / 2)
      for (let k = Math.ceil(from / per); k <= to / per && k < s.db.length; k++) db = Math.max(db, s.db[k])
      // music gets weaker towards the high notes: evened out, so the right side moves too
      out.push(Number.isFinite(db) ? db + gain + 3.5 * Math.log2((from + to) / 2 / 1000) : -200)
    }
    let power = 0
    for (let k = Math.ceil(40 / per); k <= 150 / per; k++) power += Math.pow(10, (s.db[k] + gain) / 10)
    this.beat(power, dt)
    return out
  }

  private fromLevels(n: number, dt: number): number[] | null {
    const id = this.player.current?.id
    const s = id === undefined ? null : levelsOf(id)
    if (!s) return null
    const x = this.player.position() * s.fps
    const f = Math.floor(x)
    if (f < 0 || (f + 2) * s.bands > s.data.length) return null
    const band = (b: number) => {
      const a = s.data[f * s.bands + b]
      return (a + (s.data[(f + 1) * s.bands + b] - a) * (x - f)) / 2.5 - 100
    }
    const out: number[] = []
    for (let i = 0; i < n; i++) {
      const b = Math.min(s.bands - 1, Math.max(0, ((i + 0.5) / n) * s.bands - 0.5))
      const k = Math.min(s.bands - 2, Math.floor(b))
      out.push(band(k) + (band(k + 1) - band(k)) * (b - k))
    }
    let power = 0
    for (let b = 0; b < 5; b++) power += Math.pow(10, (band(b) + 12) / 10) // the lowest notes (their lift taken back, about)
    this.beat(power, dt)
    return out
  }
}
