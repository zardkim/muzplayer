// The colours of the bars that move with the music (stores/ui.ts spectrumColor): the cover's own (the
// highlight colour where they are drawn), a rainbow, two-colour blends and plain ones.
const BLENDS: Record<string, [string, string]> = {
  sunset: ['#ff4d6d', '#ffc45e'],
  ocean: ['#22d3ee', '#7a6cff'],
  aurora: ['#34e0a1', '#b58cff'],
}
const PLAIN: Record<string, string> = {
  white: '#ffffff', red: '#ff5a5f', orange: '#ff9838', yellow: '#ffd43b', green: '#3ddc84', blue: '#4dabf7', pink: '#ff6bcb',
}
export const SPECTRUM_COLORS = ['cover', 'rainbow', ...Object.keys(BLENDS), ...Object.keys(PLAIN)]

const RAINBOW = 'hsl(0 88% 60%), hsl(60 88% 55%), hsl(120 70% 50%), hsl(190 88% 55%), hsl(240 88% 65%), hsl(290 88% 60%)'
/** How it looks on the button that picks it (CSS background). */
export function swatch(c: string): string {
  if (c === 'rainbow') return `linear-gradient(90deg, ${RAINBOW})`
  if (BLENDS[c]) return `linear-gradient(90deg, ${BLENDS[c].join(', ')})`
  return PLAIN[c] ?? 'var(--bars-own, var(--color-accent))'
}

const hex = (c: string) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16))
/** The colour of each of `n` bars, `own` being the highlight colour where they are. */
export function barColors(c: string, n: number, own: string): string[] {
  const blend = BLENDS[c]
  const [a, b] = blend ? blend.map(hex) : [[], []]
  return Array.from({ length: n }, (_, i) => {
    if (c === 'rainbow') return `hsl(${Math.round((i / n) * 290)} 88% 60%)`
    if (blend) return `rgb(${a.map((x, k) => Math.round(x + ((b[k] - x) * i) / Math.max(1, n - 1))).join(' ')})`
    return PLAIN[c] ?? own
  })
}
