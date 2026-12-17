import { coverUrl } from './api'

// The window in the cover's colours (PC, Settings → player): a white cover gives a white page with dark
// text, a black one a black page, any other a dark page in the cover's most striking colour; and a tint
// of that colour for what is highlighted. The text reads on every one: how bright the background is
// doesn't depend on the cover, only its hue and how strong it is.
export interface Palette {
  light: boolean // a white page: dark text on it
  top: string
  bottom: string
  solid: string
  raised: string // a panel on solid
  accent: string
  bright: string // the accent for a dark background, whatever this one is (the phone's player)
}

const cache = new Map<string, Promise<Palette | null>>()
type Rgb = [number, number, number] // linear light, 0-1

const toLinear = (c: number) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4))
const toSrgb = (c: number) => Math.round(255 * (c <= 0.0031308 ? c * 12.92 : 1.055 * Math.pow(c, 1 / 2.4) - 0.055))
const luminance = ([r, g, b]: Rgb) => 0.2126 * r + 0.7152 * g + 0.0722 * b
const css = (c: Rgb) => `#${c.map((x) => toSrgb(Math.min(1, Math.max(0, x))).toString(16).padStart(2, '0')).join('')}`
const mix = (a: Rgb, b: Rgb, t: number) => a.map((x, i) => x + (b[i] - x) * t) as Rgb

/** The colour at a given brightness, its hue kept; `grey`: how much of it is taken out. */
function at(c: Rgb, lum: number, grey: number): Rgb {
  const l = Math.max(luminance(c), 1e-4)
  const scaled = c.map((x) => (x * lum) / l) as Rgb
  return mix(scaled, [lum, lum, lum], grey)
}

/** What the cover is: mostly white, mostly black, grey, or of a colour; and its most striking colour
 *  (pixels counted by hue, the colourful ones for more), null when it has hardly any. */
function look(px: Uint8ClampedArray, size: number): { kind: 'white' | 'black' | 'grey' | 'colour'; colour: Rgb | null } {
  const bins = Array.from({ length: 24 }, () => ({ w: 0, c: [0, 0, 0] as Rgb }))
  let [total, white, black, colourful, bright] = [0, 0, 0, 0, 0]
  for (let i = 0; i < px.length; i += 4) {
    const [r, g, b] = [px[i] / 255, px[i + 1] / 255, px[i + 2] / 255]
    const lin: Rgb = [toLinear(r), toLinear(g), toLinear(b)]
    const max = Math.max(r, g, b)
    const chroma = max - Math.min(r, g, b)
    // the edge counts double: the ground a picture stands on
    const x = (i / 4) % size
    const y = Math.floor(i / 4 / size)
    const edge = Math.min(x, y, size - 1 - x, size - 1 - y) < size * 0.12 ? 2 : 1
    total += edge
    bright += luminance(lin) * edge
    if (max > 0.8 && chroma < 0.13) white += edge
    else if (max < 0.17 || (max < 0.26 && chroma < 0.08)) black += edge
    else if (chroma > 0.16) colourful += edge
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
  const colour = bins[best].w / (px.length / 4) < 0.003 ? null : (bins[best].c.map((x) => x / bins[best].w) as Rgb)
  const kind =
    white / total > 0.45 && white > black && white > colourful ? 'white'
    : black / total > 0.5 && black > colourful ? 'black'
    : colour && colourful / total > 0.12 ? 'colour'
    // hardly any colour: a black and white picture, by how bright it is
    : bright / total > 0.5 ? 'white' : bright / total < 0.03 ? 'black' : 'grey'
  return { kind, colour }
}

const GREY: Rgb = [0.5, 0.5, 0.5]
/** The highlight on a dark background: as strong as it gets, then towards white until it reads. */
function onDark(c: Rgb): Rgb {
  let a = at(c, 0.5, 0)
  const over = Math.max(...a)
  if (over > 1) a = a.map((x) => x / over) as Rgb
  const l = luminance(a)
  return l < 0.5 ? mix(a, [1, 1, 1], (0.5 - l) / (1 - l)) : a
}
/** The highlight on a white background: darkened until it reads. */
const onLight = (c: Rgb) => (luminance(c) > 0.13 ? at(c, 0.13, 0) : c)

function palette({ kind, colour }: ReturnType<typeof look>): Palette {
  const bright = css(onDark(colour ?? GREY))
  const c = colour ?? GREY
  if (kind === 'white') return { light: true, top: '#ffffff', bottom: '#efeff1', solid: '#ffffff', raised: '#f4f4f5', accent: colour ? css(onLight(colour)) : '#3f3f46', bright }
  if (kind === 'black') return { light: false, top: '#161617', bottom: '#050505', solid: '#101011', raised: '#1c1c1e', accent: bright, bright }
  const ground = kind === 'grey' ? GREY : c
  return { light: false, top: css(at(ground, 0.05, 0.2)), bottom: css(at(ground, 0.014, 0.2)), solid: css(at(ground, 0.022, 0.35)), raised: css(at(ground, 0.04, 0.35)), accent: bright, bright }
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
          resolve(palette(look(ctx.getImageData(0, 0, size, size).data, size)))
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
