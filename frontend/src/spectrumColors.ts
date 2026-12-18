// The colours of the bars that move with the music (stores/ui.ts spectrumColor): the cover's own (the
// highlight colour where they are drawn), two or three of the cover's colours (coverPalette.ts tones),
// a rainbow, two-colour blends and plain ones. On the players a click on the bars goes through CYCLE.
const BLENDS: Record<string, [string, string]> = {
  sunset: ['#ff4d6d', '#ffc45e'],
  ocean: ['#22d3ee', '#7a6cff'],
  aurora: ['#34e0a1', '#b58cff'],
}
const PLAIN: Record<string, string> = {
  white: '#ffffff', red: '#ff5a5f', orange: '#ff9838', yellow: '#ffd43b', green: '#3ddc84', blue: '#4dabf7', pink: '#ff6bcb',
}
const FROM_COVER: Record<string, number> = { cover2: 2, cover3: 3 }
export const SPECTRUM_COLORS = ['cover', 'cover2', 'cover3', 'rainbow', ...Object.keys(BLENDS), ...Object.keys(PLAIN)]
/** What a click on the bars goes through, in order ('off': no bars). */
export const CYCLE = ['cover', 'cover2', 'cover3', 'rainbow', 'off'] as const

const hex = (c: string) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16))
/** `n` colours going evenly from the first of `stops` to the last. */
function spread(stops: string[], n: number): string[] {
  const rgb = stops.map(hex)
  return Array.from({ length: n }, (_, i) => {
    const at = (i / Math.max(1, n - 1)) * (rgb.length - 1)
    const k = Math.min(rgb.length - 2, Math.floor(at))
    const [a, b] = [rgb[k], rgb[k + 1]]
    return `rgb(${a.map((x, j) => Math.round(x + (b[j] - x) * (at - k))).join(' ')})`
  })
}

/** The colour of each of `n` bars, `own` being the highlight colour where they are and `tones` the
 *  cover's colours (none known yet: `own` for them too). */
export function barColors(c: string, n: number, own: string, tones?: string[] | null): string[] {
  if (c === 'rainbow') return Array.from({ length: n }, (_, i) => `hsl(${Math.round((i / n) * 290)} 88% 60%)`)
  if (BLENDS[c]) return spread(BLENDS[c], n)
  if (FROM_COVER[c] && tones?.length) return spread(tones.slice(0, FROM_COVER[c]), n)
  return Array.from({ length: n }, () => PLAIN[c] ?? own)
}
