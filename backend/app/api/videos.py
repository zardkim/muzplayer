"""Music videos: YouTube videos of albums and songs, and video files on the NAS (library/video).
Admins add, change and remove them; everyone watches them, likes them and puts them in their own
video playlists."""

import logging
import math
import os
import random
import re
import subprocess
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import case, delete, exists, func, literal, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from .. import search_index, video_thumbs, video_titles, youtube
from ..cache import YEAR
from ..config import settings
from ..db import get_db
from ..models import Album, Artist, LibraryFolder, Track, TrackGenre, User, Video, VideoFavorite, VideoKind, VideoPlaylist, VideoPlaylistItem
from ..security import admin_user, api_error, current_user, is_admin

log = logging.getLogger(__name__)
router = APIRouter()

# a video_kinds key (the kinds are in the database: an admin adds, renames, orders and removes them)
Kind = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]{1,16}$")]
FALLBACK_KIND = "other"  # where the videos of a removed kind go; it can't be removed itself
# a name or title: spaces around it dropped, then something must be left
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
# what browsers play in <video> (mkv/mov only when their codecs are H.264/AAC, the usual case)
VIDEO_EXTS = {".mp4", ".m4v", ".webm", ".mov", ".mkv", ".ogv"}
VIDEO_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
               ".mkv": "video/x-matroska", ".ogv": "video/ogg"}


def video_out(v: Video, user: User) -> dict:
    return {
        "id": v.id,
        "source": "file" if v.file_path else "youtube",
        "youtube_id": v.youtube_id,
        "file_path": v.file_path,
        "duration": v.duration,
        "thumb_v": video_thumbs.version(v.id) if v.file_path else None,
        "kind": v.kind,
        "title": v.title,
        "channel": v.channel,
        "album_id": v.album_id,
        "track_id": v.track_id,
        "can_edit": is_admin(user),
        "created_at": v.created_at,
    }


def _list(db: Session, user: User, **target) -> dict:
    (column, value), = target.items()
    rows = db.scalars(
        select(Video).where(getattr(Video, column) == value).order_by(Video.position, Video.id)
    )
    return {"items": [video_out(v, user) for v in rows]}


_album_of_track = aliased(Album)


def _liked(user_id: int):
    return exists().where(VideoFavorite.user_id == user_id, VideoFavorite.video_id == Video.id).correlate(Video)


def _listing(user_id: int, *extra):
    """Videos with their song or album and whether this person liked them, for lists (Music videos
    page, search, video playlists); extra columns come last."""
    return (
        select(
            Video, Track.title, Track.artist_text, Track.album_id, _album_of_track.cover_path,
            _album_of_track.cover_version, Album.title, Artist.name, Album.cover_path, Album.cover_version,
            _liked(user_id), *extra,
        )
        .outerjoin(Track, Track.id == Video.track_id)
        .outerjoin(_album_of_track, _album_of_track.id == Track.album_id)
        .outerjoin(Album, Album.id == Video.album_id)
        .outerjoin(Artist, Artist.id == Album.album_artist_id)
    )


def list_item(row, user: User) -> dict:
    v, t_title, t_artist, t_album, t_cover, t_cover_v, a_title, a_artist, a_cover, a_cover_v, liked = row[:11]
    if v.track_id is None and v.album_id is None:
        target = None
    elif v.track_id is not None:
        target = {"type": "track", "title": t_title, "artist": t_artist or "", "album_id": t_album,
                  "has_cover": bool(t_cover), "cover_v": t_cover_v if t_cover else 0}
    else:
        target = {"type": "album", "title": a_title, "artist": a_artist or "", "album_id": v.album_id,
                  "has_cover": bool(a_cover), "cover_v": a_cover_v if a_cover else 0}
    return {**video_out(v, user), "target": target, "is_favorite": bool(liked)}


def _matches(q: str):
    """Search: the video's title or channel, the song or album it belongs to, its artist, or the file's path.
    A pasted YouTube link finds that video."""
    vid = youtube.video_id(q) if "youtu" in q.casefold() else None
    if vid:
        return Video.youtube_id == vid
    pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return or_(
        Video.title.ilike(pattern), Video.channel.ilike(pattern), Video.file_path.ilike(pattern),
        Track.title.ilike(pattern), Track.artist_text.ilike(pattern), Album.title.ilike(pattern), Artist.name.ilike(pattern),
    )


@router.get("/videos")
def all_videos(
    kind: Kind | None = None,
    q: str = Query("", max_length=500),
    album_id: int | None = None,  # only the videos linked to this album (its page)
    liked: bool = False,  # only the videos this person liked
    sort: str = Query("recent", pattern="^(recent|oldest|title|artist)$"),
    offset: int = Query(0, ge=0),
    limit: int = Query(60, ge=1, le=200),
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """Every video added (the Music videos page; with q, the search), YouTube and NAS files, newest
    first (or oldest, by title, by artist), each with its song or album (a NAS file may have none)."""
    cond = [Video.kind == kind] if kind else []
    if q.strip():
        cond.append(_matches(q.strip()))
    if liked:
        cond.append(_liked(user.id))
    if album_id is not None:
        cond.append(Video.album_id == album_id)
    total = db.scalar(select(func.count()).select_from(_listing(user.id).where(*cond).subquery()))
    rows = db.execute(_listing(user.id).where(*cond).order_by(*_order(sort)).offset(offset).limit(limit))
    return {"items": [list_item(r, user) for r in rows], "total": total}


def _order(sort: str) -> list:
    # artist: the song's, else the album's, else the channel; a NAS file without any comes last
    artist = func.lower(func.coalesce(func.nullif(Track.artist_text, ""), Artist.name, func.nullif(Video.channel, "")))
    return {
        "recent": [Video.created_at.desc(), Video.id.desc()],
        "oldest": [Video.created_at, Video.id],
        "title": [func.lower(Video.title), Video.id],
        "artist": [artist.nulls_last(), func.lower(Video.title), Video.id],
    }[sort]


@router.get("/videos/overview")
def videos_overview(
    q: str = Query("", max_length=500),
    liked: bool = False,
    sort: str = Query("recent", pattern="^(recent|oldest|title|artist)$"),
    per: int = Query(10, ge=1, le=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """The Music videos page with every kind: the videos added last ("recent"), and of each kind
    the first `per` (in the order asked) with how many it has; all of a kind is /videos?kind=."""
    cond = [_matches(q.strip())] if q.strip() else []
    if liked:
        cond.append(_liked(user.id))
    order = _order(sort)
    ranked = (
        _listing(user.id).where(*cond)
        .with_only_columns(
            Video.id, Video.kind,
            func.row_number().over(partition_by=Video.kind, order_by=order).label("n"),
            func.count().over(partition_by=Video.kind).label("total"),
        )
        .subquery()
    )
    picked = db.execute(select(ranked.c.id, ranked.c.kind, ranked.c.total).where(ranked.c.n <= per)).all()
    counts = {kind: total for _, kind, total in picked}
    by_id = {r[0].id: list_item(r, user) for r in db.execute(_listing(user.id).where(Video.id.in_([i for i, _, _ in picked] or [-1])).order_by(*order))}
    sections: dict[str, list] = {}
    for item in by_id.values():
        sections.setdefault(item["kind"], []).append(item)
    recent = [list_item(r, user) for r in db.execute(_listing(user.id).where(*cond).order_by(*_order("recent")).limit(per))]
    return {
        "recent": recent,
        "sections": [{"kind": k, "total": counts[k], "items": items} for k, items in sections.items()],
        "total": sum(counts.values()),
    }


# ---- what is like a video (the video player, under it) ----
_TrackOfVideo = aliased(Track)
SEED_GENRES = 5  # an artist's genres a video is like: its most usual ones
ARTISTS_POOL = 20  # the closest artists the ten similar ones are picked from
_AlbumOfVideo = aliased(Album)


def _names(artist: Artist) -> list[str]:
    return [artist.name, *(a["name"] for a in artist.aliases or [] if not a.get("hidden")), *([artist.display_name] if artist.display_name else [])]


def _artist_of(db: Session, video: Video) -> int | None:
    """The library artist a video not tagged with a song or album is of, from its title ("아이유 -
    라일락", "[MV] 아이유(IU) - 팔레트") or else its folder (에스파/Black Mamba.mp4): its name or one of
    its other names; in the title anywhere as a last resort (the longest name found)."""
    from .library import present_tracks

    folded = lambda s: unicodedata.normalize("NFC", s).casefold().strip()  # noqa: E731
    by_name: dict[str, int] = {}
    for artist in db.scalars(select(Artist).where(exists().where(Track.artist_id == Artist.id, present_tracks()))):
        for n in _names(artist):
            if len(folded(n)) >= 2:
                by_name.setdefault(folded(n), artist.id)
    singer, _ = video_titles.split(video.title, video.channel or "")
    folders = list(reversed(Path(video.file_path).parent.parts)) if video.file_path else []
    for name in [*video_titles.singer_names(singer), *folders]:
        if (found := by_name.get(folded(name))) is not None:
            return found
    title = folded(video.title)
    hits = [n for n in by_name if n in title and re.search(rf"(?<![0-9a-z]){re.escape(n)}(?![0-9a-z])", title)]
    return by_name[max(hits, key=len)] if hits else None


def _seed(db: Session, video: Video) -> tuple[int | None, list[int]]:
    """(artist id, genre ids) of the song or album a video belongs to, or of the artist its title or
    folder names; the genres are the artist's most usual ones (with the song's or album's own)."""
    genres: list[int] = []
    if video.track_id is not None:
        track = db.get(Track, video.track_id)
        artist_id = track.artist_id if track else None
        genres = list(db.scalars(select(TrackGenre.genre_id).where(TrackGenre.track_id == video.track_id)))
    elif video.album_id is not None:
        album = db.get(Album, video.album_id)
        artist_id = album.album_artist_id if album else None
        genres = list(db.scalars(
            select(TrackGenre.genre_id).join(Track, Track.id == TrackGenre.track_id).where(Track.album_id == video.album_id).distinct()
        ))
    else:
        artist_id = _artist_of(db, video)
    if artist_id is not None:
        usual = db.scalars(
            select(TrackGenre.genre_id).join(Track, Track.id == TrackGenre.track_id).where(Track.artist_id == artist_id)
            .group_by(TrackGenre.genre_id).order_by(func.count().desc()).limit(SEED_GENRES)
        )
        genres = list(dict.fromkeys([*genres, *usual]))
    return artist_id, genres


@router.get("/videos/{video_id}/related")
def related(video_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """Similar music videos (the same artist, a shared genre, the same kind; a little chance mixes
    them) and similar artists (the library's artists most often in this one's genres)."""
    from .library import image_v, present_tracks

    video = db.get(Video, video_id)
    if video is None:
        raise api_error(404, "not_found")
    artist_id, genres = _seed(db, video)

    # each video's artist: its song's, or its album's
    v_artist = func.coalesce(_TrackOfVideo.artist_id, _AlbumOfVideo.album_artist_id)
    v_track_genre = exists().where(TrackGenre.track_id == Video.track_id, TrackGenre.genre_id.in_(genres or [-1]))
    v_album_genre = exists().where(
        Track.album_id == Video.album_id, TrackGenre.track_id == Track.id, TrackGenre.genre_id.in_(genres or [-1])
    )
    score = (
        (case((v_artist == artist_id, 4), else_=0) if artist_id is not None else literal(0))
        + case((or_(v_track_genre, v_album_genre), 3), else_=0)
        + case((Video.kind == video.kind, 1), else_=0)
        + func.random() * 2
    )
    ids = list(db.scalars(
        select(Video.id)
        .outerjoin(_TrackOfVideo, _TrackOfVideo.id == Video.track_id)
        .outerjoin(_AlbumOfVideo, _AlbumOfVideo.id == Video.album_id)
        .where(Video.id != video.id)
        .order_by(score.desc())
        .limit(12)
    ))
    rows = {r[0].id: r for r in db.execute(_listing(user.id).where(Video.id.in_(ids)))} if ids else {}
    videos = [list_item(rows[i], user) for i in ids if i in rows]

    artists = []
    if genres:
        # artists sharing the most of these genres, a genre few artists have counting more than one
        # most have, and an artist of many genres counting less (else the biggest names of a broad
        # genre came up for every video); of the closest few, a different ten each time
        in_genre = dict(db.execute(
            select(TrackGenre.genre_id, func.count(func.distinct(Track.artist_id)))
            .join(Track, Track.id == TrackGenre.track_id).where(TrackGenre.genre_id.in_(genres), present_tracks())
            .group_by(TrackGenre.genre_id)
        ).all())
        pairs = db.execute(
            select(Track.artist_id, TrackGenre.genre_id).join(TrackGenre, TrackGenre.track_id == Track.id)
            .where(present_tracks(), Track.chart_id.is_(None), *([Track.artist_id != artist_id] if artist_id is not None else []))
            .where(Track.artist_id.in_(
                select(Track.artist_id).join(TrackGenre, TrackGenre.track_id == Track.id).where(TrackGenre.genre_id.in_(genres))
            ))
            .distinct()
        ).all()
        own: dict[int, set[int]] = {}
        for a, g in pairs:
            own.setdefault(a, set()).add(g)
        score = {
            a: sum(1 / math.log2(1 + in_genre.get(g, 1)) for g in gs if g in in_genre) / math.sqrt(len(gs))
            for a, gs in own.items()
        }
        close = sorted(score, key=score.get, reverse=True)[:ARTISTS_POOL]
        picked = sorted(close, key=lambda a: score[a] * random.uniform(0.6, 1.4), reverse=True)[:10]
        found = {a.id: a for a in db.scalars(select(Artist).where(Artist.id.in_(picked or [-1])))}
        artists = [{"id": a, "name": found[a].name, "image_v": image_v(found[a])} for a in picked if a in found]
    # untagged genres (or few artists in them): the artists of the similar videos fill in
    if len(artists) < 10 and ids:
        have = {a["id"] for a in artists} | ({artist_id} if artist_id is not None else set())
        by_video = dict(db.execute(
            select(Video.id, v_artist)
            .outerjoin(_TrackOfVideo, _TrackOfVideo.id == Video.track_id)
            .outerjoin(_AlbumOfVideo, _AlbumOfVideo.id == Video.album_id)
            .where(Video.id.in_(ids))
        ).all())
        more = [by_video.get(i) for i in ids]
        more = list(dict.fromkeys(a for a in more if a is not None and a not in have))[: 10 - len(artists)]
        if more:
            found = {a.id: a for a in db.scalars(select(Artist).where(Artist.id.in_(more)))}
            artists += [{"id": a.id, "name": a.name, "image_v": image_v(found[a.id])} for a in (found[i] for i in more if i in found)]
    return {"videos": videos, "artists": artists}


@router.get("/albums/{album_id}/videos")
def album_videos(album_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    return _list(db, user, album_id=album_id)


@router.get("/tracks/{track_id}/videos")
def track_videos(track_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    return _list(db, user, track_id=track_id)


@router.get("/videos/search")
def search_videos(
    q: str = Query(min_length=1, max_length=500),
    album_id: int | None = None,
    track_id: int | None = None,
    _: User = Depends(admin_user),
    db: Session = Depends(get_db, scope="function"),
):
    """YouTube search results to pick from (adding videos is an admin's); `added` marks those registered
    already (anywhere: a YouTube video is registered once)."""
    try:
        results = youtube.search(q.strip())
    except youtube.YoutubeError as exc:
        raise api_error(503 if exc.code == "youtube_unreachable" else 400, exc.code) from None
    except Exception:  # an answer not as expected: said so, not as an unknown error
        log.exception("youtube search failed")
        raise api_error(502, "youtube_failed") from None
    added = set(db.scalars(select(Video.youtube_id).where(Video.youtube_id.in_([r["youtube_id"] for r in results] or [""]))))
    return {"items": [{**r, "added": r["youtube_id"] in added} for r in results]}


def _registered(db: Session, youtube_id: str) -> Video | None:
    """The video registered with this YouTube video already (the first, if an older version let it in twice)."""
    return db.scalars(select(Video).where(Video.youtube_id == youtube_id).order_by(Video.id).limit(1)).first()


@router.get("/videos/youtube-check")
def youtube_check(
    video: str = Query(min_length=1, max_length=500),
    user: User = Depends(admin_user),
    db: Session = Depends(get_db, scope="function"),
):
    """Before adding a pasted link: {"youtube_id", "video": the one registered with it already, or null}
    (it can't be added again)."""
    youtube_id = youtube.video_id(video)
    found = _registered(db, youtube_id) if youtube_id else None
    row = db.execute(_listing(user.id).where(Video.id == found.id)).one() if found else None
    return {"youtube_id": youtube_id, "video": list_item(row, user) if row else None}


class VideoIn(BaseModel):
    video: str = Field(min_length=11, max_length=500)  # the id from search, or a pasted link
    kind: Kind
    album_id: int | None = None
    track_id: int | None = None  # neither: on its own (the Music videos page, by its link)

    @model_validator(mode="after")
    def one_target(self):
        if self.album_id is not None and self.track_id is not None:
            raise ValueError("album_id or track_id")
        return self


@router.post("/videos", status_code=201)
def add_video(body: VideoIn, user: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    _known_kind(db, body.kind)
    youtube_id = youtube.video_id(body.video)
    if youtube_id is None:
        raise api_error(400, "video_bad_link")
    if body.album_id is not None and db.get(Album, body.album_id) is None:
        raise api_error(404, "not_found")
    if body.track_id is not None and db.get(Track, body.track_id) is None:
        raise api_error(404, "not_found")
    if _registered(db, youtube_id) is not None:  # once only, wherever it is (its song or album can be changed)
        raise api_error(409, "video_exists")
    try:
        info = youtube.check(youtube_id)  # exists, may be embedded; its title and channel
    except youtube.YoutubeError as exc:
        raise api_error(503 if exc.code == "youtube_unreachable" else 400, exc.code) from None
    if body.album_id is None and body.track_id is None:
        position = 0
    else:
        target = Video.album_id == body.album_id if body.album_id else Video.track_id == body.track_id
        position = db.scalar(select(func.coalesce(func.max(Video.position), -1)).where(target)) + 1
    video = Video(
        album_id=body.album_id, track_id=body.track_id, youtube_id=youtube_id, kind=body.kind,
        title=info["title"] or youtube_id, channel=info["channel"], position=position, added_by=user.id,
    )
    db.add(video)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise api_error(409, "video_exists") from None
    return video_out(video, user)


class VideoPatch(BaseModel):
    kind: Kind | None = None
    title: Title | None = None
    position: int | None = Field(None, ge=0, le=10_000)


def _editable(db: Session, user: User, video_id: int) -> Video:
    video = db.get(Video, video_id)
    if video is None:
        raise api_error(404, "not_found")
    if not is_admin(user):
        raise api_error(403, "forbidden")
    return video


@router.patch("/videos/{video_id}")
def update_video(video_id: int, body: VideoPatch, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    video = _editable(db, user, video_id)
    if body.kind is not None:
        video.kind = _known_kind(db, body.kind)
    if body.position is not None:
        video.position = body.position
    if body.title is not None:
        video.title = body.title.strip()
    db.commit()
    return video_out(video, user)


@router.delete("/videos/{video_id}", status_code=204)
def delete_video(video_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    db.delete(_editable(db, user, video_id))
    db.commit()
    video_thumbs.remove(video_id)


# ---- the kinds (video_kinds): everyone sees them, an admin manages them ----
def _known_kind(db: Session, key: str) -> str:
    if db.get(VideoKind, key) is None:
        raise api_error(400, "video_kind_unknown")
    return key


def _kinds(db: Session) -> list[VideoKind]:
    return list(db.scalars(select(VideoKind).order_by(VideoKind.position, VideoKind.key)))


def kind_out(kind: VideoKind, count: int = 0) -> dict:
    # name None: a built-in kind, named by the app in the viewer's language
    return {"key": kind.key, "name": kind.name, "count": count, "fixed": kind.key == FALLBACK_KIND}


@router.get("/video-kinds")
def list_kinds(_: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """The kinds in their order, each with how many videos it has."""
    counts = dict(db.execute(select(Video.kind, func.count()).group_by(Video.kind)).all())
    return [kind_out(k, counts.get(k.key, 0)) for k in _kinds(db)]


KindName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class KindIn(BaseModel):
    name: KindName


@router.post("/video-kinds", status_code=201)
def add_kind(body: KindIn, _: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    """A new kind, just before "other" (which stays last unless moved)."""
    kinds = _kinds(db)
    if len(kinds) >= 50:
        raise api_error(400, "video_kind_too_many")
    n = 1 + max((int(k.key[1:]) for k in kinds if re.fullmatch(r"k\d+", k.key)), default=0)
    at = next((i for i, k in enumerate(kinds) if k.key == FALLBACK_KIND), len(kinds))
    kind = VideoKind(key=f"k{n}", name=body.name)
    kinds.insert(at, kind)
    db.add(kind)
    for i, k in enumerate(kinds):
        k.position = i
    db.commit()
    return kind_out(kind)


class KindPatch(BaseModel):
    name: KindName | None = None
    default_name: bool = False  # a built-in kind: back to the app's own name
    move: int | None = Field(None, ge=-1, le=1)  # one place up (-1) or down (1)


@router.patch("/video-kinds/{key}")
def change_kind(key: str, body: KindPatch, _: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    kinds = _kinds(db)
    i = next((i for i, k in enumerate(kinds) if k.key == key), None)
    if i is None:
        raise api_error(404, "not_found")
    kind = kinds[i]
    if body.name is not None:
        kind.name = body.name
    elif body.default_name:
        if re.fullmatch(r"k\d+", kind.key):  # an added kind has no other name
            raise api_error(400, "video_kind_no_default")
        kind.name = None
    if body.move and 0 <= i + body.move < len(kinds):
        kinds.insert(i + body.move, kinds.pop(i))
        for n, k in enumerate(kinds):
            k.position = n
    db.commit()
    return kind_out(kind, db.scalar(select(func.count()).where(Video.kind == key)) or 0)


@router.delete("/video-kinds/{key}", status_code=204)
def delete_kind(key: str, _: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    """Its videos go to "other"."""
    if key == FALLBACK_KIND:
        raise api_error(400, "video_kind_fixed")
    kind = db.get(VideoKind, key)
    if kind is None:
        raise api_error(404, "not_found")
    db.execute(update(Video).where(Video.kind == key).values(kind=FALLBACK_KIND))
    db.delete(kind)
    db.commit()


# ---- video files on the NAS (library/video; the library is mounted read-only) ----
def _video_root() -> Path:
    return settings.video_dir


def _inside(rel: str) -> Path | None:
    """The file for a path relative to the video folder, only when it is really inside it."""
    root = _video_root().resolve()
    try:
        path = (root / rel).resolve()
    except (OSError, ValueError):
        return None
    if root not in path.parents or not path.is_file() or path.suffix.lower() not in VIDEO_EXTS:
        return None
    return path


# ---- a NAS file's song, found from its name ----
# [MV], (Official Video), 【4K】, (직캠)...: not part of the song's title
_NOISE_IN_BRACKETS = re.compile(
    r"[\[(【（][^\])】）]*?(?:m/?v|official|video|lyric|live|4k|8k|1080p|720p|hd|uhd|audio|teaser|가사|뮤비|뮤직\s*비디오|직캠|공식|"
    r"stage|performance|교차|무대|special|clip|remaster)[^\])】）]*[\])】）]",
    re.I,
)
_NOISE_WORDS = re.compile(r"\b(?:official\s+(?:music\s+)?video|music\s+video|m/?v|4k|8k|1080p|720p|2160p|hd|uhd|remastered)\b", re.I)
_BRACKETS = re.compile(r"[\[(【（][^\])】）]*[\])】）]")


def _clean(text: str) -> str:
    return search_index.norm(_NOISE_WORDS.sub(" ", _NOISE_IN_BRACKETS.sub(" ", text)))


def _bare(title: str) -> str:
    """A song's title without its brackets: "밤편지 (Live)" -> "밤편지"."""
    return search_index.norm(_BRACKETS.sub(" ", title))


def guess_track(db: Session, rel: str, title: str | None = None) -> int | None:
    """The song a NAS video is of, when its name says so without doubt: "Artist - Title" (either way
    round), the title alone, or the title in a folder named after the artist. None when no song or
    songs of different artists fit."""
    path = Path(rel)
    folder = path.parent.name if path.parent != Path(".") else ""
    guesses: list[tuple[str, str]] = []  # (artist or "", title), the likeliest first
    for text in dict.fromkeys(t for t in (title, path.stem) if t):
        text = text.replace("_", " ")
        if " - " in text:
            a, b = (s.strip() for s in text.split(" - ", 1))
            guesses += [(a, b), (b, a)]
        if folder:
            guesses.append((folder, text))
        guesses.append(("", text))
        if " - " in text:
            guesses.append(("", b))  # the artist written another way ("IU" for "아이유"): the title alone
    for artist, song in guesses:
        wants = {w for w in (_clean(song), _bare(song)) if w}  # as written; without anything in brackets
        if not wants:
            continue
        words = min(wants, key=len).split()
        pattern = "%" + "%".join(w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") for w in words) + "%"
        rows = db.execute(
            select(Track.id, Track.title, Track.artist_text, Track.file_path, Album.kind)
            .outerjoin(Album, Album.id == Track.album_id)
            .where(Track.missing_at.is_(None), Track.canonical_track_id.is_(None), Track.title.ilike(pattern))
            .limit(200)
        ).all()
        hits = [r for r in rows if wants & {search_index.norm(r.title), _bare(r.title)}]
        if artist:
            who = _clean(artist)
            hits = [r for r in hits if who and (who in search_index.norm(r.artist_text) or search_index.norm(r.artist_text) in who)]
        if not hits:
            continue
        if len({search_index.norm(r.artist_text) for r in hits}) > 1:
            return None  # the same title by different artists: don't guess
        # one song (perhaps in several places): the copy in an album folder first, then one
        # elsewhere (compilations, charts), an album's before a chart's
        kinds = dict(db.execute(select(LibraryFolder.path, LibraryFolder.kind)).all())

        def place(r) -> tuple:
            top = unicodedata.normalize("NFC", Path(r.file_path).parts[0]) if len(Path(r.file_path).parts) > 1 else ""
            return (kinds.get(top, "album") != "album", r.kind == "chart", r.id)

        hits.sort(key=place)
        return hits[0].id
    return None


def guess_album(db: Session, rel: str, title: str | None = None) -> int | None:
    """The album a video is of, only when a name says it exactly: "Artist - Album" (either way round),
    the album's title alone, or its title in a folder named after the artist; the name, without
    [MV]-like marks, equal to the album's title, its artist (when given) the album's. None when no album
    or more than one fits: an album nearly matching is left for an admin to link by hand."""
    path = Path(rel)
    folder = path.parent.name if path.parent != Path(".") else ""
    guesses: list[tuple[str, str]] = []  # (artist or "", album)
    for text in dict.fromkeys(t for t in (title, path.stem, folder) if t):
        text = text.replace("_", " ")
        if " - " in text:
            a, b = (s.strip() for s in text.split(" - ", 1))
            guesses += [(a, b), (b, a)]
        if folder and text != folder:
            guesses.append((folder, text))
        guesses.append(("", text))
    for artist, name in guesses:
        want = _clean(name)
        if len(want) < 2:
            continue
        rows = db.execute(
            select(Album.id, Album.title, Artist.name)
            .outerjoin(Artist, Artist.id == Album.album_artist_id)
            .where(Album.kind != "chart", func.lower(Album.title).contains(want.split()[0], autoescape=True))
            .limit(500)
        ).all()
        hits = [r for r in rows if search_index.norm(r.title) == want]
        if artist:
            who = _clean(artist)
            hits = [r for r in hits if who and r.name and (who in search_index.norm(r.name) or search_index.norm(r.name) in who)]
        if len(hits) == 1:
            return hits[0].id
        if hits:
            return None  # the same title by several artists (or twice): don't guess
    return None


@router.get("/videos/files")
def video_files(_: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    """The video files in library/video (sub-folders too), each saying whether it is registered.
    Registering the NAS's files is an admin's job (everyone watches them)."""
    root = _video_root()
    if not root.is_dir():
        return {"folder": False, "items": []}
    registered = dict(db.execute(select(Video.file_path, Video.id).where(Video.file_path.is_not(None))).all())
    items = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith((".", "@", "#")))  # recycle bins, @eaDir
        for name in sorted(filenames):
            if name.startswith(".") or os.path.splitext(name)[1].lower() not in VIDEO_EXTS:
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            items.append({"path": rel, "size": size, "video_id": registered.get(rel)})
        if len(items) >= 5000:
            break
    return {"folder": True, "items": items}


class VideoFileIn(BaseModel):
    path: str = Field(min_length=1, max_length=1000)  # relative to library/video
    kind: Kind
    title: str | None = Field(None, max_length=500)
    track_id: int | None = None  # optional: the song (or album) it belongs to
    album_id: int | None = None

    @model_validator(mode="after")
    def one_target_at_most(self):
        if self.track_id is not None and self.album_id is not None:
            raise ValueError("album_id or track_id")
        return self


@router.post("/videos/files", status_code=201)
def add_video_file(body: VideoFileIn, user: User = Depends(admin_user), db: Session = Depends(get_db, scope="function")):
    _known_kind(db, body.kind)
    path = _inside(body.path)
    if path is None:
        raise api_error(404, "not_found")
    rel = os.path.relpath(path, _video_root().resolve())
    title = (body.title or "").strip() or Path(rel).stem
    track_id, album_id = body.track_id, body.album_id
    if track_id is None and album_id is None:
        track_id = guess_track(db, rel, title)  # its song, when the name says so
        if track_id is None:
            album_id = guess_album(db, rel, title)  # else its album, when the name is exactly its title
    video = Video(
        file_path=rel, kind=body.kind, title=title,
        channel="", track_id=track_id, album_id=album_id, added_by=user.id,
    )
    db.add(video)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise api_error(409, "video_exists") from None
    video_thumbs.make_later(video.id, path)
    return list_item(db.execute(_listing(user.id).where(Video.id == video.id)).one(), user)


class LinkIn(BaseModel):
    track_id: int | None = None  # the song picked (Music videos page: searched for by a keyword)
    album_id: int | None = None  # or the album picked
    auto: bool = False  # find its song (else its album) from its name instead; none: on its own

    @model_validator(mode="after")
    def one_target(self):
        if self.album_id is not None and self.track_id is not None:
            raise ValueError("album_id or track_id")
        return self


@router.post("/videos/{video_id}/link")
def link_video(video_id: int, body: LinkIn, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """A video's song or album: the one picked, found again from its name (its song, else the album
    its name is exactly the title of; 404 video_no_song when none fits), or none."""
    video = _editable(db, user, video_id)
    track_id = album_id = None
    if body.track_id is not None:
        if db.get(Track, body.track_id) is None:
            raise api_error(404, "not_found")
        track_id = body.track_id
    elif body.album_id is not None:
        album = db.get(Album, body.album_id)
        if album is None or album.kind == "chart":  # a chart's hidden album: not an album to link to
            raise api_error(404, "not_found")
        album_id = album.id
    elif body.auto:
        name = video.file_path or video.title
        track_id = guess_track(db, name, video.title)
        if track_id is None:
            album_id = guess_album(db, name, video.title)
        if track_id is None and album_id is None:
            raise api_error(404, "video_no_song")
    video.track_id, video.album_id = track_id, album_id
    try:
        db.commit()
    except IntegrityError:  # the song (or nothing) has this YouTube video already
        db.rollback()
        raise api_error(409, "video_exists") from None
    return list_item(db.execute(_listing(user.id).where(Video.id == video.id)).one(), user)




@router.put("/videos/{video_id}/favorite", status_code=204)
def like_video(video_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    if db.get(Video, video_id) is None:
        raise api_error(404, "not_found")
    if db.get(VideoFavorite, (user.id, video_id)) is None:
        db.add(VideoFavorite(user_id=user.id, video_id=video_id))
        db.commit()


@router.delete("/videos/{video_id}/favorite", status_code=204)
def unlike_video(video_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    db.execute(delete(VideoFavorite).where(VideoFavorite.user_id == user.id, VideoFavorite.video_id == video_id))
    db.commit()


@router.get("/videos/{video_id}/thumb")
def video_thumb(video_id: int, v: str = Query("", max_length=40), _: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """A NAS file's thumbnail (video_thumbs.py), made the first time when it isn't there yet. With
    its version in the address (?v=2-<thumb_v>) it never changes there: kept for a year."""
    video = db.get(Video, video_id)
    path = _inside(video.file_path) if video is not None and video.file_path else None
    if path is None:
        raise api_error(404, "not_found")
    db.close()  # making one can take a few seconds: don't hold a connection meanwhile
    thumb = video_thumbs.ensure(video_id, path)
    if thumb is None:
        raise api_error(404, "not_found")
    versioned = re.fullmatch(r"\d+-[1-9]\d*", v) is not None
    return FileResponse(thumb, media_type="image/jpeg", headers={"Cache-Control": YEAR if versioned else "private, max-age=86400"})


@router.post("/videos/{video_id}/thumb", status_code=204)
def remake_video_thumb(video_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """A NAS file's thumbnail made again from another scene (who added it, or an admin)."""
    video = _editable(db, user, video_id)
    path = _inside(video.file_path) if video.file_path else None
    if path is None:
        raise api_error(404, "not_found")
    db.close()
    if not video_thumbs.remake(video_id, path):
        raise api_error(503, "thumb_failed")


# ffmpeg's description of a file (there is no ffprobe in the image): its container, overall bitrate and streams
_INPUT = re.compile(r"^Input #0, ([^,]+(?:,[^,]+)*?), from", re.M)
_BITRATE = re.compile(r"bitrate: (\d+) kb/s")
_STREAM = re.compile(r"Stream #0:\d+(?:\[[^\]]*\])?(?:\(([^)]*)\))?: (Video|Audio|Subtitle|Data): ([^\s,(]+)(.*)$", re.M)


def _probe(path: Path) -> dict:
    from ..transcode import ffmpeg

    exe = ffmpeg()
    if exe is None:
        return {}
    try:
        err = subprocess.run([exe, "-hide_banner", "-nostdin", "-i", str(path)], capture_output=True, text=True, timeout=30).stderr
    except (OSError, subprocess.SubprocessError):
        return {}
    container = _INPUT.search(err)
    rate = _BITRATE.search(err)
    return {
        "container": container.group(1) if container else None,
        "bitrate": int(rate.group(1)) if rate else None,  # kbps
        "streams": [_stream(kind.lower(), codec, lang, rest) for lang, kind, codec, rest in _STREAM.findall(err)],
    }


def _stream(kind: str, codec: str, lang: str, rest: str) -> dict:
    """One stream, its main facts picked out of ffmpeg's line (the whole line kept too)."""
    profile = re.match(r"\s*\(([^)/]+)\)", rest)
    size = re.search(r"(\d{2,5})x(\d{2,5})", rest)
    fps = re.search(r"([\d.]+) fps", rest)
    hz = re.search(r"(\d+) Hz, ([^,]+)", rest)
    kbps = re.search(r"(\d+) kb/s", rest)
    return {
        "type": kind,
        "codec": codec,
        "profile": profile.group(1) if profile else None,
        "language": lang if lang and lang != "und" else None,
        "resolution": f"{size.group(1)}×{size.group(2)}" if kind == "video" and size else None,
        "fps": float(fps.group(1)) if fps else None,
        "sample_rate": int(hz.group(1)) if hz else None,
        "channels": hz.group(2).strip() if hz else None,
        "bitrate": int(kbps.group(1)) if kbps else None,
        "details": rest.strip(" ,"),
    }


@router.get("/videos/{video_id}/terms")
def link_terms(video_id: int, _: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """Linking a video to its song: the singer and song its title names, and what to search the
    library for, most precise first (video_titles.search_terms)."""
    video = db.get(Video, video_id)
    if video is None:
        raise api_error(404, "not_found")
    return video_titles.search_terms(video.title, video.channel or "")


@router.get("/videos/{video_id}/info")
def video_info(video_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """A music video's details (its ⋮ menu): where it is (the NAS file, or its YouTube link), how a file
    is encoded (ffmpeg, read now), its song or album, who added it and when."""
    v = db.get(Video, video_id)
    if v is None:
        raise api_error(404, "not_found")
    track = db.get(Track, v.track_id) if v.track_id else None
    album = db.get(Album, v.album_id or (track.album_id if track else None)) if (v.album_id or track) else None
    out: dict = {
        **video_out(v, user),
        "added_by": db.scalar(select(User.username).where(User.id == v.added_by)) if v.added_by else None,
        "likes": db.scalar(select(func.count()).where(VideoFavorite.video_id == v.id)),
        "track": {"id": track.id, "title": track.title, "artist": track.artist_text} if track else None,
        "album": {"id": album.id, "title": album.title} if album else None,
    }
    if v.youtube_id:
        out["url"] = f"https://www.youtube.com/watch?v={v.youtube_id}"
        return out
    path = _inside(v.file_path or "")
    folder = Path(v.file_path).parent.as_posix() if v.file_path else None
    out["folder"] = "" if folder == "." else folder  # in the video folder (library/video)
    out["file"] = Path(v.file_path).name if v.file_path else None
    out["exists"] = path is not None
    if path is not None:
        st = path.stat()
        out["size"], out["modified"] = st.st_size, datetime.fromtimestamp(st.st_mtime, UTC)
        out["probe"] = _probe(path)
    return out


# a video's sound browsers play (Chrome and the apps play none of AC-3, E-AC-3, DTS, TrueHD, MP2)
PLAYABLE_AUDIO = {"aac", "mp3", "opus", "vorbis", "flac"}
_audio_of: dict[str, tuple[str | None, str | None]] = {}  # file as it is now -> (audio codec, video codec)


def _codecs(path: Path, ident: str) -> tuple[str | None, str | None]:
    """(first audio codec, first video codec) of a file, read once while it stays the same."""
    if ident not in _audio_of:
        streams = _probe(path).get("streams") or []
        first = lambda kind: next((s["codec"] for s in streams if s["type"] == kind), None)  # noqa: E731
        if len(_audio_of) > 2000:
            _audio_of.clear()
        _audio_of[ident] = (first("audio"), first("video"))
    return _audio_of[ident]


@router.get("/videos/{video_id}/file")
def video_file(video_id: int, request: Request, _: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """The file itself, for <video> (seeking uses Range requests). One whose sound browsers don't
    play goes with its sound made AAC (transcode.respond_video): from the start while it is being
    made, so it plays at once (not sought in until it is done); a later position waits for it."""
    from .. import transcode

    video = db.get(Video, video_id)
    path = _inside(video.file_path) if video is not None and video.file_path else None
    if path is None:
        raise api_error(404, "not_found")
    if transcode.available():
        st = path.stat()
        ident = f"v{video_id}-{st.st_size}-{int(st.st_mtime)}"
        audio, picture = _codecs(path, ident)
        if audio is not None and audio not in PLAYABLE_AUDIO:
            rng = request.headers.get("range", "")
            follow = not rng or bool(re.fullmatch(r"bytes=0-", rng.strip()))
            res = transcode.respond_video(str(path), ident, picture == "hevc", follow)
            if res is not None:
                return res
    return FileResponse(path, media_type=VIDEO_TYPES.get(path.suffix.lower(), "application/octet-stream"))


# ---- video playlists (each person's own) ----
class VideoPlaylistIn(BaseModel):
    name: Name


class VideoIdsIn(BaseModel):
    video_ids: list[int] = Field(min_length=1, max_length=1000)


class EntryOrderIn(BaseModel):
    entry_ids: list[int]


def _own(db: Session, user: User, playlist_id: int) -> VideoPlaylist:
    playlist = db.get(VideoPlaylist, playlist_id)
    if playlist is None or playlist.user_id != user.id:
        raise api_error(404, "not_found")
    return playlist


DEFAULT_VIDEO_NAMES = {"ko": "기본 영상 재생목록", "en": "My video playlist"}


def _playlist_out(p: VideoPlaylist, count: int, thumb: str | None = None) -> dict:
    return {"id": p.id, "name": p.name, "count": count, "thumb": thumb, "is_default": p.is_default, "updated_at": p.updated_at}


@router.get("/video-playlists")
def video_playlists(user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    from .me import ensure_default

    ensure_default(db, VideoPlaylist, user, DEFAULT_VIDEO_NAMES)
    rows = db.execute(
        select(VideoPlaylist, func.count(VideoPlaylistItem.id))
        .outerjoin(VideoPlaylistItem, VideoPlaylistItem.playlist_id == VideoPlaylist.id)
        .where(VideoPlaylist.user_id == user.id)
        .group_by(VideoPlaylist.id)
        .order_by(VideoPlaylist.is_default.desc(), VideoPlaylist.updated_at.desc())
    ).all()
    # a picture for each: its first YouTube video's
    first = (
        select(VideoPlaylistItem.playlist_id, Video.youtube_id)
        .join(Video, Video.id == VideoPlaylistItem.video_id)
        .where(VideoPlaylistItem.playlist_id.in_([p.id for p, _ in rows]), Video.youtube_id.is_not(None))
        .order_by(VideoPlaylistItem.playlist_id, VideoPlaylistItem.position)
        .distinct(VideoPlaylistItem.playlist_id)
    )
    thumbs = dict(db.execute(first).all()) if rows else {}
    return {"items": [_playlist_out(p, n, thumbs.get(p.id)) for p, n in rows]}


@router.post("/video-playlists", status_code=201)
def create_video_playlist(body: VideoPlaylistIn, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    playlist = VideoPlaylist(user_id=user.id, name=body.name.strip())
    db.add(playlist)
    db.commit()
    return _playlist_out(playlist, 0)


@router.get("/video-playlists/{playlist_id}")
def video_playlist(playlist_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    playlist = _own(db, user, playlist_id)
    rows = db.execute(
        _listing(user.id, VideoPlaylistItem.id)
        .join(VideoPlaylistItem, VideoPlaylistItem.video_id == Video.id)
        .where(VideoPlaylistItem.playlist_id == playlist.id)
        .order_by(VideoPlaylistItem.position, VideoPlaylistItem.id)
    ).all()
    entries = [{"entry_id": r[-1], "video": list_item(r, user)} for r in rows]
    return {**_playlist_out(playlist, len(entries)), "entries": entries}


@router.patch("/video-playlists/{playlist_id}")
def rename_video_playlist(
    playlist_id: int, body: VideoPlaylistIn, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    playlist = _own(db, user, playlist_id)
    playlist.name = body.name.strip()
    db.commit()
    count = db.scalar(select(func.count()).where(VideoPlaylistItem.playlist_id == playlist.id))
    return _playlist_out(playlist, count)


@router.delete("/video-playlists/{playlist_id}", status_code=204)
def delete_video_playlist(playlist_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    playlist = _own(db, user, playlist_id)
    if playlist.is_default:
        raise api_error(400, "default_playlist")  # everyone keeps theirs
    db.delete(playlist)
    db.commit()


@router.post("/video-playlists/{playlist_id}/videos")
def add_to_video_playlist(
    playlist_id: int, body: VideoIdsIn, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    playlist = _own(db, user, playlist_id)
    """Adds the videos not in the list yet: {"added": n, "skipped": videos already there}."""
    added, skipped = _append_videos(db, playlist, body.video_ids)
    db.commit()
    return {"added": added, "skipped": skipped}


def _append_videos(db: Session, playlist: VideoPlaylist, video_ids: list[int]) -> tuple[int, int]:
    """Adds these videos at the end, those not in the list yet: (added, skipped)."""
    valid = set(db.scalars(select(Video.id).where(Video.id.in_(video_ids))))
    there = set(db.scalars(select(VideoPlaylistItem.video_id).where(VideoPlaylistItem.playlist_id == playlist.id)))
    position = db.scalar(
        select(func.coalesce(func.max(VideoPlaylistItem.position), -1)).where(VideoPlaylistItem.playlist_id == playlist.id)
    )
    added = skipped = 0
    for video_id in video_ids:
        if video_id not in valid:
            continue
        if video_id in there:
            skipped += 1
            continue
        there.add(video_id)
        position += 1
        added += 1
        db.add(VideoPlaylistItem(playlist_id=playlist.id, video_id=video_id, position=position))
    playlist.updated_at = func.now()
    return added, skipped


class VideoTransferIn(BaseModel):
    target_id: int
    entry_ids: list[int] | None = Field(None, max_length=20_000)  # None: every video of the list
    mode: Literal["copy", "move"] = "copy"


@router.post("/video-playlists/{playlist_id}/transfer")
def transfer_videos(
    playlist_id: int, body: VideoTransferIn, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    """Copies or moves videos of one of my video playlists into another: {"added", "skipped", "removed"}."""
    source, target = _own(db, user, playlist_id), _own(db, user, body.target_id)
    if source.id == target.id:
        raise api_error(400, "same_playlist")
    query = select(VideoPlaylistItem).where(VideoPlaylistItem.playlist_id == source.id).order_by(VideoPlaylistItem.position)
    if body.entry_ids is not None:
        query = query.where(VideoPlaylistItem.id.in_(body.entry_ids))
    items = list(db.scalars(query))
    added, skipped = _append_videos(db, target, [i.video_id for i in items])
    removed = 0
    if body.mode == "move" and items:
        removed = db.execute(delete(VideoPlaylistItem).where(VideoPlaylistItem.id.in_([i.id for i in items]))).rowcount
        source.updated_at = func.now()
    db.commit()
    return {"added": added, "skipped": skipped, "removed": removed}


@router.delete("/video-playlists/{playlist_id}/videos/{entry_id}", status_code=204)
def remove_from_video_playlist(
    playlist_id: int, entry_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    playlist = _own(db, user, playlist_id)
    db.execute(delete(VideoPlaylistItem).where(VideoPlaylistItem.id == entry_id, VideoPlaylistItem.playlist_id == playlist.id))
    playlist.updated_at = func.now()
    db.commit()


@router.put("/video-playlists/{playlist_id}/order", status_code=204)
def reorder_video_playlist(
    playlist_id: int, body: EntryOrderIn, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    playlist = _own(db, user, playlist_id)
    entries = {e.id: e for e in db.scalars(select(VideoPlaylistItem).where(VideoPlaylistItem.playlist_id == playlist.id))}
    if set(body.entry_ids) != set(entries) or len(body.entry_ids) != len(entries):
        raise api_error(400, "invalid_order")
    for position, entry_id in enumerate(body.entry_ids):
        entries[entry_id].position = position
    playlist.updated_at = func.now()
    db.commit()
