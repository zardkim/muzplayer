import { api, query } from './api'
import type { Track } from './types'

// The search page's ten songs at random, fetched ahead: picking them makes the server shuffle the
// whole library, which takes a moment. One batch waits ready (fetched when the app is idle after
// login, and again after each batch is shown), so opening the page or "other songs" shows it at once.

export const PICKS = 10
let shownLately: number[] = [] // not picked again soon (the last 500 shown)
let ready: Promise<Track[]> | null = null
let owner: number | null = null // whose batch it is (another login starts afresh)

function ask(): Promise<Track[]> {
  return api<{ tracks: Track[] }>(`/stations/library${query({ limit: PICKS, exclude: shownLately.join(',') || undefined })}`).then((r) => r.tracks)
}

async function fetchBatch(): Promise<Track[]> {
  let tracks = await ask()
  if (tracks.length < PICKS && shownLately.length) {
    shownLately = [] // a small library, all of it shown: from the start again
    tracks = await ask()
  }
  return tracks
}

/** Gets the next batch ready (nothing if one is ready or on its way). */
export function prefetchPicks(userId: number) {
  if (owner !== userId) {
    owner = userId
    shownLately = []
    ready = null
  }
  if (!ready) {
    ready = fetchBatch()
    ready.catch(() => (ready = null)) // failed: asked again next time
  }
}

/** The batch to show now (the one ready, else fetched now); the one after is fetched behind it. */
export async function takePicks(userId: number): Promise<Track[]> {
  prefetchPicks(userId)
  const batch = ready!
  ready = null
  try {
    const tracks = await batch
    shownLately = [...shownLately, ...tracks.map((x) => x.id)].slice(-500)
    return tracks
  } finally {
    prefetchPicks(userId)
  }
}

/** Logged out: nothing kept. */
export function forgetPicks() {
  owner = null
  ready = null
  shownLately = []
}
