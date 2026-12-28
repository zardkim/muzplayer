"""The search index: what search matches against, worked out when the library is scanned.

Each song, album and artist keeps one `search_text` (with a trigram index) holding its words in a
form that forgives how people type:

  - width, case, accents of form and punctuation ignored ("Don't" = "dont", "ＩＵ" = "iu");
  - each field also without its spaces ("밤 편지" is found by "밤편지");
  - the initial consonants of its Korean ("ㅂㅍㅈ" finds "밤편지", "ㅇㅇㅇ" finds "아이유").

A query matches when every word of it is found (in any order, in any field: "아이유 밤편지").

An artist's also holds its other names (artist_aliases.py: 머라이어 캐리 for Mariah Carey) and the
names merged into it (merge.py). Songs and albums are found through their artist too: a word missing
from their own text may be in their artist's ("머라이어 hero"), so those names need no copy in them.

Songs get theirs when a scan files them (scanner._classify), albums and artists after each scan.
When the way the index is built changes (SEARCH_VERSION), the next start or scan builds it again
for everything (rebuild); an admin can ask for that too.
"""

import logging
import re
import threading
import unicodedata

from sqlalchemy import ColumnElement, Integer, any_, bindparam, false, func, or_, select, update
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from . import artist_links
from .models import Album, Artist, LibraryState, NameAlias, Track

log = logging.getLogger(__name__)

SEARCH_VERSION = 1
MAX_WORDS = 8
BATCH = 2000
_NOT_WORD = re.compile(r"[^\w]+|_")  # punctuation and spaces (\w keeps letters of every script and digits)
_APOSTROPHE = re.compile(r"['\u2019`\u00b4]")  # inside a word: "don't" is "dont"
# the 19 initial consonants of a Hangul syllable, as typed (compatibility jamo)
_CHOSEONG = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"


def norm(text: str | None) -> str:
    """Words as compared: NFKC, case-folded, apostrophes dropped, other punctuation as spaces."""
    text = _APOSTROPHE.sub("", unicodedata.normalize("NFKC", text or "").casefold())
    return " ".join(_NOT_WORD.sub(" ", text).split())


def script(name: str) -> str:
    """Hangul, Latin or other. A name in brackets in the other script is the same one written again
    ("태연 (TAEYEON)"); in the same script it is another one: the group, the site ("태연 (소녀시대)")."""
    if re.search(r"[가-힣]", name):
        return "hangul"
    return "latin" if re.search(r"[A-Za-z]", name) else "other"


def initials(text: str | None) -> str:
    """The initial consonants of the Korean syllables in text ("밤편지 (Live)" -> "ㅂㅍㅈ")."""
    out = []
    for ch in unicodedata.normalize("NFC", text or ""):
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            out.append(_CHOSEONG[code // 588])
    return "".join(out)


def index_text(*fields: str | None) -> str:
    """The search_text for these fields (a song: title, artists, album)."""
    parts: dict[str, None] = {}
    for field in fields:
        words = norm(field)
        if not words:
            continue
        parts[words] = None
        parts[words.replace(" ", "")] = None
        first = initials(field)
        if len(first) > 1:
            parts[norm(first)] = None  # through norm too: NFKC turns ㅂ into its conjoining form
    return " ".join(parts)[:4000]


def _escape(word: str) -> str:
    return word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def matches(column, q: str, artist=None, db: Session | None = None) -> list[ColumnElement[bool]]:
    """Conditions for a query: each of its words somewhere in the column's search_text, or (with
    `artist`, a song's or album's artist id column, and `db`) among the other names of its artist.
    Only artists with other names (looked up, or merged into them) are asked for: the others' name
    is in the song's or album's own text already. Their ids go in as one array (= ANY: the indexes
    still serve), not one parameter each: a short word ("이") may match tens of thousands of artists,
    past the 65535 parameters a query can have."""
    words = list(dict.fromkeys(norm(q).split()))[:MAX_WORDS]
    if not words:  # only punctuation ("!!!"): nothing matches, rather than everything
        return [false()]
    out = []
    for w in words:
        pattern = f"%{_escape(w)}%"
        ids = list(db.scalars(select(Artist.id).where(Artist.search_text.like(pattern), _has_other_names()))) if artist is not None and db is not None else []
        out.append(or_(column.like(pattern), artist == any_(bindparam(None, ids, type_=ARRAY(Integer)))) if ids else column.like(pattern))
    return out


def _has_other_names():
    merged = select(NameAlias.target).where(NameAlias.kind == "artist")
    return or_(func.coalesce(func.json_array_length(Artist.aliases), 0) > 0, Artist.name.in_(merged))


# ---- building it ----
_rebuild_lock = threading.Lock()


def index_albums_artists(db: Session, albums: set[int] | None = None, artists: set[int] | None = None) -> None:
    """Albums and artists (a few thousand rows: done whole after each scan or merge), or only these
    (a folder's metadata refreshed)."""
    from . import appconf  # (appconf reads files only; imported here to keep this module's imports light)

    bugs_names = appconf.get("artist_names") != "tag"
    names = {}
    shown: dict[int, str] = {}  # the name the app shows: Bugs' (bugs_artists) or the tag's
    others: dict[int, list[str]] = {}
    who = select(Artist.id, Artist.name, Artist.aliases, Artist.display_name)
    if artists is not None:
        who = who.where(Artist.id.in_(list(artists)))
    for artist_id, name, aliases, display in db.execute(who):
        names[artist_id] = name
        shown[artist_id] = (display if bugs_names and display else name)
        others[artist_id] = [a["name"] for a in aliases or [] if not a.get("hidden")] + ([display] if display and display != name else [])
    merged: dict[str, list[str]] = {}
    for old, target in db.execute(select(NameAlias.name, NameAlias.target).where(NameAlias.kind == "artist")):
        merged.setdefault(target, []).append(old)
    rows = []
    for artist_id, name in names.items():
        sort_name, sort_own = artist_links.sort_keys(shown[artist_id], others[artist_id] + [name])
        rows.append({"id": artist_id, "search_text": index_text(name, *others[artist_id], *merged.get(name, [])), "sort_name": sort_name, "sort_own": sort_own})
    _write_artists(db, rows, artists)
    which = select(Album.id, Album.title, Album.album_artist_id)
    if albums is not None:
        which = which.where(Album.id.in_(list(albums)))
    rows = [
        {"id": album_id, "search_text": index_text(title, names.get(artist_id), shown.get(artist_id) if shown.get(artist_id) != names.get(artist_id) else None)}
        for album_id, title, artist_id in db.execute(which)
    ]
    _write(db, Album, rows, albums)


def _write_artists(db: Session, rows: list[dict], only: set[int] | None = None) -> None:
    """Artists whose text or sort keys changed."""
    query = select(Artist.id, Artist.search_text, Artist.sort_name, Artist.sort_own)
    if only is not None:
        query = query.where(Artist.id.in_(list(only)))
    current = {r[0]: r[1:] for r in db.execute(query)}
    changed = [r for r in rows if current.get(r["id"]) != (r["search_text"], r["sort_name"], r["sort_own"])]
    for i in range(0, len(changed), BATCH):
        db.execute(update(Artist), changed[i : i + BATCH])


def _write(db: Session, model, rows: list[dict], only: set[int] | None = None) -> None:
    """Only the rows whose text changed (an UPDATE per row costs on a NAS)."""
    query = select(model.id, model.search_text)
    if only is not None:
        query = query.where(model.id.in_(list(only)))
    current = dict(db.execute(query).all())
    changed = [r for r in rows if current.get(r["id"]) != r["search_text"]]
    for i in range(0, len(changed), BATCH):
        db.execute(update(model), changed[i : i + BATCH])


def index_tracks(db: Session) -> int:
    """Every song again (after SEARCH_VERSION changed). Returns how many changed."""
    albums = dict(db.execute(select(Album.id, Album.title)).all())
    done = 0
    last = 0
    while True:
        rows = db.execute(
            select(Track.id, Track.title, Track.artist_text, Track.album_id, Track.search_text)
            .where(Track.id > last).order_by(Track.id).limit(BATCH)
        ).all()
        if not rows:
            return done
        changed = [
            {"id": i, "search_text": text}
            for i, title, artist, album_id, old in rows
            if (text := index_text(title, artist, albums.get(album_id))) != old
        ]
        if changed:
            db.execute(update(Track), changed)
        db.commit()
        done += len(changed)
        last = rows[-1][0]


def outdated(db: Session) -> bool:
    return (db.scalar(select(LibraryState.search_version)) or 0) != SEARCH_VERSION


def rebuild(db: Session) -> None:
    """The whole index, when it is out of date. Run with the scan lock held (by the scan, or by
    rebuild_in_background), so songs are not being filed meanwhile."""
    if not outdated(db) or not _rebuild_lock.acquire(blocking=False):
        return
    try:
        log.info("building the search index")
        index_albums_artists(db)  # first: a few seconds, and album/artist search needs it
        db.commit()
        n = index_tracks(db)
        db.execute(update(LibraryState).values(search_version=SEARCH_VERSION, version=LibraryState.version + 1))
        db.commit()
        log.info("search index built (%d songs changed)", n)
    finally:
        _rebuild_lock.release()


def rebuild_in_background() -> None:
    """At startup: an update that changed the index builds it now rather than at the next scan
    (scans may be hours apart). Waits its turn if a scan is running; that scan builds it anyway."""
    from .db import SessionLocal
    from .scanner import scan_lock

    def run() -> None:
        with SessionLocal() as db:
            if not outdated(db):
                return
        lock = scan_lock()
        if not lock.acquire(blocking=False):
            return
        try:
            with SessionLocal() as db:
                rebuild(db)
        except Exception:
            log.exception("building the search index failed")
        finally:
            lock.release()

    threading.Thread(target=run, daemon=True, name="search-index").start()
