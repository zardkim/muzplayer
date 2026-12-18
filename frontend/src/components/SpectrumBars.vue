<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { windowShown } from '../native'
import { Meter } from '../spectrum'
import { barColors } from '../spectrumColors'
import { usePlayer } from '../stores/player'
import { useUi } from '../stores/ui'

// Bars moving with the music (Settings → player): low notes on the left, high ones on the right, a
// peak mark over each falling slowly; a strong beat lifts them all a little. Dots or bars, in the
// colour picked (spectrumColors.ts; the cover's: the text colour given it). Drawn only while a song plays; paused, they settle and it stops.
// `live`: the sound itself is looked at (the PC player's page), else the server's levels (spectrum.ts).
const props = defineProps<{ look: 'dots' | 'bars'; live?: boolean; small?: boolean; dark?: boolean }>()
const player = usePlayer()
const ui = useUi()
const canvas = ref<HTMLCanvasElement | null>(null)
const meter = new Meter(props.live)

let frame = 0
let last = 0
let colours: string[] = []
let colourAt = 0
let width = 0
let height = 0

function draw(now: number) {
  frame = 0
  const el = canvas.value
  const g = el?.getContext('2d')
  if (!el || !g || !windowShown.value || !width) return // (not laid out: its ResizeObserver starts it again)
  const dt = Math.min(0.1, (now - last) / 1000)
  if (dt < 0.014) return void (frame = requestAnimationFrame(draw)) // 60 a second is plenty
  last = now
  const step = props.look === 'dots' ? (props.small ? 5 : 7) : props.small ? 6 : 9
  const n = Math.max(6, Math.floor((width + 2) / step))
  const on = meter.step(n, dt)
  if (now - colourAt > 400 || colours.length !== n) [colours, colourAt] = [barColors(ui.playerPrefs.spectrumColor === 'white' && onWhite() ? 'cover' : ui.playerPrefs.spectrumColor, n, getComputedStyle(el).color, tones()), now]
  paint(g, n, step)
  if (on) frame = requestAnimationFrame(draw)
}

// on the PC's white page (a white cover) the darker of the cover's colours; the phone's player is always dark
const onWhite = () => !props.dark && ui.coverLit && !!ui.coverPalette?.light
const tones = () => (onWhite() ? ui.songPalette?.tonesLight : ui.songPalette?.tones)

function paint(g: CanvasRenderingContext2D, n: number, step: number) {
  const { bars, peaks } = meter
  g.clearRect(0, 0, width, height)
  const w = step - (props.small ? 1.5 : 2)
  if (props.look === 'dots') {
    const dot = props.small ? 2 : 3
    const rows = Math.floor((height + 1) / (dot + 1))
    for (let i = 0; i < n; i++) {
      g.fillStyle = colours[i]
      const lit = Math.max(1, Math.round(bars[i] * (rows - 1)))
      g.globalAlpha = 0.72
      for (let r = 0; r < lit; r++) g.fillRect(i * step, height - dot - r * (dot + 1), w, dot)
      const p = Math.round(peaks[i] * (rows - 1))
      g.globalAlpha = 1
      if (p >= lit) g.fillRect(i * step, height - dot - p * (dot + 1), w, dot)
    }
    g.globalAlpha = 1
    return
  }
  const room = height - (props.small ? 4 : 6)
  for (let i = 0; i < n; i++) {
    g.fillStyle = colours[i]
    const h = Math.max(2, bars[i] * room)
    g.beginPath()
    if (g.roundRect) g.roundRect(i * step, height - h, w, h, [2, 2, 0, 0])
    else g.rect(i * step, height - h, w, h) // (Safari before 16)
    g.fill()
    const p = Math.max(h, peaks[i] * room)
    g.fillRect(i * step, height - p - (props.small ? 3 : 4), w, props.small ? 1.5 : 2)
  }
}

function run() {
  if (frame) return
  last = performance.now() - 16
  frame = requestAnimationFrame(draw)
}
// the sound can only be looked at once the page was clicked: opened another way, the next click does it
const clicked = () => {
  if (props.live && player.playing) player.needSpectrum()
}
watch(() => [props.look, player.playing, windowShown.value, ui.playerPrefs.spectrumColor, ui.coverPalette, ui.songPalette], () => {
  clicked()
  colourAt = 0
  run()
})
let ro: ResizeObserver | null = null
onMounted(() => {
  clicked()
  if (props.live) window.addEventListener('click', clicked)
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
  <canvas ref="canvas" class="block" aria-hidden="true" />
</template>
