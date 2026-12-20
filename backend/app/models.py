from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    literal_column,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(100), default="")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # signed up and waiting for an admin to approve (can't log in meanwhile; api/auth.py signup)
    pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # last request (online, admin page)
    # off: plays leave no history or play count (listening privately)
    record_history: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # home screen rows in order, each shown or not: [{"key": "recent", "on": true}, ...]; NULL = default
    home_sections: Mapped[list | None] = mapped_column(JSON)
    # the app's settings (theme, language, player, sound...), so every device and address has the same;
    # the app keeps what it shows, the server just stores it (NULL: never sent yet)
    prefs: Mapped[dict | None] = mapped_column(JSON)
    # what they told the smart playlist wizard they like (smart.Taste); NULL: not asked yet
    taste: Mapped[dict | None] = mapped_column(JSON)
    # up to when they have seen what was added (api/news.py); NULL: not yet, the first look starts from then
    news_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserSession(Base):
    __tablename__ = "sessions"

    # sha256 of the random token stored in the cookie
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApiToken(Base):
    """A personal API token (Settings → connect): an assistant or a script calls the API as this
    person with it instead of a password. Only its sha256 is kept; what it may do is in scopes
    (security.token_allows): read, control (remote playback), write. Never admin, never delete."""

    __tablename__ = "api_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    prefix: Mapped[str] = mapped_column(String(16))  # its first letters, to tell tokens apart in the list
    scopes: Mapped[list] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ActivityLog(Base):
    """Sign-ins and admin changes, for the admin's log page (activity.py)."""

    __tablename__ = "activity_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    username: Mapped[str] = mapped_column(String(64), default="")  # kept when the account is deleted
    action: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(String(300), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")


class Artist(Base):
    __tablename__ = "artists"
    __table_args__ = (
        Index("ix_artists_name_trgm", "name", postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}),
        Index("ix_artists_search_text", "search_text", postgresql_using="gin", postgresql_ops={"search_text": "gin_trgm_ops"}),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(500), unique=True)
    # how lists sort it (artist_links.sort_keys): by its Korean name when it has one (머라이어 캐리 under
    # ㅁ), and by its own name; each starts with its script's place (한글, Latin, other, digits)
    sort_name: Mapped[str] = mapped_column(String(500), default="")
    sort_own: Mapped[str] = mapped_column(String(500), default="", server_default="")
    # where the photo came from: folder:<rel> (artist.jpg in the artist folder) | deezer:<id> | none
    # (an admin removed it: not looked up again); NULL = no photo yet
    image_path: Mapped[str | None] = mapped_column(String(500))
    image_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # in the URL: new photo, new URL
    image_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # last Deezer lookup
    # its other names, so a search in either finds it (머라이어 캐리 / Mariah Carey; artist_aliases.py):
    # [{"name", "source": musicbrainz | wikidata | bugs | manual, "hidden": bool}]; NULL = not looked up
    aliases: Mapped[list | None] = mapped_column(JSON)
    aliases_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # the same artist on Bugs (bugs_artists.py): its name there, shown instead of the tag's when the
    # admin says so (appconf artist_names), and what its page says: {"type", "kind" (solo | group),
    # "country", "debut", "genre", "members"/"groups": [{"bugs_id", "name"}]} (+ "candidates" while unsure)
    bugs_id: Mapped[int | None] = mapped_column(Integer, index=True)
    display_name: Mapped[str | None] = mapped_column(String(500))
    bugs_source: Mapped[str | None] = mapped_column(String(16))  # album | search | manual | none (not on Bugs) | unsure
    bugs_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    info: Mapped[dict | None] = mapped_column(JSON)
    search_text: Mapped[str] = mapped_column(Text, default="", server_default="")  # search_index.py


class Album(Base):
    __tablename__ = "albums"
    __table_args__ = (
        UniqueConstraint("kind", "album_artist_id", "title", postgresql_nulls_not_distinct=True),
        Index("ix_albums_title_trgm", "title", postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"}),
        Index("ix_albums_search_text", "search_text", postgresql_using="gin", postgresql_ops={"search_text": "gin_trgm_ops"}),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # album | unofficial | compilation | soundtrack | chart (chart albums only hold covers for chart tracks)
    kind: Mapped[str] = mapped_column(String(16), default="album", server_default="album")
    title: Mapped[str] = mapped_column(String(500))
    album_artist_id: Mapped[int | None] = mapped_column(ForeignKey("artists.id", ondelete="SET NULL"), index=True)
    year: Mapped[int | None] = mapped_column(Integer)
    # the full release date when a tag has one (YYYY-MM-DD): "on this day" on the home screen
    release_date: Mapped[date | None] = mapped_column(Date)
    # hires | lossless | NULL, from its songs (scanner.update_album_quality)
    quality: Mapped[str | None] = mapped_column(String(16))
    cover_path: Mapped[str | None] = mapped_column(String(500))
    # bumped whenever the cover is remade: it is part of the cover URL, so browsers can keep covers for good
    cover_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # what the cover was made from ("folder:<rel>" or "file:<rel>", relative to MUSIC_DIR) and its mtime then
    cover_source: Mapped[str | None] = mapped_column(Text)
    cover_mtime: Mapped[float | None] = mapped_column(Float)
    # the album's introduction: from an eztag report in its folder, or fetched from Bugs/Melon
    # (album_notes.py), or written by an admin; description_source says which ("eztag", "bugs:<id>", ...)
    description: Mapped[str | None] = mapped_column(Text)
    description_source: Mapped[str | None] = mapped_column(String(200))
    # how listeners rate it on the sites (album_notes.find_ratings), looked up after a scan:
    # {"melon": {"id", "score" (of 5), "count"}, "bugs": {"id", "likes"}} (Bugs has no stars); {} = found on neither
    site_ratings: Mapped[dict | None] = mapped_column(JSON)
    site_ratings_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bugs_artists_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # its songs' artists read off its Bugs page
    search_text: Mapped[str] = mapped_column(Text, default="", server_default="")  # title and artist (search_index.py)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Track(Base):
    __tablename__ = "tracks"
    __table_args__ = (
        Index("ix_tracks_search_text", "search_text", postgresql_using="gin", postgresql_ops={"search_text": "gin_trgm_ops"}),
        Index("ix_tracks_title_lower", func.lower(literal_column("title")), "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id", ondelete="SET NULL"), index=True)
    artist_id: Mapped[int | None] = mapped_column(ForeignKey("artists.id", ondelete="SET NULL"), index=True)
    artist_text: Mapped[str] = mapped_column(String(1000), default="")
    title: Mapped[str] = mapped_column(String(1000))
    track_no: Mapped[int | None] = mapped_column(Integer)
    disc_no: Mapped[int | None] = mapped_column(Integer)
    duration: Mapped[float | None] = mapped_column(Float)
    # relative to MUSIC_DIR, exactly as on disk (not normalized) so it can be opened
    file_path: Mapped[str] = mapped_column(Text, unique=True)
    file_size: Mapped[int] = mapped_column(BigInteger)
    file_mtime: Mapped[float] = mapped_column(Float)
    format: Mapped[str] = mapped_column(String(16))
    # title, artists and album as search matches them (search_index.py), with a trigram index
    search_text: Mapped[str] = mapped_column(Text, default="", server_default="")
    tag_json: Mapped[dict | None] = mapped_column(JSON)
    # album kind the tags say (scanner.tag_kind): compilation | unofficial | '' ; NULL = not worked out yet
    tag_kind: Mapped[str | None] = mapped_column(String(16))
    # from the file header; 0 = unknown, NULL = not read yet. bit_depth only for lossless files
    sample_rate: Mapped[int | None] = mapped_column(Integer)
    bit_depth: Mapped[int | None] = mapped_column(SmallInteger)
    bitrate: Mapped[int | None] = mapped_column(Integer)  # kbps
    # ReplayGain from the tags (dB, and the peak as a fraction of full scale); NULL when untagged
    rg_track_gain: Mapped[float | None] = mapped_column(Float)
    rg_track_peak: Mapped[float | None] = mapped_column(Float)
    rg_album_gain: Mapped[float | None] = mapped_column(Float)
    rg_album_peak: Mapped[float | None] = mapped_column(Float)
    # lyrics (synced or plain) in the tags (NULL = not looked at yet), and a Song.lrc next to the file
    lrc_tag: Mapped[bool | None] = mapped_column(Boolean)
    lrc_file: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    chart_id: Mapped[int | None] = mapped_column(ForeignKey("charts.id", ondelete="SET NULL"), index=True)
    chart_position: Mapped[int | None] = mapped_column(Integer)
    # set on a duplicate copy (e.g. the same song in an older chart week): lists show only the canonical one
    canonical_track_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracks.id", ondelete="SET NULL"), index=True
    )
    missing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    # the last scan could not read the file again (it plays as it was read before): shown in lists
    scan_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class TrackArtist(Base):
    """Every artist of a song, in order: the main ones, then the featured (artist_links.py: "윤슬 feat.
    Marlow" is 윤슬 and Marlow). Track.artist_id stays the first main one, for the lists."""

    __tablename__ = "track_artists"

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"), primary_key=True, index=True)
    position: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    role: Mapped[str] = mapped_column(String(8), default="main", server_default="main")  # main | feat


class LibraryFolder(Base):
    """Kind of a top-level folder of the library. Folders without a row are "album"."""

    __tablename__ = "library_folders"

    path: Mapped[str] = mapped_column(String(500), primary_key=True)  # folder name, NFC
    kind: Mapped[str] = mapped_column(String(16))  # compilation | chart | excluded
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Chart(Base):
    """One collection: a chart week under a "chart" top-level folder, or a theme
    (e.g. "카페에서 듣기 좋은 노래") under a "theme" one. Either is a folder with audio files."""

    __tablename__ = "charts"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), default="chart", server_default="chart")  # chart | theme
    folder_path: Mapped[str] = mapped_column(Text, unique=True)  # relative, as on disk
    # chart: where it comes from (멜론, 벅스); theme: its category folder (팝송), may be empty
    source: Mapped[str] = mapped_column(String(200), default="")
    title: Mapped[str] = mapped_column(String(500))  # folder name
    banner_file: Mapped[str | None] = mapped_column(Text)  # banner.jpg in the folder, relative to MUSIC_DIR
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FetchedLyrics(Base):
    """Lyrics looked up for a song without its own (lyrics_fetch.py). lrc NULL: none were found.
    Pinned: chosen by an admin (api/lyrics_admin.py; their file is DATA_DIR/lrc/<the song's path>.lrc,
    this a copy), shown ahead of the song's own (lrc NULL: none shown at all), never looked up again."""

    __tablename__ = "fetched_lyrics"

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    lrc: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String(32))  # alsong | bugs | lrclib
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class NameAlias(Base):
    """A merged duplicate (merge.py): songs tagged with `name` are filed under `target` instead,
    now and in later scans (the library is read-only, so the tags themselves stay as they are)."""

    __tablename__ = "name_aliases"

    kind: Mapped[str] = mapped_column(String(16), primary_key=True)  # artist | genre
    name: Mapped[str] = mapped_column(String(500), primary_key=True)
    target: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MergeNotSame(Base):
    """Two names an admin said are different artists (or genres): never suggested as duplicates
    (merge.py). By name, which outlives the ids a rescan may change; a < b."""

    __tablename__ = "merge_not_same"

    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    a: Mapped[str] = mapped_column(String(500), primary_key=True)
    b: Mapped[str] = mapped_column(String(500), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Genre(Base):
    """One genre. Those of genre_dict.GENRES are named in English (name) and Korean (name_ko), with a
    slug and their place (sort); a name no one knows is one as tagged, the rest empty."""

    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    name_ko: Mapped[str | None] = mapped_column(String(200))
    slug: Mapped[str | None] = mapped_column(String(40), unique=True)
    sort: Mapped[int | None] = mapped_column(SmallInteger)


class TrackGenre(Base):
    __tablename__ = "track_genres"

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    genre_id: Mapped[int] = mapped_column(
        ForeignKey("genres.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # the tag's order: 0 is shown first


class Playlist(Base):
    __tablename__ = "playlists"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    # manual: tracks put in by hand; smart: rules (see smart.py) worked out each time it is opened
    kind: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    rules: Mapped[dict | None] = mapped_column(JSON)
    # each person's default playlist (made for them, can't be deleted; one per person)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # shared: everyone sees and plays it (charts & themes page, home); its maker or an admin edits it
    is_shared: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", index=True)
    chart_id: Mapped[int | None] = mapped_column(ForeignKey("charts.id", ondelete="SET NULL"), index=True)  # made from it
    sort_order: Mapped[int | None] = mapped_column(Integer)  # its place in its owner's own order (none: first)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SmartSnapshot(Base):
    """A smart playlist's songs as worked out, kept until it is refreshed (rules.refresh: daily, weekly),
    so a random pick stays the same for that long. Not on the playlist row: its updated_at orders the list."""

    __tablename__ = "smart_snapshots"

    playlist_id: Mapped[int] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"), primary_key=True)
    track_ids: Mapped[list] = mapped_column(JSON)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlaylistMissing(Base):
    """An entry of an imported playlist file not found in the library (playlist_import.py): kept
    with the playlist and looked for again after each scan (or when asked); found, it is added
    at the end of the playlist and dropped from here."""

    __tablename__ = "playlist_missing"

    id: Mapped[int] = mapped_column(primary_key=True)
    playlist_id: Mapped[int] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)  # its place in the file
    path: Mapped[str] = mapped_column(Text)  # as the file wrote it
    label: Mapped[str] = mapped_column(Text, default="")  # artist - title from the file, if any
    duration: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlaylistTrack(Base):
    __tablename__ = "playlist_tracks"
    __table_args__ = (Index("ix_playlist_tracks_playlist_position", "playlist_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    playlist_id: Mapped[int] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"))
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Favorite(Base):
    __tablename__ = "favorites"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlayHistory(Base):
    __tablename__ = "play_history"
    __table_args__ = (Index("ix_play_history_user_played", "user_id", "played_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), index=True)
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RadioCustom(Base):
    """A station someone added by its address (Radio page): only they see it. radio.py plays it
    the same way as the listed ones."""

    __tablename__ = "radio_custom"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    url: Mapped[str] = mapped_column(Text)  # a stream (MP3/AAC/OGG, HLS .m3u8) or a playlist's first entry
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ScanIssue(Base):
    """A file or folder the last scan of its place could not read (admin → library). Replaced by the
    next scan of the whole library or of its top-level folder."""

    __tablename__ = "scan_issues"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(Text, unique=True)  # relative to MUSIC_DIR
    message: Mapped[str] = mapped_column(Text, default="", server_default="")
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ScanJob(Base):
    __tablename__ = "scan_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | done | failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scanned: Mapped[int] = mapped_column(Integer, default=0)
    added: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    missing: Mapped[int] = mapped_column(Integer, default=0)
    # found under a new path (a folder moved or renamed) and kept as the same songs
    moved: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    errors: Mapped[int] = mapped_column(Integer, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text)
    books_added: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    books_updated: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    books_missing: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    folder: Mapped[str | None] = mapped_column(Text)  # one top-level folder (NFC); NULL = the whole library
    mode: Mapped[str] = mapped_column(String(8), default="scan", server_default="scan")  # scan | rescan | reset


class Book(Base):
    """One audiobook: a folder of audio files under AUDIOBOOK_DIR (or a single file at its top)."""

    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True)
    # relative to AUDIOBOOK_DIR, NFC: the book's identity (also matches Audiobookshelf's relPath)
    folder_path: Mapped[str] = mapped_column(Text, unique=True)
    title: Mapped[str] = mapped_column(String(1000))
    subtitle: Mapped[str] = mapped_column(String(1000), default="")
    authors: Mapped[str] = mapped_column(String(1000), default="")
    narrators: Mapped[str] = mapped_column(String(1000), default="")
    series: Mapped[str] = mapped_column(String(500), default="")
    series_seq: Mapped[str] = mapped_column(String(32), default="")
    genres: Mapped[list] = mapped_column(JSON, default=list)
    published_year: Mapped[int | None] = mapped_column(Integer)
    publisher: Mapped[str] = mapped_column(String(500), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    isbn: Mapped[str] = mapped_column(String(32), default="")
    asin: Mapped[str] = mapped_column(String(32), default="")
    language: Mapped[str] = mapped_column(String(64), default="")
    # from Audiobookshelf: its tags, the full release date, the other series it is in
    # ([{"name", "seq"}]), and whether it is explicit or abridged
    tags: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    published_date: Mapped[str] = mapped_column(String(32), default="", server_default="")
    more_series: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    explicit: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    abridged: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    duration: Mapped[float] = mapped_column(Float, default=0)
    # [{"start", "end", "title"}], seconds on the whole-book timeline
    chapters: Mapped[list] = mapped_column(JSON, default=list)
    # [{"path" (relative, as on disk), "size", "mtime", "duration", "offset"}] in play order
    files: Mapped[list] = mapped_column(JSON, default=list)
    cover_sig: Mapped[str] = mapped_column(String(1000), default="")  # folder image it came from
    has_cover: Mapped[bool] = mapped_column(Boolean, default=False)
    cover_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # field names set by an import or by hand; a rescan never overwrites them from tags
    locked: Mapped[list] = mapped_column(JSON, default=list)
    abs_id: Mapped[str | None] = mapped_column(String(64))
    missing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class BookProgress(Base):
    __tablename__ = "book_progress"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), primary_key=True, index=True)
    position: Mapped[float] = mapped_column(Float, default=0)  # seconds on the whole-book timeline
    finished: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # first listened
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # when it was last listened to the end
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Banner(Base):
    """An AI-made banner image, kept by folder (or chart source) rather than by chart row:
    chart rows go away when their files do, and the banner should be there when they return."""

    __tablename__ = "banners"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(Text, unique=True)  # "folder:<folder_path>" | "source:<chart source>"
    prompt: Mapped[str] = mapped_column(Text, default="")
    provider: Mapped[str] = mapped_column(String(32), default="")
    model: Mapped[str] = mapped_column(String(100), default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class LibraryState(Base):
    """One row. version goes up whenever what the library lists show changes (scan, folder kinds,
    banners); cached responses and ETags are keyed on it."""

    __tablename__ = "library_state"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger, default=1, server_default="1")
    # how the search index was built (search_index.SEARCH_VERSION); a different one is rebuilt
    search_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # how songs were linked to their artists (artist_links.LINKS_VERSION); a different one is redone
    links_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TrackRating(Base):
    """A user's 1-5 stars for a song."""

    __tablename__ = "track_ratings"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 10", name="ck_track_ratings_rating"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True, index=True)
    rating: Mapped[int] = mapped_column(SmallInteger)  # half stars: 1-10 (the API speaks stars, 0.5-5)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AlbumRating(Base):
    """A user's 1-5 stars for an album (its own, not the average of its songs)."""

    __tablename__ = "album_ratings"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 10", name="ck_album_ratings_rating"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), primary_key=True, index=True)
    rating: Mapped[int] = mapped_column(SmallInteger)  # half stars: 1-10 (the API speaks stars, 0.5-5)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AlbumFavorite(Base):
    """A liked album (liked songs are Favorite)."""

    __tablename__ = "album_favorites"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlayCount(Base):
    """How often a user played a song, kept for good (play_history keeps only the latest plays)."""

    __tablename__ = "play_counts"
    __table_args__ = (
        Index("ix_play_counts_user_plays", "user_id", "plays"),
        Index("ix_play_counts_user_last", "user_id", "last_played_at"),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True, index=True)
    plays: Mapped[int] = mapped_column(Integer, default=0)
    last_played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Video(Base):
    """A music video: a YouTube video added to an album or a song, or a video file on the NAS
    (library/video, file_path relative to it; a song or album is optional). Shared by everyone."""

    __tablename__ = "videos"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(youtube_id, file_path) = 1 AND num_nonnulls(album_id, track_id) <= 1",
            name="ck_videos_source",
        ),
        UniqueConstraint("album_id", "youtube_id"),
        UniqueConstraint("track_id", "youtube_id"),
        UniqueConstraint("file_path"),
        Index("ux_videos_youtube_alone", "youtube_id", unique=True,
              postgresql_where=text("youtube_id IS NOT NULL AND album_id IS NULL AND track_id IS NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), index=True)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), index=True)
    youtube_id: Mapped[str | None] = mapped_column(String(16))
    file_path: Mapped[str | None] = mapped_column(String(1000))
    duration: Mapped[int | None] = mapped_column(Integer)  # seconds; NAS files (video_thumbs.py)
    kind: Mapped[str] = mapped_column(String(16))  # a video_kinds key: mv | concert | tv | fan | cover | other | k<n>
    title: Mapped[str] = mapped_column(String(500))
    channel: Mapped[str] = mapped_column(String(200), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class VideoKind(Base):
    """The kinds music videos are sorted by (the Music videos page): the six built in, and any an
    admin adds. A video holds its kind's key, which never changes; renaming changes only the name."""

    __tablename__ = "video_kinds"

    key: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(50))  # None: a built-in kind's own name, translated
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class VideoFavorite(Base):
    """A video someone liked (their own, like song favorites)."""

    __tablename__ = "video_favorites"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VideoPlaylist(Base):
    """A person's playlist of music videos (YouTube and NAS files), played one after another or shuffled."""

    __tablename__ = "video_playlists"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # as Playlist.is_default
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class VideoPlaylistItem(Base):
    __tablename__ = "video_playlist_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    playlist_id: Mapped[int] = mapped_column(ForeignKey("video_playlists.id", ondelete="CASCADE"), index=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())



class ExtractJob(Base):
    """Audio taken out of a music video (extract.py): YouTube through yt-dlp or a NAS file through
    ffmpeg, made an m4a or mp3 with tags and a cover in the extraction folder, then scanned."""

    __tablename__ = "extract_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int | None] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    format: Mapped[str] = mapped_column(String(8), default="m4a", server_default="m4a")  # m4a | mp3
    # pending | running | done | failed; step while running: download | convert | tags | scan
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    step: Mapped[str] = mapped_column(String(16), default="", server_default="")
    progress: Mapped[float] = mapped_column(Float, default=0, server_default="0")  # 0..1 of the download
    error: Mapped[str | None] = mapped_column(String(200))  # a code for the frontend
    title: Mapped[str] = mapped_column(String(500), default="", server_default="")  # the video's, at the time
    found: Mapped[dict | None] = mapped_column(JSON)  # the tags written and where they came from
    # the album to go into instead of one of its own: {"album_id", "cover": keep | new, "title": a new name or None}
    target: Mapped[dict | None] = mapped_column(JSON)
    file_path: Mapped[str | None] = mapped_column(Text)  # relative to MUSIC_DIR
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
