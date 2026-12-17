<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { readSpectrum } from '../audioGraph'
import { usePlayer } from '../stores/player'

// Bars moving with the music on the PC player (Settings → display): low notes on the left, high ones
// on the right, a peak mark over each falling slowly; a strong beat lifts them all a little. Dots in
// the highlight colour, or a rainbow. Drawn only while a song plays; paused, they settle and it stops.
const props = defineProps<{ look: 'dots' | 'rainbow' }>()
const player = usePlayer()
const canvas = ref<HTMLCanvasElement | null>(null)
const calm = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

const LOW = 45 // Hz
const HIGH = 15000
const RANGE = 48 // dB from an empty bar to a full one
let frame = 0
let last = 0
let bars: number[] = [] // heights 0-1
let peaks: number[] = []
let top = -30 // the loudest lately (dB): quiet songs fill the bars too
let bass = 0 // the low end's running average (power), a beat stands out of it
let pulse = 0
let colour = ''
let colourAt = 0
let width = 0
let height = 0

function read(n: number, dt: number): number[] {
  const s = player.volume > 0 ? readSpectrum() : null
  if (!s) return Array(n).fill(0)
  const per = s.rate / 2 / s.db.length // Hz a bin
  const gain = -20 * Math.log10(player.volume) // the bars show the song, not the volume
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
  const loudest = Math.max(...out)
  top = loudest > top ? loudest : Math.max(-62, top - 5 * dt)
  // a beat: the low end well above its average
  let power = 0
  for (let k = Math.ceil(40 / per); k <= 150 / per; k++) power += Math.pow(10, (s.db[k] + gain) / 10)
  if (!calm && power > 1e-6 && power > bass * 1.6 && pulse < 0.3) pulse = 1
  bass += (power - bass) * Math.min(1, dt * 2.5)
  pulse *= Math.exp(-dt * 8)
  return out.map((db) => Math.min(1, Math.max(0, 1 - (top - db) / RANGE) * (0.86 + 0.14 * pulse)))
}

function draw(now: number) {
  frame = 0
  const el = canvas.value
  const g = el?.getContext('2d')
  if (!el || !g) return
  const dt = Math.min(0.1, (now - last) / 1000)
  if (dt < 0.014) return void (frame = requestAnimationFrame(draw)) // 60 a second is plenty
  last = now
  const step = props.look === 'dots' ? 7 : 9
  const n = Math.max(8, Math.floor((width + 2) / step))
  if (bars.length !== n) [bars, peaks] = [Array(n).fill(0), Array(n).fill(0)]
  const next = player.playing ? read(n, dt) : Array(n).fill(0)
  let moving = false
  for (let i = 0; i < n; i++) {
    bars[i] += (next[i] - bars[i]) * (1 - Math.exp(-dt * (next[i] > bars[i] ? 32 : 11))) // up at once, down softly
    peaks[i] = Math.max(bars[i], peaks[i] - 0.38 * dt)
    if (peaks[i] > 0.004) moving = true
  }
  if (now - colourAt > 400) [colour, colourAt] = [getComputedStyle(el).color, now]
  paint(g, n, step)
  if (player.playing || moving) frame = requestAnimationFrame(draw)
}

function paint(g: CanvasRenderingContext2D, n: number, step: number) {
  g.clearRect(0, 0, width, height)
  const w = step - 2
  if (props.look === 'dots') {
    const rows = Math.floor((height + 1) / 4)
    g.fillStyle = colour
    for (let i = 0; i < n; i++) {
      const lit = Math.max(1, Math.round(bars[i] * (rows - 1)))
      g.globalAlpha = 0.72
      for (let r = 0; r < lit; r++) g.fillRect(i * step, height - 3 - r * 4, w, 3)
      const p = Math.round(peaks[i] * (rows - 1))
      g.globalAlpha = 1
      if (p >= lit) g.fillRect(i * step, height - 3 - p * 4, w, 3)
    }
    g.globalAlpha = 1
    return
  }
  for (let i = 0; i < n; i++) {
    g.fillStyle = `hsl(${Math.round((i / n) * 290)} 88% 60%)`
    const h = Math.max(2, bars[i] * (height - 6))
    g.beginPath()
    g.roundRect(i * step, height - h, w, h, [2, 2, 0, 0])
    g.fill()
    const p = Math.max(h, peaks[i] * (height - 6))
    g.fillRect(i * step, height - p - 4, w, 2)
  }
}

function run() {
  if (frame) return
  last = performance.now() - 16
  frame = requestAnimationFrame(draw)
}
watch(() => [props.look, player.playing], () => {
  if (player.playing) player.needSpectrum()
  colourAt = 0
  run()
})
// the sound can only be looked at once the page was clicked: opened another way, the next click does it
const clicked = () => {
  if (player.playing) player.needSpectrum()
}
let ro: ResizeObserver | null = null
onMounted(() => {
  clicked()
  window.addEventListener('click', clicked)
  ro = new ResizeObserver(() => {
    const el = canvas.value
    if (!el) return
    const dpr = window.devicePixelRatio || 1
    width = el.clientWidth
    height = el.clientHeight
    el.width = Math.round(width * dpr)
    el.height = Math.round(height * dpr)
    el.getContext('2d')?.setTransform(dpr, 0, 0, dpr, 0, 0)
    run()
  })
  ro.observe(canvas.value!)
})
onUnmounted(() => {
  window.removeEventListener('click', clicked)
  ro?.disconnect()
  cancelAnimationFrame(frame)
})
</script>

<template>
  <canvas ref="canvas" class="block h-12 w-full text-accent" aria-hidden="true" />
</template>
