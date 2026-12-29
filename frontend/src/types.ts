export interface Track {
  id: number
  title: string
  artist: string
  artist_id: number | null
  artists?: { id: number; name: string; role: 'main' | 'feat' }[] // every artist of it (feat. too), each its own page
  album: string
  album_id: number | null
  album_kind?: AlbumKind
  has_cover: boolean
  cover_v?: number // the album's cover version: part of the cover URL (missing in queues saved by 0.5)
  track_no: number | null
  disc_no: number | null
  duration: number | null
  format: string
  sample_rate?: number // Hz; 0 = unknown
  bit_depth?: number // lossless files only; 0 = lossy or unknown
  bitrate?: number // kbps
  popular?: boolean // in an album: one of its most played songs (everyone's plays)
  rg?: [number | null, number | null, number | null, number | null] | null // ReplayGain: track gain, peak, album gain, peak
  is_favorite: boolean
  rating?: number | null // this user's stars (0.5-5, in halves)
  year?: number | null // the album's year
  has_video?: boolean
  has_lyrics?: boolean // lyrics (synced or plain): its own (tags, .lrc next to it) or fetched for it
  missing: boolean
  scan_error?: string | null // the last scan could not read the file again (it plays as read before)
  damaged?: boolean // an MP3 only ffmpeg could read: played converted (server transcode)
  chart_position?: number | null // only in chart lists
  chart_disc?: number | null // only in chart lists: its CD1 / CD2 folder
}

export type AlbumKind = 'album' | 'unofficial' | 'compilation' | 'soundtrack' | 'chart' | 'extracted'

export interface Album {
  id: number
  title: string
  artist: string
  artist_id: number | null
  kind: AlbumKind
  year: number | null
  release_date?: string | null // YYYY-MM-DD when a tag has the whole date
  quality?: 'hires' | 'lossless' | null
  format?: string | null // every song's file format (mp3, flac, m4a...), or null when they differ
  has_cover: boolean
  cover_v: number
  track_count: number
  created_at?: string // added (the NEW badge)
  songs_added_at?: string | null // its first song arrived (earlier than the album: its tags changed — UPDATED)
}

export interface AlbumDetail extends Album {
  tracks: Track[]
  rating: number | null // this user's stars for the album itself
  track_rating_avg: number | null // average of this user's stars for its songs
  is_favorite: boolean
  video_count: number
  description: string | null // its introduction (eztag album card, Bugs/Melon, or written by an admin)
  description_source: string | null // eztag | bugs:<id> | melon:<id> | manual
  // how listeners rate it on the sites, looked up after a scan (Bugs has likes, no stars)
  site_ratings: { melon?: { id: string; score: number; count: number }; bugs?: { id: string; likes: number } } | null
  folders: string[] // where its songs are in the library (its CD1 / CD2 folders count as one)
}

export interface Artist {
  id: number
  name: string
  album_count: number
  track_count: number
  image_v: number // 0 = no photo
  aliases?: string[] // its other names: a search may have found it by one
}

export interface AliasEntry {
  name: string
  source: 'musicbrainz' | 'wikidata' | 'bugs' | 'manual' | 'merged'
  hidden: boolean
}

export interface BugsRef {
  bugs_id: number
  name: string
  id?: number | null // ours, when the library has it
}

export interface BugsCandidate {
  bugs_id: number
  name: string
  type: string // 솔로 (여성), 그룹 (남성)...
}

/** The artist on Bugs (bugs_artists.py) and what its page says. */
export interface BugsInfo {
  id?: number | null
  name?: string | null // its name on Bugs (once its page was read)
  source?: 'album' | 'search' | 'manual' | 'none' | 'unsure' | null
  url?: string | null
  type?: string
  kind?: 'solo' | 'group'
  country?: string
  debut?: string
  genre?: string
  members?: BugsRef[]
  groups?: BugsRef[]
  candidates?: BugsCandidate[]
}

export interface ArtistDetail {
  id: number
  name: string
  tag_name?: string // as its songs are tagged (name: Bugs' when linked and shown)
  bugs?: BugsInfo | null
  image_v: number
  image_credit: { wiki: string; title: string; url: string } | null // a Wikipedia photo's article
  image_removed: boolean // an admin removed the photo: lookups leave it alone
  aliases?: string[] // its other names (머라이어 캐리 for Mariah Carey)
  alias_entries?: AliasEntry[] // with where each came from, and the hidden ones (admin)
  albums: Album[]
  tracks: Track[]
  featured?: Track[] // songs it is in without being their main artist (feat., duets)
}

export interface ArtistImageCandidate {
  source: 'melon' | 'bugs' | 'apple' | 'ko' | 'en' // a music site, or Wikipedia in that language
  title: string
  description: string
  image: string
  url: string
}

export type CollectionKind = 'chart' | 'theme'

/** Where the banner image comes from; null on a collection means the page draws one from covers. */
export interface CollectionBanner {
  url: string
  kind: 'ai' | 'folder'
  scope: 'collection' | 'source'
  id: number | null
}

/** A chart week or a theme. source: the chart's source (멜론), or the theme's category (may be empty). */
export interface Chart {
  id: number
  kind: CollectionKind
  title: string
  source: string
  group: string // the category (or source) it is listed under
  track_count: number
  cover_albums: { id: number; v: number }[] // best ranked first, for the cover and the auto banner
  banner: CollectionBanner | null
  created_at: string
}

export interface ChartDetail extends Chart {
  folder: string // where it is in the library
  tracks: Track[]
  shared_playlist_id: number | null // the shared playlist made from it (the newest)
}

export interface CollectionsHome {
  hero: Chart[]
  sources: { source: string; total: number; items: Chart[] }[]
  picks: Chart[]
  categories: { category: string; total: number; items: Chart[] }[]
  recent: Chart[]
  counts: { charts: number; themes: number }
}

export type FolderKind = 'album' | 'compilation' | 'chart' | 'theme' | 'excluded' | 'extracted'

export interface LibraryFolder {
  path: string
  kind: FolderKind
  suggested: FolderKind | null
  track_count: number
  audiobooks: boolean // the library/audiobook folder: never scanned as music
}

export interface Lyrics {
  synced: [number, string][] | null // [seconds, line], sorted
  plain: string | null
}

export interface BookProgress {
  position: number // seconds on the whole-book timeline
  finished: boolean
  updated_at: string
  started_at?: string | null
  finished_at?: string | null // when it was last listened to the end
}

export interface Book {
  id: number
  title: string
  subtitle: string
  authors: string
  narrators: string
  series: string
  series_seq: string
  published_year: number | null
  duration: number
  has_cover: boolean
  cover_v?: number
  chapter_count: number
  created_at: string
  progress: BookProgress | null
}

export interface Chapter {
  start: number
  end: number
  title: string
}

export interface BookDetail extends Book {
  description: string
  genres: string[]
  publisher: string
  language: string
  isbn: string
  asin: string
  tags: string[]
  published_date: string // as Audiobookshelf has it ("2008-03-01"), else ""
  more_series: { name: string; seq: string }[]
  explicit: boolean
  abridged: boolean
  chapters: Chapter[]
  files: { duration: number; offset: number }[] // play order; offset = start on the book timeline
}

export interface Genre {
  id: number
  name: string
  track_count: number
  covers?: { id: number; v: number }[] // its biggest albums, for the genre tiles
}

export interface Folder {
  name: string
  path: string // from the library root, '/'-separated
  track_count: number // songs in it and below
  cover: { id: number; v: number } | null
}

export interface FolderListing {
  path: string
  folders: Folder[]
  tracks: Track[] // directly in the folder, by file name
}

export interface Playlist {
  id: number
  name: string
  kind: 'manual' | 'smart'
  is_default?: boolean // each person's own default list: always there, first, can't be deleted
  is_shared?: boolean // everyone sees and plays it (charts & themes page, home)
  chart_id?: number | null // the chart or theme it was made from
  owner?: string // who made it (the shared list)
  can_edit?: boolean // (the shared lists) I may change it: its maker, or an admin
  sort_order?: number | null // its place in my own order
  rules: SmartRules | null
  track_count: number | null // null for a smart playlist until it is opened
  cover?: { id: number; v: number } | null // its first song's album cover (the list's card)
  created_at: string
  updated_at: string
}

export interface PlaylistDetail extends Playlist {
  entries: { entry_id: number | null; track: Track }[] // no entry_id in a smart playlist
  can_edit: boolean // its maker (or, a shared one, an admin); others only listen
  missing?: { id: number; path: string; label: string }[] // an imported file's songs not found (yet)
  made_at?: string | null // a smart playlist kept for a day or a week: when its songs were picked
}

export type RuleField = 'genre' | 'artist' | 'year' | 'rating' | 'favorite' | 'plays' | 'last_played' | 'added' | 'folder' | 'duration'
export interface SmartRule {
  field: RuleField
  op: string
  value: string | number | boolean | number[] | null
}
export interface SmartRules {
  match: 'all' | 'any'
  rules: SmartRule[]
  sort: 'random' | 'plays' | 'recent' | 'title' | 'rating' | 'last_played'
  limit: number
  // made with the wizard (smart.py): the owner's taste is part of it, familiar/new share, a time
  // limit (minutes), songs per artist, songs like a seed song, kept for a day or a week
  profile?: boolean
  mix?: 'any' | 'familiar' | 'balanced' | 'new'
  minutes?: number | null
  per_artist?: number | null
  seed?: number | null
  refresh?: 'open' | 'daily' | 'weekly'
}

// what a user told the wizard they like (users.taste)
export interface Taste {
  genres: string[]
  artists: number[]
  decades: number[]
  exclude_genres: string[]
  exclude_artists: number[]
  exclude_tracks: number[]
  skip_charts: boolean
  skip_recent_days: number
  max_minutes: number | null
}
export interface TasteOut {
  taste: Taste | null
  artists: { id: number; name: string }[] // names of the artists it keeps by id
  tracks: { id: number; title: string; artist: string | null }[] // the songs left out
}

export interface Mix {
  key: string
  track_count: number
  cover_albums: { id: number; v: number }[]
}

// a video_kinds key (videoKinds.ts): mv, concert, tv, fan, cover, other, or one an admin added
export type VideoKind = string
export interface Video {
  id: number
  source: 'youtube' | 'file' // a file: in library/video on the NAS
  youtube_id: string | null
  file_path: string | null
  duration?: number | null // seconds, NAS files
  thumb_v?: number | null // NAS files: when the thumbnail was made (0: not yet), in its address
  kind: VideoKind
  title: string
  channel: string
  album_id: number | null
  track_id: number | null
  can_edit: boolean
}
/** A video on the Music videos page, with the song or album it was added to. */
export interface VideoListItem extends Video {
  created_at: string
  target: { type: 'track' | 'album'; title: string; artist: string; album_id: number | null; has_cover: boolean; cover_v: number } | null
  is_favorite?: boolean // this person liked it
}
/** A person's video playlist (and, opened, its videos). */
export interface VideoPlaylist {
  id: number
  name: string
  count: number
  thumb: string | null // the first YouTube video's id, for a picture
  is_default?: boolean // as Playlist.is_default
  entries?: { entry_id: number; video: VideoListItem }[]
}
/** A video file in library/video (the NAS), registered or not. */
export interface VideoFile {
  path: string
  size: number
  video_id: number | null
  linked?: string // just registered: the song it was linked to ("title · artist")
}
export interface VideoResult {
  youtube_id: string
  title: string
  channel: string
  published_at: string | null
  duration: number | null
  added: boolean
}

export interface User {
  id: number
  username: string
  display_name: string
  is_admin: boolean
  is_active: boolean
  record_history: boolean // off: plays leave no history or play count
  home_sections: { key: string; on: boolean }[] | null // home rows in order; null = the default
  prefs?: Record<string, unknown> | null // the app's settings kept with the account (prefsSync.ts)
  pending?: boolean // signed up, waiting for an admin to approve
  created_at?: string | null
  last_login_at?: string | null
  last_seen_at?: string | null // admin list: the last request
  online?: boolean // admin list: seen in the last few minutes
}

export interface ActivityEntry {
  id: number
  at: string
  user_id: number | null
  username: string
  action: string // login | logout | setup | signup | password_changed | login_failed | login_locked | admin
  detail: string
  ip: string
}

export interface ScanJob {
  id: number
  status: 'running' | 'done' | 'failed' | 'cancelled'
  started_at: string
  finished_at: string | null
  scanned: number
  added: number
  updated: number
  missing: number
  moved: number
  errors: number
  error_summary: string | null
  books_added: number
  books_updated: number
  books_missing: number
  folder: string | null // one top-level folder; null = the whole library
  mode: 'scan' | 'rescan' | 'reset'
}

export interface Page<T> {
  items: T[]
  total: number
}

/** How a list page shows its items: list (목록형), cover (커버형: big artwork), grid (격자형: small artwork). */
export type ViewMode = 'list' | 'cover' | 'grid'

/** A live radio station (backend radio.py; the list comes from radio.bsod.kr). */
export interface RadioStation {
  id: string
  name: string
  stn: string // broadcaster: kbs, mbc, sbs, cbs, ...
  regions: string[] // seoul, busan, ...
  logo: string | null // /radio-logos/<logo>.png (from Wikipedia/Commons); none: the badge
  custom?: boolean // added by this person by its address (region "custom")
  same_as?: string // one's own station that is a listed one again (its radio.bsod.kr address)
  freq?: Record<string, string> // on air, by region: "FM 89.1", "AM 972" (none: internet only, the tuner's NET band)
  url?: string
}
