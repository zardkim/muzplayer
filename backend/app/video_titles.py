"""A YouTube video's title read as its singer and song: "[MV] 아이유(IU) - 밤편지" -> ("아이유(IU)", "밤편지").

split() is what extraction tags a song with (extract.py); search_terms() what linking a video to its
song searches the library for (api/videos.py): the singer's one name and the song's own title first,
then fewer words, since a song is found only when every word of the search is in it.
"""

import re
import unicodedata

# [MV], (Official Video), 【Lyric Video】 and the like
_NOISE = re.compile(
    r"\s*[\[(【（](?:[^\])】）]*?\b(?:mv|m/v|official|music video|lyric[s]?|audio|teaser|4k|hd|live clip|performance video|special clip|visualizer)\b[^\])】）]*)[\])】）]\s*",
    re.I,
)
_TRAILER = re.compile(r"\s*(?:\||｜)\s*.*$|\s+/\s+.*$")  # "Title | Channel" or "Title / 가사" (not the "/" of "M/V")
_DASH = re.compile(r"^(.+?)\s+[-–—_]\s+(.+)$")  # "Singer - Song" ("_" too: "Singer _ Song")
# BTS (방탄소년단) 'Dynamite', 아이유 「Love wins all」
_QUOTED = re.compile(r"""^(.+?)\s*['‘’"“「『]([^'‘’"“”」』]+)['’"”」』]\s*(.*)$""")
_BRACKET = re.compile(r"\s*[(\[【（〔][^)\]】）〕]*[)\]】）〕]")
# what follows a song's title and is not part of it: the drama it is from, a feat., a version
_TAIL = re.compile(
    r"\s+(?:(?:\S+\s+){0,4}\S*\s*O\.?S\.?T\.?(?:\s*(?:part|pt)\.?\s*\d+)?|(?:feat|ft|with)\.?\s+.*|(?:live|acoustic|remix|inst\.?|instrumental)(?:\s+ver(?:sion|\.)?)?)\s*$",
    re.I,
)
_HANGUL = re.compile(r"[가-힣]")
# not the song: a fancam, a stage mix, a resolution
_EXTRA = re.compile(r"(?<!\S)(?:직캠|세로\s*직캠|가로\s*직캠|fan\s*cam|fancam|교차편집|stage\s+mix|4k|8k|1080p|60fps|hd)(?!\S)", re.I)
# "IVE 아이브": a name written twice, in Latin letters then Hangul (or the other way)
_TWICE = re.compile(r"^([A-Za-z][A-Za-z0-9 .&'!-]*?)\s+([가-힣][가-힣0-9 ]*)$|^([가-힣][가-힣0-9 ]*?)\s+([A-Za-z][A-Za-z0-9 .&'!-]*)$")


def _unquote(song: str) -> str:
    """'퀸카 (Queencard)' -> 퀸카 (Queencard): the quotes around a whole song title."""
    m = re.match(r"""^['‘’"“「『](.+?)['’"”」』](.*)$""", song)
    return " ".join(f"{m.group(1)} {m.group(2)}".split()) if m else song


def _last_brackets(name: str) -> tuple[str, str] | None:
    """("(여자)아이들", "(G)I-DLE") of "(여자)아이들((G)I-DLE)": the name and what is in its last
    brackets, which may hold brackets of their own."""
    if not name.endswith((")", "）")):
        return None
    depth = 0
    for i in range(len(name) - 1, -1, -1):
        depth += name[i] in ")）"
        depth -= name[i] in "(（"
        if depth == 0:
            outside, inside = name[:i].strip(), name[i + 1 : -1].strip()
            return (outside, inside) if outside and inside else None
    return None


def split(title: str, channel: str = "") -> tuple[str, str]:
    """(singer, song) from a video's title; the singer is the channel's name when the title has none
    ("Topic", "VEVO" and "Official" taken off it)."""
    t = unicodedata.normalize("NFC", title or "")
    t = _NOISE.sub(" ", t)
    t = re.sub(r"^\s*\[[^\]]*\]\s*", "", t)  # a leading [tag] of any kind ([STATION], [Special])
    t = re.sub(r"\s+(?:official\s+)?(?:m/?v|music video|lyric video|performance video)(?=\s|$)", "", t, flags=re.I)  # a bare "Official MV"
    t = _TRAILER.sub("", t) if " - " in t.split("|")[0] else t
    t = " ".join(t.split()).strip(" -–")
    m = _DASH.match(t)
    if m:
        return m.group(1).strip(), _unquote(m.group(2).strip())
    m = _QUOTED.match(t)
    if m:
        return m.group(1).strip(), " ".join(f"{m.group(2)} {m.group(3)}".split())
    artist = re.sub(r"\s*(?:-\s*Topic|VEVO|Official)$", "", channel or "", flags=re.I).strip()
    return artist, t


def singer_names(artist: str) -> list[str]:
    """The names a singer goes by in a title: "DAVICHI(다비치)" -> ["DAVICHI", "다비치"]; of several
    singers ("A & B", "A, B", "A x B", "A feat. B") the first one's."""
    first = re.split(r"\s+(?:&|x|X|×|feat\.?|ft\.?|with)\s+|\s*,\s*", artist.strip(), maxsplit=1)[0]
    names = [first]
    pair = _last_brackets(first)
    m = _TWICE.match(first)
    if pair:
        names = list(pair)
    elif m:
        names = [g for g in m.groups() if g]
    return [n for n in dict.fromkeys(n.strip() for n in names) if n]


def song_core(song: str) -> str:
    """The song's own title: "이 사랑 (This Love) 태양의 후예 OST" -> "이 사랑", "Hype Boy (feat. X)" ->
    "Hype Boy" (what is in brackets, and a drama's OST, a feat. or a version after it, left out)."""
    t = _EXTRA.sub(" ", song).strip()
    m = _BRACKET.search(t)
    if m and m.start() > 0:  # the title before its first brackets ("(여자)아이들" keeps its own)
        t = t[: m.start()]
    t = _BRACKET.sub(" ", t) if _BRACKET.sub("", t).strip() else t
    for _ in range(2):
        cut = _TAIL.sub("", t)
        if not cut.strip():
            break
        t = cut
    return " ".join(t.split())


def search_terms(title: str, channel: str = "") -> dict:
    """What linking a video to its song searches for: {"artist", "title"} as read from the video's
    title, and "queries", most precise first (the singer's name, Hangul first, with the song; the
    song alone; the singer alone)."""
    artist, song = split(title, channel)
    names = singer_names(artist) if artist else []
    singer = next((n for n in names if _HANGUL.search(n)), names[0] if names else "")
    core = song_core(song) or song
    queries = [f"{singer} {core}", core, f"{singer} {song}", singer] if singer else [core, song]
    return {"artist": artist, "title": core, "queries": [q for q in dict.fromkeys(" ".join(q.split()) for q in queries) if q]}
