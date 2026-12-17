import { coverUrl } from './api'

// The PC player's page in the cover's colours (Settings → display): a dark background in the cover's
// most striking colour, and a light tint of it for what is highlighted. White text reads on every
// one: the background's brightness is fixed, only its hue and how strong it is come from the cover.
export interface Palette { top: string; bottom: string; solid: string; accent: string }

const cache = new Map<string, Promise<Palette | null>>()
type Rgb = [number, number, number] // linear light, 0-1

const toLinear = (c: number) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4))
const toSrgb = (c: number) => Math.round(255 * (c <= 0.0031308 ? c * 12.92 : 1.055 * Math.pow(c, 1 / 2.4) - 0.055))
const luminance = ([r, g, b]: Rgb) => 0.2126 * r + 0.7152 * g + 0.0722 * b
const css = (c: Rgb) => `rgb(${c.map((x) => toSrgb(Math.min(1, Math.max(0, x)))).join(' ')})`
const mix = (a: Rgb, b: Rgb, t: number) => a.map((x, i) => x + (b[i] - x) * t) as Rgb

/** The colour at a given brightness, its hue kept; `grey`: how much of it is taken out. */
function at(c: Rgb, lum: number, grey: number): Rgb {
  const l = Math.max(luminance(c), 1e-4)
  const scaled = c.map((x) => (x * lum) / l) as Rgb
  return mix(scaled, [lum, lum, lum], grey)
}

/** The most striking colour: pixels counted by hue, the colourful ones for more; a cover without
 *  real colour (black and white) gives its plain average. */
function striking(px: Uint8ClampedArray): Rgb {
  const bins = Array.from({ length: 24 }, () => ({ w: 0, c: [0, 0, 0] as Rgb }))
  const all: Rgb = [0, 0, 0]
  const n = px.length / 4
  for (let i = 0; i < px.length; i += 4) {
    const [r, g, b] = [px[i] / 255, px[i + 1] / 255, px[i + 2] / 255]
    const lin: Rgb = [toLinear(r), toLinear(g), toLinear(b)]
    for (let k = 0; k < 3; k++) all[k] += lin[k] / n
    const max = Math.max(r, g, b)
    const chroma = max - Math.min(r, g, b)
    if (chroma < 0.12) continue
    const h = max === r ? ((g - b) / chroma + 6) % 6 : max === g ? (b - r) / chroma + 2 : (r - g) / chroma + 4
    const bin = bins[Math.floor(h * 4) % 24]
    const w = chroma * chroma
    bin.w += w
    for (let k = 0; k < 3; k++) bin.c[k] += lin[k] * w
  }
  // a hue with its neighbours, so one on the edge of two bins isn't split
  let best = 0
  let most = 0
  bins.forEach((b, i) => {
    const w = b.w + 0.5 * (bins[(i + 1) % 24].w + bins[(i + 23) % 24].w)
    if (w > most) [best, most] = [i, w]
  })
  if (bins[best].w / n < 0.004) return all
  return bins[best].c.map((x) => x / bins[best].w) as Rgb
}

export function coverPalette(albumId: number, v?: number): Promise<Palette | null> {
  const url = coverUrl(albumId, 'thumb', v)
  let hit = cache.get(url)
  if (!hit) {
    hit = new Promise((resolve) => {
      const img = new Image()
      img.onload = () => {
        try {
          const size = 40
          const canvas = document.createElement('canvas')
          canvas.width = canvas.height = size
          const ctx = canvas.getContext('2d', { willReadFrequently: true })!
          ctx.drawImage(img, 0, 0, size, size)
          const c = striking(ctx.getImageData(0, 0, size, size).data)
          let accent = at(c, 0.5, 0)
          const over = Math.max(...accent)
          if (over > 1) accent = accent.map((x) => x / over) as Rgb
          // (towards white until it is bright enough to read on the background)
          const l = luminance(accent)
          if (l < 0.5) accent = mix(accent, [1, 1, 1], (0.5 - l) / (1 - l))
          resolve({ top: css(at(c, 0.05, 0.2)), bottom: css(at(c, 0.014, 0.2)), solid: css(at(c, 0.022, 0.35)), accent: css(accent) })
        } catch {
          resolve(null)
        }
      }
      img.onerror = () => {
        cache.delete(url) // asked for again next time
        resolve(null)
      }
      img.src = url
    })
    cache.set(url, hit)
  }
  return hit
}
