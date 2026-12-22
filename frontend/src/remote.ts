import { ref, watch } from 'vue'
import { api } from './api'
import { i18n } from './i18n'
import { native } from './native'
import { plog } from './playerLog'
import { loadStations } from './radio'
import { usePlayer } from './stores/player'
import { useUi } from './stores/ui'
import type { BookDetail, Track } from './types'

// Remote control (backend app/remote.py): this tab tells the server what it is playing, and does
// what it is asked from elsewhere (the same app on another device, an assistant). The connection
// needs the session cookie, so it starts and stops with the signed-in user (App.vue).
//
// One WebSocket per tab, kept open while the app is. A phone may freeze it in the background: on
// coming back, or on the browser's next chance, it opens again on its own, and the server always
// has the device's own last state to show meanwhile.

const ID_KEY = 'muz.device.id' // made once per browser (kept across reloads: the same device)
const TAB_KEY = 'muz.device.tab' // per tab (sessionStorage): two tabs are two players, not one
const NAME_KEY = 'muz.device.name'
const RECEIVE_KEY = 'muz.device.receive' // '1': this device takes commands (Settings → connect); off until turned on
const RETRY_MAX_MS = 30_000
const PING_MS = 25_000 // some proxies drop a socket nothing has used
const POSITION_MS = 5_000 // while playing: where the song is now, for whoever is watching
const DEBOUNCE_MS = 250
const START_GRACE_MS = 700 // after play: a moment for it to begin before saying it did not
const STATE_SETTLE_MS = 200 // after any command: its effect, before the state goes back with the answer

function storage(key: string, value: string): string {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* storage unavailable: the device id lasts this tab only */
  }
  return value
}

function kept(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

/** This tab's own mark. Two tabs of the same browser are two players, and each holds its own
 *  socket: with one id they would keep closing each other's. A reload keeps the same mark. */
function tabMark(): string {
  try {
    const saved = sessionStorage.getItem(TAB_KEY)
    if (saved) return saved
    const made = Math.random().toString(36).slice(2, 8)
    sessionStorage.setItem(TAB_KEY, made)
    return made
  } catch {
    return Math.random().toString(36).slice(2, 8) // storage unavailable: a new device each load
  }
}

/** This browser's device id: made once, kept, so a reload is the same device with a new socket. */
function deviceId(): string {
  let base = kept(ID_KEY)
  if (!base) {
    base = typeof crypto.randomUUID === 'function' ? crypto.randomUUID() : `dev-${Date.now()}-${Math.random().toString(36).slice(2)}`
    storage(ID_KEY, base)
  }
  return `${base.slice(0, 40)}-${tabMark()}`
}

/** This device takes commands from elsewhere (turned on here, in Settings: not any page signed in,
 *  so an assistant opening the site in its own browser never becomes the player). The Windows / Mac
 *  app is a player by itself: on until turned off (Siri and the phone play on it while it runs). */
export function receiving(): boolean {
  const saved = kept(RECEIVE_KEY)
  return saved === null ? !!native : saved === '1'
}
export function setReceiving(on: boolean): void {
  storage(RECEIVE_KEY, on ? '1' : '0')
  if (wanted) startRemote() // connect again, saying so
}
export function setDeviceName(name: string): void {
  storage(NAME_KEY, name.trim().slice(0, 80) || defaultName())
  if (wanted) startRemote()
}
export const thisDevice = () => deviceId()

/** A name for the device list: what the browser says it is on ("iPhone Safari", "Windows Chrome"). */
export function deviceName(): string {
  const saved = kept(NAME_KEY)
  return saved || storage(NAME_KEY, defaultName())
}
function defaultName(): string {
  if (native) return native.platform === 'mac' ? 'Mac 앱' : 'Windows 앱'
  const ua = navigator.userAgent
  const browser = /Edg\//.test(ua)
    ? 'Edge'
    : /OPR\//.test(ua)
      ? 'Opera'
      : /Firefox\//.test(ua)
        ? 'Firefox'
        : /Chrome\//.test(ua)
          ? 'Chrome'
          : /Safari\//.test(ua)
            ? 'Safari'
            : 'Browser'
  const os = /iPhone/.test(ua)
    ? 'iPhone'
    : /iPad/.test(ua)
      ? 'iPad'
      : /Android/.test(ua)
        ? 'Android'
        : /Mac OS X/.test(ua)
          ? 'Mac'
          : /Windows/.test(ua)
            ? 'Windows'
            : /Linux/.test(ua)
              ? 'Linux'
              : ''
  return os ? `${os} ${browser}` : browser
}

type Incoming =
  | { type: 'hello'; device_id: string; device_name: string }
  | { type: 'pong' }
  | { type: 'command'; id: string; command: string; args?: Record<string, unknown>; sent_at?: number }
  | { type: 'cancel'; id: string }

// this tab's connection, for Settings → connect: 'failing' after a few tries in a row (a reverse
// proxy that doesn't pass WebSockets on is the usual reason)
export const remoteStatus = ref<'off' | 'connecting' | 'connected' | 'failing'>('off')

let socket: WebSocket | null = null
let wanted = false // the user is signed in: keep a connection
let retries = 0
let retryTimer = 0
let pingTimer = 0
let positionTimer = 0
let stateTimer = 0
let watching: (() => void) | null = null

function socketUrl(): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${location.host}/api/v1/remote/ws?device_id=${encodeURIComponent(deviceId())}&device_name=${encodeURIComponent(deviceName())}&receive=${receiving()}`
}

function send(message: unknown): void {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message))
}

/** What this player is doing, in the shape the server keeps and hands out (api/remote.py). */
function snapshot() {
  const player = usePlayer()
  const track = player.current
  return {
    mode: player.mode,
    playing: player.playing,
    // a book: on the whole-book timeline (what play_book's position means), not within its file
    position: Math.round((player.mode === 'book' ? player.bookPos : player.currentTime) * 10) / 10,
    duration: Math.round(((player.mode === 'book' ? player.book?.duration : player.duration) || 0) * 10) / 10,
    volume: Math.round(player.volume * 100) / 100,
    shuffle: player.shuffle,
    repeat: player.repeat,
    queue: player.queue.length,
    index: player.index,
    track: track
      ? {
          id: track.id,
          title: track.title,
          artist: track.artist,
          album: track.album,
          album_id: track.album_id,
          duration: track.duration,
        }
      : null,
    station: player.station ? { id: player.station.id, name: player.station.name } : null,
    book: player.book ? { id: player.book.id, title: player.book.title } : null,
  }
}

function sendState(): void {
  window.clearTimeout(stateTimer)
  stateTimer = 0
  send({ type: 'state', state: snapshot() })
}

/** A change of song, mode or settings goes at once-ish; the position, only every few seconds. */
function scheduleState(): void {
  if (stateTimer) return
  stateTimer = window.setTimeout(sendState, DEBOUNCE_MS)
}

function watchPlayer(): void {
  const player = usePlayer()
  watching = watch(
    () => [
      player.playing,
      player.current?.id ?? null,
      player.mode,
      player.station?.id ?? null,
      player.book?.id ?? null,
      player.volume,
      player.shuffle,
      player.repeat,
      player.queue.length,
      player.index,
    ],
    scheduleState,
  )
}

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms))

function number(args: Record<string, unknown>, key: string): number {
  const value = Number(args[key])
  if (!Number.isFinite(value)) throw new Error('invalid_args')
  return value
}

/** Play, and say so when the browser would not start it: sound needs a tap of its own first. */
async function started(): Promise<void> {
  await sleep(START_GRACE_MS)
  if (usePlayer().playing) return
  useUi().notify(i18n.global.t('remote.needsTap'), true)
  throw new Error('autoplay_blocked')
}

function wasPlaying(): boolean {
  return usePlayer().playing
}

/** Runs one command on this player. Throws (with a code the sender reads) when it can't. */
async function runCommand(command: string, args: Record<string, unknown>): Promise<void> {
  const player = usePlayer()
  switch (command) {
    case 'play': {
      if (wasPlaying()) return
      if (player.mode === 'music' && !player.current) throw new Error('queue_empty')
      player.toggle()
      return started()
    }
    case 'pause':
      if (wasPlaying()) player.toggle()
      return
    case 'toggle': {
      if (player.mode === 'music' && !player.current) throw new Error('queue_empty')
      const before = wasPlaying()
      player.toggle()
      if (!before) await started()
      return
    }
    case 'next':
      player.next()
      return
    case 'prev':
      player.prev()
      return
    case 'seek': {
      const seconds = Math.max(0, number(args, 'seconds'))
      if (player.mode === 'live') throw new Error('not_seekable')
      player.seek(seconds)
      return
    }
    case 'volume':
      player.volume = Math.min(1, Math.max(0, number(args, 'volume')))
      return
    case 'shuffle':
      // through the store's own toggle, so the queue is reordered the way the player's button does
      if (Boolean(args.on ?? args.shuffle ?? true) !== player.shuffle) player.toggleShuffle()
      return
    case 'repeat': {
      const value = String(args.mode ?? args.repeat ?? '')
      if (!['off', 'all', 'one'].includes(value)) throw new Error('invalid_args')
      player.repeat = value as 'off' | 'all' | 'one'
      return
    }
    case 'play_tracks': {
      const ids = Array.isArray(args.track_ids) ? args.track_ids.map(Number).filter(Number.isFinite) : []
      if (!ids.length) throw new Error('invalid_args')
      const found = (await api<{ items: Track[] }>(`/remote/tracks?ids=${ids.join(',')}`)).items.filter((t) => !t.missing)
      if (!found.length) throw new Error('track_missing')
      player.playTracks(found, args.index === undefined ? 0 : Math.min(found.length - 1, Math.max(0, number(args, 'index'))))
      return started()
    }
    case 'play_track': {
      const track = await api<Track>(`/remote/tracks/${number(args, 'track_id')}`)
      if (track.missing) throw new Error('track_missing')
      player.playTracks([track], 0)
      return started()
    }
    case 'play_album': {
      const album = await api<{ tracks: Track[] }>(`/albums/${number(args, 'album_id')}`)
      const tracks = album.tracks.filter((t) => !t.missing)
      if (!tracks.length) throw new Error('album_empty')
      const startAt = args.track_id === undefined ? 0 : Math.max(0, tracks.findIndex((t) => t.id === number(args, 'track_id')))
      player.playTracks(tracks, startAt)
      return started()
    }
    case 'play_playlist': {
      const list = await api<{ entries: { track: Track }[] }>(`/playlists/${number(args, 'playlist_id')}`)
      const tracks = list.entries.map((e) => e.track).filter((t) => !t.missing)
      if (!tracks.length) throw new Error('playlist_empty')
      const startAt = args.track_id === undefined ? 0 : Math.max(0, tracks.findIndex((t) => t.id === number(args, 'track_id')))
      player.playTracks(tracks, startAt)
      return started()
    }
    case 'play_station': {
      const id = String(args.station_id ?? '')
      const stations = (await loadStations()).stations
      const station = stations.find((s) => s.id === id)
      if (!station) throw new Error('station_not_found')
      player.playStation(station)
      return started()
    }
    case 'play_book': {
      const id = number(args, 'book_id')
      // seconds on the whole-book timeline; left out, the book goes on where this account left it
      const position = args.position === undefined || args.position === null ? undefined : Math.max(0, number(args, 'position'))
      if (player.mode === 'book' && player.book?.id === id) {
        // already open here: move it or go on, rather than loading the same book again
        if (position !== undefined) player.seekBook(position, true)
        else if (!wasPlaying()) player.toggle()
        return started()
      }
      const book = await api<BookDetail>(`/books/${id}`)
      if (!book.files?.length) throw new Error('book_empty')
      player.playBook(book, position)
      return started()
    }
    default:
      throw new Error('unknown_command')
  }
}

// A page asleep in the background (an iPhone with the screen off) gets a command only when it wakes,
// perhaps much later: a call or an alarm wakes it, and a "play" from Siri long ago would start the
// music then. The server takes back a command nobody answered in time ('cancel', right behind it);
// one sent long ago (by the server's clock) is dropped too.
const STALE_MS = 20_000
const CANCEL_WAIT_MS = 150 // a 'cancel' queued behind the command, read first
const cancelled = new Set<string>()

async function onCommand(message: { id: string; command: string; args?: Record<string, unknown>; sent_at?: number }): Promise<void> {
  const late = message.sent_at ? Date.now() - message.sent_at : 0
  plog('remote', `${message.command} late=${Math.round(late / 1000)}s hidden=${document.hidden} playing=${usePlayer().playing}`)
  if (late > STALE_MS) return plog('remote ignored', `${message.command}: sent ${Math.round(late / 1000)}s ago`)
  await sleep(CANCEL_WAIT_MS)
  if (cancelled.delete(message.id)) return plog('remote ignored', `${message.command}: taken back (the page was asleep)`)
  let ok = true
  let error: string | null = null
  try {
    await runCommand(message.command, message.args ?? {})
  } catch (e) {
    ok = false
    error = e instanceof Error ? e.message : 'failed'
  }
  await sleep(STATE_SETTLE_MS) // the player's own events (paused, the next song) land first
  sendState() // then where it got to, so the sender's answer carries it
  send({ type: 'ack', id: message.id, ok, error })
}

function onMessage(event: MessageEvent): void {
  if (typeof event.data !== 'string') return
  let message: Incoming
  try {
    message = JSON.parse(event.data) as Incoming
  } catch {
    return
  }
  if (message.type === 'command') void onCommand(message)
  else if (message.type === 'cancel') {
    cancelled.add(message.id)
    if (cancelled.size > 50) cancelled.delete(cancelled.values().next().value as string)
  }
}

function close(): void {
  window.clearTimeout(retryTimer)
  window.clearInterval(pingTimer)
  window.clearInterval(positionTimer)
  retryTimer = pingTimer = positionTimer = 0
  const was = socket
  socket = null
  if (was) {
    // our own closing is not news: nothing may try to reconnect because of it
    was.onopen = was.onmessage = was.onclose = null
    was.close()
  }
}

function open(): void {
  if (!wanted || socket) return
  let ws: WebSocket
  try {
    ws = new WebSocket(socketUrl())
  } catch {
    scheduleRetry()
    return
  }
  socket = ws
  if (remoteStatus.value !== 'failing') remoteStatus.value = 'connecting'
  ws.onopen = () => {
    retries = 0
    remoteStatus.value = 'connected'
    sendState()
    pingTimer = window.setInterval(() => send({ type: 'ping' }), PING_MS)
    positionTimer = window.setInterval(() => {
      if (usePlayer().playing) sendState()
    }, POSITION_MS)
  }
  ws.onmessage = onMessage
  ws.onclose = (event) => {
    if (socket !== ws) return // an older socket of this tab: another one is holding the connection
    window.clearInterval(pingTimer)
    window.clearInterval(positionTimer)
    pingTimer = positionTimer = 0
    socket = null
    // 4401: not signed in (the app's own 401 handling signs this page out). 4000: another
    // connection took this device id over. Either way, trying again would only repeat it.
    if ([4000, 4400, 4401, 4409].includes(event.code)) {
      wanted = false
      remoteStatus.value = 'off'
      return
    }
    remoteStatus.value = retries >= 2 ? 'failing' : 'connecting'
    scheduleRetry()
  }
}

/** Backs off while the server is away (a restart, a lost network), and keeps trying. */
function scheduleRetry(): void {
  if (!wanted || retryTimer) return
  const wait = Math.min(RETRY_MAX_MS, 1_000 * 2 ** Math.min(retries++, 5)) * (0.8 + Math.random() * 0.4)
  retryTimer = window.setTimeout(() => {
    retryTimer = 0
    open()
  }, wait)
}

/** The signed-in user changed (or logged in): connect this tab as a device. Called again for
 *  another account, the socket is opened anew so it carries the new session's cookie. */
export function startRemote(): void {
  stopRemote()
  wanted = true
  watchPlayer()
  window.addEventListener('online', retryNow)
  document.addEventListener('visibilitychange', retryNow)
  open()
}

export function stopRemote(): void {
  wanted = false
  remoteStatus.value = 'off'
  watching?.()
  watching = null
  window.removeEventListener('online', retryNow)
  document.removeEventListener('visibilitychange', retryNow)
  close()
}

function retryNow(): void {
  if (document.visibilityState === 'hidden') return
  if (!wanted || socket) return
  window.clearTimeout(retryTimer)
  retryTimer = 0
  retries = 0
  open()
}
