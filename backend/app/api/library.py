import mimetypes
import os
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import Select, and_, case, exists, func, literal_column, or_, select, text
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session, aliased

from .. import album_notes, appconf, artist_aliases, artist_images, artist_links, bugs_artists, lyrics_fetch, search_index, spectrum, transcode
from ..cache import cached, image_response, library_version, shared_json
from ..db import get_db
from ..library_paths import chosen_lrc, library_path
from ..lyrics import parse, read_lyrics, read_text
from ..models import (
    Album, AlbumFavorite, AlbumRating, Artist, Favorite, FetchedLyrics, Genre, PlayCount, Track, TrackArtist, TrackGenre,
    TrackRating, User, Video,
)
from ..scanner import COVER_SIZES, DAMAGED, DISC_DIR, LOSSLESS_EXTS, bump_library, cover_file
from ..security import admin_user, api_error, current_user

router = APIRouter()

AUDIO_TYPES = {
    "mp3": "audio/mpeg",
    "flac": "audio/flac",
    "m4a": "audio/mp4",
    "m4b": "audio/mp4",
    "mp4": "audio/mp4",
    "aac": "audio/aac",
    "ogg": "audio/ogg",
    "oga": "audio/ogg",
    "opus": "audio/ogg",
    "wav": "audio/wav",
    "wma": "audio/x-ms-wma",
    "ape": "audio/x-ape",
    "aif": "audio/aiff",
    "aiff": "audio/aiff",
}

AlbumArtist = aliased(Artist)


def like(q: str) -> str:
    q = unicodedata.normalize("NFC", q)  # stored text is NFC (see scanner)
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def track_query(user_id: int) -> Select:
    """Tracks joined with album/artist names and the user's favorite flag."""
    # correlate only to Track: the favorites list joins Favorite itself, which would otherwise
    # be swallowed by auto-correlation and leave the subquery without a FROM
    fav = exists().where(Favorite.user_id == user_id, Favorite.track_id == Track.id).correlate(Track)
    rating = (
        select(TrackRating.rating)
        .where(TrackRating.user_id == user_id, TrackRating.track_id == Track.id)
        .correlate(Track)
        .scalar_subquery()
    )
    video = exists().where(Video.track_id == Track.id).correlate(Track)
    # lyrics: its own (tags, .lrc next to it; scanner) or fetched for it (lyrics_fetch), synced or plain
    fetched = exists().where(FetchedLyrics.track_id == Track.id, FetchedLyrics.lrc.is_not(None)).correlate(Track)
    hidden = exists().where(FetchedLyrics.track_id == Track.id, FetchedLyrics.pinned, FetchedLyrics.lrc.is_(None)).correlate(Track)  # an admin's "none"
    lrc = and_(or_(Track.lrc_tag.is_(True), Track.lrc_file, fetched), ~hidden)
    # every artist of the song (artist_links), each its own link: [{"id", "name", "role"}]
    artists = (
        select(func.json_agg(aggregate_order_by(
            func.json_build_object("id", Artist.id, "name", shown_name(), "role", TrackArtist.role), TrackArtist.position,
        )))
        .select_from(TrackArtist).join(Artist, Artist.id == TrackArtist.artist_id)
        .where(TrackArtist.track_id == Track.id)
        .correlate(Track)
        .scalar_subquery()
    )
    return (
        select(
            Track, Album.title, Album.cover_path, Album.kind, fav.label("is_favorite"), Album.cover_version,
            rating.label("rating"), video.label("has_video"), Album.year, lrc.label("has_lyrics"), artists.label("artists"),
        )
        .outerjoin(Album, Album.id == Track.album_id)
    )


def artists_text(artists: list[dict]) -> str:
    main = [a["name"] for a in artists if a.get("role") != "feat"]
    feat = [a["name"] for a in artists if a.get("role") == "feat"]
    return ", ".join(main) + (f" (feat. {', '.join(feat)})" if feat else "")


def track_out(row) -> dict:
    track, album_title, cover_path, album_kind, is_favorite, cover_version, rating, has_video, album_year, has_lyrics, artists = row
    return {
        "id": track.id,
        "title": track.title,
        # with Bugs names on, the song's linked artists in them ("A, B (feat. C)"); else as tagged
        "artist": artists_text(artists) if artists and bugs_names() else track.artist_text,
        "tag_artist": track.artist_text,
        "artist_id": track.artist_id,
        "artists": artists or [],
        "album": album_title or "",
        "album_id": track.album_id,
        "album_kind": album_kind or "album",
        "has_cover": bool(cover_path),
        "cover_v": cover_version if cover_path else 0,
        "year": album_year,
        "track_no": track.track_no,
        "disc_no": track.disc_no,
        "duration": track.duration,
        "format": track.format,
        # 0 when unknown; bit_depth only for lossless files
        "sample_rate": track.sample_rate or 0,
        "bit_depth": track.bit_depth or 0,
        "bitrate": track.bitrate or 0,
        # ReplayGain (dB / peak), None when untagged: the player levels the volume with these
        "rg": [track.rg_track_gain, track.rg_track_peak, track.rg_album_gain, track.rg_album_peak]
        if track.rg_track_gain is not None or track.rg_album_gain is not None else None,
        "is_favorite": bool(is_favorite),
        "rating": rating / 2 if rating else None,  # this user's stars (0.5-5), None when not rated
        "has_video": bool(has_video),
        "has_lyrics": bool(has_lyrics),
        "missing": track.missing_at is not None,
        "scan_error": track.scan_error,  # the last scan could not read the file again
        # an MP3 only ffmpeg could read (scanner._read_damaged): the player asks for it converted
        "damaged": DAMAGED in (track.tag_json or {}),
    }


def present_tracks():
    return Track.missing_at.is_(None)


def listed_tracks():
    """Present tracks minus duplicate copies (an older chart week of the same song)."""
    return and_(Track.missing_at.is_(None), Track.canonical_track_id.is_(None))


def not_chart():
    return Album.kind != "chart"


def relevance(q: str) -> list:
    """Search results best first: the title is the query, starts with it, has it; then the artist."""
    words = search_index.norm(q)
    if not words:
        return [func.lower(Track.title)]
    title, artist = func.lower(Track.title), func.lower(Track.artist_text)
    pattern = like(words)
    rank = case(
        (title == words, 0),
        (title.like(pattern[1:]), 1),
        (title.like(pattern), 2),
        (artist.like(pattern), 3),
        else_=4,
    )
    return [rank, title]


@router.get("/tracks")
def list_tracks(
    q: str = "",
    genre_id: int | None = None,
    album_id: int | None = None,
    artist_id: int | None = None,
    kind: str | None = Query(None, pattern="^extracted$"),  # songs of that album kind (the library's covers page)
    sort: str = Query("title", pattern="^(title|artist|album|recent|relevance)$"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    conds = [listed_tracks()]
    if q.strip():
        # every word of it in the song's search index (search_index.py: one trigram-indexed column)
        conds.extend(search_index.matches(Track.search_text, q, Track.artist_id, db))
    if genre_id:
        conds.append(exists().where(TrackGenre.track_id == Track.id, TrackGenre.genre_id == genre_id))
    if album_id:
        conds.append(Track.album_id == album_id)
    if artist_id:
        conds.append(Track.artist_id == artist_id)
        conds.append(Track.chart_id.is_(None))
    if kind:
        conds.append(Track.album_id.in_(select(Album.id).where(Album.kind == kind)))

    order = {
        "title": [func.lower(Track.title)],
        "artist": [func.lower(Track.artist_text), Album.title, Track.disc_no, Track.track_no],
        "album": [Album.title, Track.disc_no, Track.track_no],
        "recent": [Track.created_at.desc(), Track.id.desc()],
        "relevance": relevance(q),
    }[sort]

    # the rows carry this user's favorites; only the count is the same for everyone
    _, total = cached(
        db,
        f"tracks-total:{q.strip()}:{genre_id}:{album_id}:{artist_id}:{kind}",
        lambda: db.scalar(select(func.count()).select_from(Track).where(*conds)),
    )
    rows = db.execute(track_query(user.id).where(*conds).order_by(*order, Track.id).limit(limit).offset(offset))
    return {"items": [track_out(r) for r in rows], "total": total}


FOLDER_TRACKS_MAX = 3000


@router.get("/folders")
def list_folder(
    path: str = Query("", max_length=2000),
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """One folder of the music library as scanned (from the database, not the disk): its
    subfolders with their song counts and a cover, and the songs directly in it, by file name."""
    path = unicodedata.normalize("NFC", path).strip("/")
    prefix = f"{path}/" if path else ""

    def build():
        # paths are stored as found on disk, which may be NFD (copied from a Mac): compare in NFC,
        # normalizing only the paths that need it (a third of the time on 100k songs)
        is_nfc = Track.file_path.op("IS", is_comparison=True)(literal_column("NFC NORMALIZED"))
        norm = case((is_nfc, Track.file_path), else_=func.normalize(Track.file_path, text("NFC")))
        rest = func.substr(norm, len(prefix) + 1)
        under = [present_tracks()] + ([func.left(norm, len(prefix)) == prefix] if prefix else [])
        name = func.split_part(rest, "/", 1)
        rows = db.execute(
            select(name, func.count(), func.min(Track.album_id).filter(Album.cover_path.is_not(None)))
            .outerjoin(Album, Album.id == Track.album_id)
            .where(*under, func.strpos(rest, "/") > 0)
            .group_by(name)
        ).all()
        versions = dict(db.execute(select(Album.id, Album.cover_version).where(Album.id.in_([r[2] for r in rows if r[2]]))).all())
        folders = [
            {"name": n, "path": prefix + n, "track_count": c, "cover": {"id": a, "v": versions.get(a, 0)} if a else None}
            for n, c, a in rows
        ]
        folders.sort(key=lambda f: f["name"].casefold())
        ids = db.scalars(
            select(Track.id).where(*under, func.strpos(rest, "/") == 0).order_by(norm).limit(FOLDER_TRACKS_MAX)
        ).all()
        return {"folders": folders, "track_ids": ids}

    _, listing = cached(db, f"folder:{path}", build)
    ids = listing["track_ids"]
    rows = {r[0].id: track_out(r) for r in db.execute(track_query(user.id).where(Track.id.in_(ids)))} if ids else {}
    return {"path": path, "folders": listing["folders"], "tracks": [rows[i] for i in ids if i in rows]}


def bugs_names() -> bool:
    """Artists shown by their Bugs name (bugs_artists.py) rather than the tag's (admin setting)."""
    return appconf.get("artist_names") != "tag"


def shown_name(model=Artist):
    """The artist's name as the app shows it."""
    return func.coalesce(model.display_name, model.name) if bugs_names() else model.name


def album_list_query(conds) -> Select:
    count = func.count(Track.id)
    artist = shown_name(AlbumArtist)
    return (
        # its songs' format: the same for all (shown on the album when it is not lossless), or none
        # and when its first song arrived: an album made later from songs already here had its tags changed
        select(Album, artist, count.label("track_count"), func.min(Track.format), func.max(Track.format), func.min(Track.created_at))
        .join(Track, and_(Track.album_id == Album.id, present_tracks()))
        .outerjoin(AlbumArtist, AlbumArtist.id == Album.album_artist_id)
        .where(*conds)
        .group_by(Album.id, artist)
    )


def album_out(row) -> dict:
    album, artist_name, track_count, fmt_lo, fmt_hi, songs_added = row
    return {
        "id": album.id,
        "title": album.title,
        "artist": artist_name or "",
        "artist_id": album.album_artist_id,
        "kind": album.kind,
        "year": album.year,
        "release_date": album.release_date,
        "quality": album.quality,  # hires | lossless | None
        "format": fmt_lo if fmt_lo == fmt_hi else None,  # mp3, flac, m4a...: every song's, or none when mixed
        "has_cover": bool(album.cover_path),
        "cover_v": album.cover_version if album.cover_path else 0,
        "track_count": track_count,
        "created_at": album.created_at,  # (the NEW badge)
        "songs_added_at": songs_added,  # its songs came before the album: UPDATED, not NEW
    }


@router.get("/albums")
def list_albums(
    request: Request,
    q: str = "",
    artist_id: int | None = None,
    kind: str | None = Query(None, pattern="^(album|unofficial|compilation|soundtrack|extracted)$"),
    sort: str = Query("recent", pattern="^(recent|title|artist|year|rating)$"),
    limit: int = Query(60, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    conds = [not_chart()]
    if kind:
        conds.append(Album.kind == kind)
    if q.strip():
        conds.extend(search_index.matches(Album.search_text, q, Album.album_artist_id, db))  # its title and artist (and its artist's other names)
    if artist_id:
        conds.append(Album.album_artist_id == artist_id)
    order = {
        "recent": [Album.created_at.desc()],
        "title": [func.lower(Album.title)],
        "artist": [func.lower(shown_name(AlbumArtist)), Album.year],
        "year": [Album.year.desc().nulls_last()],
        "rating": [AlbumRating.rating.desc()],
    }[sort]

    if sort == "rating":  # my rated albums, best first: per user, so never from the shared cache
        base = album_list_query(conds).join(
            AlbumRating, and_(AlbumRating.album_id == Album.id, AlbumRating.user_id == user.id)
        ).group_by(AlbumRating.rating)
        total = db.scalar(select(func.count()).select_from(base.subquery()))
        rows = db.execute(base.order_by(*order, Album.id).limit(limit).offset(offset))
        return {"items": [album_out(r) for r in rows], "total": total}

    def build():
        base = album_list_query(conds)
        total = db.scalar(select(func.count()).select_from(base.subquery()))
        rows = db.execute(base.order_by(*order, Album.id).limit(limit).offset(offset))
        return {"items": [album_out(r) for r in rows], "total": total}

    return shared_json(request, db, f"albums:{q.strip()}:{artist_id}:{kind}:{sort}:{limit}:{offset}", build)


def mark_popular(db: Session, tracks: list[dict]) -> None:
    """Sets "popular" on an album's most played songs, counting everyone's plays: the top fifth
    (one to three songs), and only songs played at least three times."""
    plays = dict(db.execute(
        select(PlayCount.track_id, func.sum(PlayCount.plays))
        .where(PlayCount.track_id.in_([t["id"] for t in tracks]))
        .group_by(PlayCount.track_id)
    ).all()) if tracks else {}
    ranked = sorted((n, i) for i, n in plays.items() if n >= 3)[::-1]
    top = {i for _, i in ranked[: min(3, max(1, len(tracks) // 5))]}
    for t in tracks:
        t["popular"] = t["id"] in top


@router.get("/albums/on-this-day")
def on_this_day(
    request: Request,
    day: str = Query(..., pattern=r"^\d{2}-\d{2}$"),  # MM-DD in the viewer's own time zone
    _: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """Albums released on this day in an earlier year, most recent first ("on this day")."""
    month, dom = (int(x) for x in day.split("-"))

    def build():
        rows = db.execute(
            album_list_query([
                not_chart(),
                func.extract("month", Album.release_date) == month,
                func.extract("day", Album.release_date) == dom,
                func.extract("year", Album.release_date) < func.extract("year", func.current_date()),
            ]).order_by(Album.release_date.desc()).limit(10)
        )
        return {"items": [album_out(r) for r in rows]}

    return shared_json(request, db, f"on-this-day:{day}", build)


@router.get("/albums/{album_id}")
def get_album(album_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    row = db.execute(album_list_query([Album.id == album_id])).first()
    if row is None:
        raise api_error(404, "not_found")
    rows = db.execute(
        track_query(user.id)
        .where(Track.album_id == album_id, present_tracks())
        .order_by(Track.disc_no.nulls_first(), Track.track_no.nulls_last(), Track.file_path)
    ).all()
    tracks = [track_out(t) for t in rows]
    rated = [t["rating"] for t in tracks if t["rating"]]
    mark_popular(db, tracks)
    album = db.get(Album, album_id)
    if album.description_source is None:  # first opened: an eztag album card in its folder?
        album_notes.check_report(db, album)
    return {
        **album_out(row),
        # this user's marks: the album's own stars, and the average of its songs' as a hint
        "rating": (db.scalar(select(AlbumRating.rating).where(AlbumRating.user_id == user.id, AlbumRating.album_id == album_id)) or 0) / 2 or None,
        "track_rating_avg": round(sum(rated) / len(rated), 2) if rated else None,
        "is_favorite": db.get(AlbumFavorite, (user.id, album_id)) is not None,
        "video_count": db.scalar(select(func.count()).where(Video.album_id == album_id)),
        "description": album.description,
        "description_source": album.description_source if album.description else None,
        "site_ratings": album.site_ratings or None,
        "folders": album_folders([r[0].file_path for r in rows]),
        "tracks": tracks,
    }


def album_folders(paths: list[str]) -> list[str]:
    """Where an album's songs are in the library (CD1 / CD2 count as their album's folder), in order."""
    out: dict[str, None] = {}
    for rel in paths:
        folder = Path(rel).parent
        if DISC_DIR.match(unicodedata.normalize("NFC", folder.name)) and len(folder.parts) > 1:
            folder = folder.parent
        out[folder.as_posix()] = None
    return list(out)


@router.get("/albums/{album_id}/cover")
def get_cover(
    request: Request,
    album_id: int,
    size: str = Query("thumb", pattern="^(thumb|large)$"),
    v: int | None = None,
    _: User = Depends(current_user),
):
    """v (the album's cover_v) only makes the URL change with the cover; it is not checked."""
    path = cover_file(album_id, size)
    if size not in COVER_SIZES or not path.exists():
        raise api_error(404, "not_found")
    return image_response(request, path, versioned=v is not None)


@router.get("/artists")
def list_artists(
    request: Request,
    q: str = "",
    sort: str = Query("ko", pattern="^(ko|own)$"),  # by the Korean name when there is one, or by its own
    initial: str = Query("", max_length=3),  # ㄱ..ㅎ, A..Z, etc, # (artist_links.initial_range)
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    _: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    key = (Artist.sort_name if sort == "ko" else Artist.sort_own).collate("C")  # code point order: 가나다, a-z

    def build():
        # counted once for all artists (grouped), not once per artist
        albums = (
            select(Album.album_artist_id.label("artist_id"), func.count(func.distinct(Album.id)).label("n"))
            .join(Track, and_(Track.album_id == Album.id, present_tracks()))
            .where(not_chart(), Album.album_artist_id.is_not(None))
            .group_by(Album.album_artist_id)
            .subquery()
        )
        # songs it sings in, featured ones too (artist_links)
        tracks = (
            select(TrackArtist.artist_id.label("artist_id"), func.count().label("n"))
            .join(Track, Track.id == TrackArtist.track_id)
            .where(present_tracks(), Track.chart_id.is_(None))
            .group_by(TrackArtist.artist_id)
            .subquery()
        )
        album_count = func.coalesce(albums.c.n, 0)
        track_count = func.coalesce(tracks.c.n, 0)
        conds = [or_(album_count > 0, track_count > 0)]
        listed = list(conds)
        span = artist_links.initial_range(initial) if initial else None
        if span:
            conds += [key >= span[0], key < span[1]]
        if q.strip():
            conds.extend(search_index.matches(Artist.search_text, q))
        base = (
            select(Artist, album_count.label("albums"), track_count.label("tracks"))
            .outerjoin(albums, albums.c.artist_id == Artist.id)
            .outerjoin(tracks, tracks.c.artist_id == Artist.id)
            .where(*conds)
        )
        total = db.scalar(select(func.count()).select_from(base.subquery()))
        rows = db.execute(base.order_by(key, Artist.id).limit(limit).offset(offset))
        # the index letters that have artists (for the letter bar)
        keys = db.scalars(
            select(Artist.sort_name if sort == "ko" else Artist.sort_own)
            .outerjoin(albums, albums.c.artist_id == Artist.id).outerjoin(tracks, tracks.c.artist_id == Artist.id)
            .where(*listed)
        )
        initials = sorted({artist_links.initial_of(k) for k in keys}, key=artist_links.INITIALS.index)
        return {
            "items": [
                {"id": a.id, "name": (a.display_name or a.name) if bugs_names() else a.name, "album_count": n_albums, "track_count": n_tracks,
                 "image_v": image_v(a), "aliases": others_than_shown(a)}
                for a, n_albums, n_tracks in rows
            ],
            "total": total,
            "initials": initials,
        }

    return shared_json(request, db, f"artists:{q.strip()}:{sort}:{initial}:{limit}:{offset}", build)


def image_v(artist: Artist) -> int:
    """The photo's version for its URL; 0 = no photo."""
    return (artist.image_version or 1) if artist_images.has_image(artist) else 0


def image_credit(artist: Artist) -> dict | None:
    """Where a Wikipedia photo came from (shown under it, as its licence asks)."""
    source = artist.image_path or ""
    if not source.startswith("wiki:"):
        return None
    _, wiki, title = source.split(":", 2)
    return {"wiki": wiki, "title": title, "url": f"https://{wiki}.wikipedia.org/wiki/{title.replace(' ', '_')}"}


@router.get("/artists/{artist_id}/image")
def get_artist_image(
    request: Request,
    artist_id: int,
    size: str = Query("thumb", pattern="^(thumb|large)$"),
    v: int | None = None,
    _: User = Depends(current_user),
):
    path = artist_images.image_file(artist_id, size)
    if not path.exists():
        raise api_error(404, "not_found")
    return image_response(request, path, versioned=v is not None)


@router.get("/artists/{artist_id}")
def get_artist(artist_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise api_error(404, "not_found")
    albums = db.execute(
        album_list_query([Album.album_artist_id == artist_id, not_chart()]).order_by(Album.year.desc().nulls_last())
    )
    tracks = db.execute(
        track_query(user.id)
        .where(Track.artist_id == artist_id, present_tracks(), Track.chart_id.is_(None))
        .order_by(func.lower(Track.title))
        .limit(500)
    )
    # songs it is in without being their main artist (feat., the second of a duet: artist_links)
    featured = db.execute(
        track_query(user.id)
        .where(
            Track.id.in_(select(TrackArtist.track_id).where(TrackArtist.artist_id == artist_id)),
            or_(Track.artist_id.is_(None), Track.artist_id != artist_id), present_tracks(), Track.chart_id.is_(None),
        )
        .order_by(func.lower(Track.title))
        .limit(300)
    )
    return {
        "id": artist.id,
        "name": (artist.display_name or artist.name) if bugs_names() else artist.name,
        "tag_name": artist.name,  # as its songs are tagged
        "bugs": bugs_out(db, artist),
        "image_v": image_v(artist),
        "image_credit": image_credit(artist),
        "image_removed": artist.image_path == "none",
        "aliases": others_than_shown(artist),
        "alias_entries": artist.aliases or [],  # with where each came from and the hidden ones (the admin's editor)
        "albums": [album_out(a) for a in albums],
        "tracks": [track_out(t) for t in tracks],
        "featured": [track_out(t) for t in featured],
    }


class AliasesIn(BaseModel):
    names: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]] = Field(max_length=20)


@router.put("/artists/{artist_id}/aliases")
def set_aliases(artist_id: int, body: AliasesIn, _: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    """An admin's list of the artist's other names: the ones looked up and left out are hidden
    (not brought back by a later lookup), new ones are kept as added by hand."""
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise api_error(404, "not_found")
    key = lambda n: search_index.norm(n).replace(" ", "")  # noqa: E731
    wanted = {key(n): n for n in body.names if key(n) and key(n) != key(artist.name)}
    out = []
    for a in artist.aliases or []:
        k = key(a["name"])
        if a.get("source") == "manual" and k not in wanted:
            continue  # added by hand, now taken out: gone
        out.append({**a, "hidden": k not in wanted})
        wanted.pop(k, None)
    out += [{"name": n, "source": "manual", "hidden": False} for n in wanted.values()]
    artist.aliases = out
    db.commit()
    search_index.index_albums_artists(db)
    bump_library(db)
    db.commit()
    return {"aliases": artist_aliases.visible(artist), "alias_entries": out}


def others_than_shown(artist: Artist) -> list[str]:
    """Its other names, less the one shown (its Bugs name may be one of them)."""
    shown = search_index.norm((artist.display_name or artist.name) if bugs_names() else artist.name)
    return [a for a in artist_aliases.visible(artist) if search_index.norm(a) != shown]


def bugs_out(db: Session, artist: Artist) -> dict | None:
    """Its Bugs link and what its page says, members and groups pointing at ours when we have them."""
    info = dict(artist.info or {})
    if artist.bugs_id is None and not info.get("candidates"):
        return {"source": artist.bugs_source} if artist.bugs_source else None
    wanted = {m["bugs_id"] for k in ("members", "groups") for m in info.get(k, [])}
    ours = dict(db.execute(select(Artist.bugs_id, Artist.id).where(Artist.bugs_id.in_(wanted))).all()) if wanted else {}
    for k in ("members", "groups"):
        info[k] = [{**m, "id": ours.get(m["bugs_id"])} for m in info.get(k, [])]
    return {"id": artist.bugs_id, "name": artist.display_name, "source": artist.bugs_source, "url": f"https://music.bugs.co.kr/artist/{artist.bugs_id}" if artist.bugs_id else None, **info}


class BugsLinkIn(BaseModel):
    bugs_id: int | None = None  # the Bugs artist; None with none=False: unlinked (looked up again)
    none: bool = False  # not on Bugs: not looked up again


@router.get("/artists/{artist_id}/bugs")
def bugs_candidates(artist_id: int, q: str = Query("", max_length=200), _: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    """Bugs' artists for a name (the artist's own to begin with), to link one by hand."""
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise api_error(404, "not_found")
    try:
        return {"items": bugs_artists.candidates(q.strip() or artist.name)}
    except bugs_artists.Unreachable:
        raise api_error(503, "bugs_unreachable") from None


@router.put("/artists/{artist_id}/bugs")
def set_bugs(artist_id: int, body: BugsLinkIn, user: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    """An admin's link: this Bugs artist (its page read now), none (not on Bugs), or unlinked."""
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise api_error(404, "not_found")
    if body.bugs_id is not None:
        try:
            page = bugs_artists.read_page(body.bugs_id)
        except bugs_artists.Unreachable:
            raise api_error(503, "bugs_unreachable") from None
        artist.bugs_id, artist.bugs_source = body.bugs_id, "manual"
        bugs_artists.apply_page(artist, page)
        artist_images.from_bugs(artist, replace=True)  # its photo, unless it has one of its own
    else:
        artist.bugs_id, artist.display_name = None, None
        artist.bugs_source = "none" if body.none else None
        artist.bugs_checked_at = datetime.now(UTC) if body.none else None
        artist.info = None
    db.commit()
    search_index.index_albums_artists(db)
    bump_library(db)
    db.commit()
    return get_artist(artist_id, user, db)


@router.get("/genres")
def list_genres(request: Request, _: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    def build():
        rows = db.execute(
            select(Genre.id, Genre.name, Genre.name_ko, func.count(Track.id))
            .join(TrackGenre, TrackGenre.genre_id == Genre.id)
            .join(Track, and_(Track.id == TrackGenre.track_id, listed_tracks()))
            .group_by(Genre.id)
            .order_by(func.lower(Genre.name))
        )
        # the genre's three albums with the most of its songs (with a cover), for the genre tiles
        per_album = (
            select(TrackGenre.genre_id, Track.album_id, func.count().label("n"))
            .join(Track, and_(Track.id == TrackGenre.track_id, listed_tracks()))
            .join(Album, and_(Album.id == Track.album_id, Album.cover_path.is_not(None)))
            .group_by(TrackGenre.genre_id, Track.album_id)
            .subquery()
        )
        rank = func.row_number().over(partition_by=per_album.c.genre_id, order_by=(per_album.c.n.desc(), per_album.c.album_id))
        ranked = select(per_album.c.genre_id, per_album.c.album_id, rank.label("rn")).subquery()
        covers: dict[int, list[dict]] = {}
        for genre_id, album_id, v in db.execute(
            select(ranked.c.genre_id, ranked.c.album_id, Album.cover_version)
            .join(Album, Album.id == ranked.c.album_id)
            .where(ranked.c.rn <= 3)
            .order_by(ranked.c.genre_id, ranked.c.rn)
        ):
            covers.setdefault(genre_id, []).append({"id": album_id, "v": v})
        return {
            "items": [
                {"id": i, "name": n, "name_ko": k, "track_count": c, "covers": covers.get(i, [])} for i, n, k, c in rows
            ]
        }

    return shared_json(request, db, "genres", build)


@router.get("/library/version")
def get_library_version(_: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """Goes up when the library changes; the app reloads lists it kept when it differs."""
    return {"version": library_version(db)}


def track_file(db: Session, track_id: int) -> tuple[Track, str]:
    """The track and its file on disk, or 404."""
    track = db.get(Track, track_id)
    if track is None or track.missing_at is not None:
        raise api_error(404, "not_found")
    # file_path comes from the scanner and may go through symlinked folders, so check the
    # path as written (no "..") rather than where it finally resolves
    rel = os.path.normpath(track.file_path)
    if os.path.isabs(rel) or rel.startswith(".."):
        raise api_error(404, "not_found")
    path = str(library_path(rel))
    if not os.path.isfile(path):
        raise api_error(404, "not_found")
    return track, path


@router.get("/tracks/{track_id}/stream")
def stream(
    track_id: int,
    request: Request,
    quality: Literal["orig", "320", "256", "192", "128"] = "orig",
    level: Literal["off", "track", "album"] = "off",  # levelling done here (iPhone)
    whole: bool = False,  # wait for a conversion to finish, to be able to seek
    _: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """The song file, or converted (transcode.py) for a lower bitrate, a format browsers can't
    play or levelling."""
    return serve_track(db, track_id, request, quality, level, whole)


def serve_track(db: Session, track_id: int, request: Request, quality: str, level: str, whole: bool):
    """A song's audio as asked."""
    track, path = track_file(db, track_id)
    gain = transcode.level_gain((track.rg_track_gain, track.rg_track_peak, track.rg_album_gain, track.rg_album_peak), level)
    damaged = DAMAGED in (track.tag_json or {})
    kbps = transcode.target_kbps(track.format, track.bitrate, quality, gain, damaged) if transcode.available() else None
    if kbps is None:
        media_type = AUDIO_TYPES.get(track.format) or mimetypes.guess_type(path)[0] or "application/octet-stream"
        return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})
    ident = f"{track.id}-{track.file_size}-{int(track.file_mtime)}"
    db.close()  # a conversion can take seconds: don't hold a database connection meanwhile
    rng = request.headers.get("range")
    follow = not whole and (not rng or rng.replace(" ", "").startswith("bytes=0-"))
    res = transcode.respond(path, ident, kbps, gain, follow)
    if res is None:
        raise api_error(503, "transcode_failed")
    return res


@router.get("/tracks/{track_id}/spectrum")
def track_spectrum(track_id: int, _: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """How loud each band is through the song, for the bars that move with it (spectrum.py)."""
    track, path = track_file(db, track_id)
    ident = f"{track.id}-{track.file_size}-{int(track.file_mtime)}"
    db.close()  # (as for a conversion)
    found = spectrum.levels(path, ident)
    if found is None:
        raise api_error(404, "not_found")
    return FileResponse(found, media_type="application/octet-stream", headers={"Cache-Control": "private, max-age=86400"})


# what the file header says, as mutagen names it (each kept only when the format has it)
STREAM_INFO = ("codec", "codec_description", "channels", "sample_rate", "bits_per_sample", "bitrate", "encoder_info", "encoder_settings")
MP3_MODES = {0: "stereo", 1: "joint stereo", 2: "dual channel", 3: "mono"}


@router.get("/tracks/{track_id}/info")
def track_info(track_id: int, _: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """A song's file: where it is, its size and dates, how it is encoded (read from the file now) and
    every tag the scan read (lyrics shortened)."""
    track = db.get(Track, track_id)
    if track is None:
        raise api_error(404, "not_found")
    path = library_path(track.file_path)
    stream: dict[str, object] = {}
    try:
        st = path.stat()
        size, modified = st.st_size, datetime.fromtimestamp(st.st_mtime, UTC)
    except OSError:
        size, modified = track.file_size, datetime.fromtimestamp(track.file_mtime, UTC)
    try:
        import mutagen

        info = mutagen.File(path).info
        for key in STREAM_INFO:
            value = getattr(info, key, None)
            if value not in (None, "", 0):
                stream[key] = value if isinstance(value, (int, float)) else str(value)
        if hasattr(info, "layer") and hasattr(info, "bitrate_mode"):  # MP3
            stream["codec"] = f"MPEG-{info.version:g} Layer {info.layer}"
            stream["bitrate_mode"] = str(info.bitrate_mode).rsplit(".", 1)[-1]  # BitrateMode.VBR -> VBR
            if info.mode in MP3_MODES:
                stream["mode"] = MP3_MODES[info.mode]
    except Exception:  # unreadable now: what the scan stored is shown
        pass
    tags = {
        k: (v if k != "lyrics" else [f"({sum(len(x) for x in v)})"])
        for k, v in sorted((track.tag_json or {}).items())
        if not k.startswith("_")
    }
    return {
        "path": track.file_path,
        "album_id": track.album_id,
        "folder": Path(track.file_path).parent.as_posix(),
        "file": Path(track.file_path).name,
        "size": size,
        "modified": modified,
        "added": track.created_at,
        "missing": track.missing_at is not None,
        "scan_error": track.scan_error,
        "format": track.format,
        "duration": track.duration,
        "sample_rate": track.sample_rate or None,
        "bit_depth": track.bit_depth or None,
        "bitrate": track.bitrate or None,
        "lossless": Path(track.file_path).suffix.lower() in LOSSLESS_EXTS or stream.get("codec") == "alac",
        "replaygain": {k: getattr(track, k) for k in ("rg_track_gain", "rg_track_peak", "rg_album_gain", "rg_album_peak") if getattr(track, k) is not None},
        "lyrics": {"tags": bool(track.lrc_tag), "file": track.lrc_file},
        "stream": stream,
        "tags": tags,
    }


@router.get("/tracks/{track_id}/lyrics")
def lyrics(track_id: int, _: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """{"synced": [[seconds, line], ...] | null, "plain": str | null}: the song's own (its .lrc or
    tags, read each time), else lyrics fetched for it (lyrics_fetch.py: looked up the first time)."""
    track, path = track_file(db, track_id)
    pinned = db.get(FetchedLyrics, track.id)
    if pinned is not None and pinned.pinned:  # an admin's choice (api/lyrics_admin.py), ahead of the song's own
        lrc = chosen_lrc(track.file_path)
        text = (read_text(lrc) if lrc and lrc.is_file() else None) or pinned.lrc  # its file (DATA_DIR/lrc) as it is now, else the copy
        found = parse(text) if text else {"synced": None, "plain": None}
        return JSONResponse(found, headers={"Cache-Control": "private, max-age=600"})
    found = read_lyrics(Path(path))
    if not found["synced"]:
        album = db.scalar(select(Album.title).where(Album.id == track.album_id)) if track.album_id else ""
        fetched = lyrics_fetch.fetched(db, track, Path(path), album or "")
        if fetched and (fetched["synced"] or not found["plain"]):
            found = fetched
    cache = "private, max-age=600" if found["synced"] or found["plain"] else "no-cache"
    return JSONResponse(found, headers={"Cache-Control": cache})


@router.get("/search/suggest")
def search_suggest(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(8, ge=1, le=20),
    _: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """Words to search for while typing (the search box): artists, albums and songs of the library
    whose names match (Korean initials too), the ones starting with it first; each name once."""
    conds_a = search_index.matches(Artist.search_text, q)
    conds_b = search_index.matches(Album.search_text, q)
    conds_t = search_index.matches(Track.search_text, q)
    has_songs = exists().where(Track.artist_id == Artist.id, present_tracks(), Track.chart_id.is_(None)).correlate(Artist)
    found: list[tuple[str, str, str]] = []  # (text, kind, under it)
    found += [(n, "artist", "") for (n,) in db.execute(select(shown_name()).where(has_songs, *conds_a).limit(limit * 3))]
    found += [
        (title, "album", artist or "")
        for title, artist in db.execute(
            select(Album.title, AlbumArtist.name)
            .outerjoin(AlbumArtist, AlbumArtist.id == Album.album_artist_id)
            .where(not_chart(), *conds_b)
            .limit(limit * 6)  # some match by their artist only: dropped below
        )
    ]
    found += [
        (title, "track", artist or "")
        for title, artist in db.execute(select(Track.title, Track.artist_text).where(listed_tracks(), *conds_t).limit(limit * 10))
    ]
    want = search_index.norm(q)
    bare = want.replace(" ", "")

    def own(text: str) -> bool:
        """The name itself has it (an album or song found by its artist is not suggested by its title)."""
        return want in search_index.norm(text) or (bool(bare) and bare in search_index.norm(search_index.initials(text)))  # norm: as indexed (ㅂ -> its conjoining form)

    found = [f for f in found if f[1] == "artist" or own(f[0])]

    def rank(item: tuple[str, str, str]) -> tuple:
        name = search_index.norm(item[0])
        return (not name.startswith(want), want not in name, {"artist": 0, "album": 1, "track": 2}[item[1]], len(name))

    out, seen = [], set()
    for label, kind, sub in sorted(found, key=rank):
        key = search_index.norm(label)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append({"text": label, "kind": kind, "sub": sub})
        if len(out) >= limit:
            break
    return {"items": out}
