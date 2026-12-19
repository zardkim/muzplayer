"""The genres: one name per genre, however the tags spell it.

Tags spell a genre many ways, after where they came from (docs/genres.md):
- Melon: "발라드, 댄스, R&B/Soul"; Bugs' genres "발라드, 댄스/팝, 알앤비/소울" and its styles "팝 > 발라드 (Ballad)";
  Genie "발라드 / 가요" (style / region); Apple Music "K-Pop, 팝"; old MP3s "Rap / Hip-hop", "R&B / Soul";
- several in one tag, joined by "," or ";" (taggers such as eztag write a site's list that way).
A tag is split into its genres (first: the one shown first) and each is filed under one of GENRES,
by ALIASES. A name these don't know becomes a genre of its own, as tagged (an admin can merge it,
merge.py). JUNK isn't a genre (chart names, site addresses, "Other") and K-Pop isn't kept: it says
where a song is from, not what it is.

Shown as "팝(Pop)" in Korean and "Pop(팝)" in English (frontend genreNames.ts keeps the same names).
"""
import re
import unicodedata

# (slug, English, Korean); the order is the genres' id order (a library's usual sizes)
GENRES: list[tuple[str, str, str]] = [
    ("ballad", "Ballad", "발라드"),
    ("dance", "Dance", "댄스"),
    ("pop", "Pop", "팝"),
    ("rock", "Rock", "록"),
    ("ost", "OST", "OST"),
    ("hiphop", "Hip-Hop", "힙합"),
    ("rnb", "R&B", "알앤비"),
    ("trot", "Trot", "트로트"),
    ("folk", "Folk", "포크"),
    ("ccm", "CCM", "CCM"),
    ("newage", "New Age", "뉴에이지"),
    ("electronic", "Electronic", "일렉트로닉"),
    ("indie", "Indie", "인디"),
    ("carol", "Carol", "캐롤"),
    ("classical", "Classical", "클래식"),
    ("metal", "Metal", "메탈"),
    ("country", "Country", "컨트리"),
    ("jpop", "J-Pop", "제이팝"),
    ("jazz", "Jazz", "재즈"),
    ("spoken", "Spoken Word", "낭독"),
    ("blues", "Blues", "블루스"),
    ("kids", "Kids", "동요"),
    ("gugak", "Gugak", "국악"),
    ("world", "World", "월드뮤직"),
    ("reggae", "Reggae", "레게"),
    ("latin", "Latin", "라틴"),
    ("soundclip", "Sound Clip", "사운드 클립"),
]
BY_SLUG = {s: (en, ko, i + 1) for i, (s, en, ko) in enumerate(GENRES)}
BY_NAME = {en: s for s, en, _ in GENRES}
NOT_FIRST = {"ost"}  # what a song is for, not what it is: shown first only when it is the only one

ALIASES: dict[str, list[str]] = {
    "ballad": ["발라드", "ballad", "ballade", "balled", "power ballad", "락 발라드", "rock ballad", "락&발라드"],
    "dance": ["dance", "댄스", "댄스/팝", "dance/pop", "dance pop", "댄스 팝", "club", "클럽/댄스", "club/dance",
              "disco", "디스코", "eurodance", "유로 댄스", "틴 팝", "teen pop", "버블 검", "bubblegum", "dan"],
    "pop": ["pop", "팝", "pop/dance", "adult contemporary", "어덜트 컨템포러리", "adult", "instrumental pop", "indie pop",
            "인디 팝", "인디팝", "팝 락", "pop rock", "소프트 록", "소프트 락", "soft rock", "스탠다드 팝", "standard pop",
            "재즈 팝", "jazz pop", "general pop vocal", "vocal", "pop female singer-songwriter", "얼터너티브 팝",
            "alternative pop", "electro-pop", "electropop", "포크 팝", "folk pop", "어쿠스틱", "acoustic", "new acoustic",
            "소울 팝", "soul pop", "top 40", "oldies", "singer-songwriter", "싱어송라이터", "duet", "a cappella", "아카펠라",
            "new wave", "뉴 웨이브", "브릿 팝", "britpop", "pop(국내)", "поп-музыка"],
    "rock": ["rock", "록", "락", "록/메탈", "락/메탈", "rock/metal", "hard rock", "하드록", "rock & roll", "락앤롤",
             "alternative", "얼터너티브", "alternative rock", "alt. rock", "general alternative rock", "모던 락",
             "modern rock", "인디 락", "indie rock", "인디 록", "punk", "punk rock", "펑크", "hardcore", "psychedelic",
             "classic rock", "folk-rock", "포크 락", "블루스 락", "electronic rock", "앨범 락", "댄스 락/파티 락", "k-rock",
             "한국 록", "symphonic rock cover", "country/rock", "rock/blues", "rock/alternative", "일렉트로락/인디일렉트로닉"],
    "metal": ["metal", "메탈", "heavy metal", "power metal", "heavy power metal", "hair metal", "팝메탈/la메탈"],
    "hiphop": ["hip-hop", "hip hop", "힙합", "rap", "랩", "랩/힙합", "힙합/랩", "rap/hip-hop", "rap/hip-hap", "rap/hip",
               "rap / hip-hops", "한국 힙합", "팝랩", "팝-랩", "pop-rap", "인디힙합", "렙,힙합", "rap/urban"],
    "rnb": ["r&b", "rnb", "알앤비", "r&b/soul", "알앤비/소울", "r&b/소울", "soul", "rhythm & blues", "알앤비/어반",
            "r&b/어반", "urban", "어반", "soul and r&b", "네오 소울", "neo soul", "힙합소울", "hip-hop soul", "rhythmic soul",
            "훵크", "funk", "r&b/hip-hop", "알앤비/힙합", "r&b/hip-hop/soul"],
    "indie": ["indie", "인디", "인디음악", "인디뮤직"],
    "folk": ["folk", "포크", "포크/어쿠스틱", "포크/블루스", "folk/acoustic", "포크/컨트리", "인디포크", "folklore", "k-pop folk"],
    "trot": ["trot", "트로트", "성인가요", "성인가요/트로트", "전통음악"],
    "electronic": ["electronic", "electronica", "일렉트로닉", "일렉트로니카", "electro", "house", "하우스", "techno", "테크노",
                   "dubstep", "일렉트로닉 팝", "electronic pop", "progressive house", "progressive electronic",
                   "ambient electronica", "acid", "정글/드럼앤베이스", "시부야", "dance/electronic", "booty bass", "리믹스",
                   "ambient"],
    "ost": ["ost", "soundtrack", "soundtracks", "drama", "드라마", "드라마음악", "국내드라마", "국내드라마음악", "한국 드라마",
            "tv 드라마", "tv 시리즈", "tv show", "domestic drama", "korean movie", "foreign movie", "외국 영화", "국외영화",
            "국내영화", "영화", "영화음악", "movie", "general film music", "score", "anime", "애니메이션", "외국 애니메이션",
            "한국 만화", "카툰/코믹스", "tv 애니메이션", "game", "한국 게임", "musical", "뮤지컬", "로맨스", "액션", "광고 음악",
            "general tv music", "음악", "소드 아트 온라인"],
    "ccm": ["ccm", "contemporary christian", "contemporary christian music", "국내ccm", "국외ccm", "praise & worship",
            "워십", "worship", "christian worship", "christian", "christian rock", "gospel", "christian & gospel", "찬송가",
            "religious", "종교음악"],
    "carol": ["carol", "캐롤", "christmas", "크리스마스", "holiday", "홀리데이", "carol song", "dance & carol", "크리스마스: 팝"],
    "kids": ["kids", "동요", "children's song", "children's music", "어린이"],
    "jazz": ["jazz", "재즈", "smooth jazz", "big band", "보사노바", "애시드 재즈", "jazz+funk", "lounge"],
    "blues": ["blues", "블루스"],
    "country": ["country", "컨트리", "pop/country"],
    "classical": ["classical", "클래식", "opera", "오페라", "crossover", "크로스오버", "클래식 크로스오버",
                  "general classical crossover", "classical solo instrumental", "general classical", "neo-classic",
                  "네오 클래시컬", "neo-classical", "vocal/choral", "cello"],
    "newage": ["new age", "뉴에이지", "general new age", "instrumental", "연주곡", "solo instrumental", "솔로 연주",
               "solo instrumenta", "ginstrumental", "contemporary instrumental", "컨템포러리 연주", "contemporary instrumenta",
               "electronic instrumental", "일렉트로닉 연주", "piano", "piano solo", "solo piano", "smooth piano",
               "easy listening", "이지 리스닝", "general easy listening", "healing", "힐링", "meditative", "environmental",
               "solo instr"],
    "gugak": ["gugak", "국악", "korean classical/art music"],
    "world": ["world", "월드뮤직", "월드 뮤직", "ethnic", "samba", "tango", "aziatische muziek", "asian music", "asian"],
    "latin": ["latin", "라틴", "latino", "라틴 팝", "pop latino"],
    "reggae": ["reggae", "레게"],
    "jpop": ["j-pop", "jpop", "제이팝"],
    "spoken": ["spoken word", "낭독", "詩낭송", "podcast"],
    "soundclip": ["sound clip", "사운드 클립"],
}
# not genres: where a song is from (K-Pop), lists and charts, "nothing", a tagger's leftovers
JUNK = [
    "k-pop", "kpop", "케이팝", "가요", "korean pop", "hàn quốc", "other", "various", "chart hit's", "top 100", "charts",
    "hot 100", "misc", "data", "unknown", "unknown genre", "기타", "멜론차", "live", "hit single", "7080", "일반음질",
    "national anthem", "rjunt", "blu", "genre",
]


def key(text: str) -> str:
    """What two spellings share: width, case, spaces, dots, dashes and "&"/"and" ignored."""
    text = unicodedata.normalize("NFKC", text).casefold().replace("&", "and")
    return re.sub(r"[\s\-_.'’/]", "", text)


_KNOWN = {key(n): slug for slug, names in ALIASES.items() for n in names} | {key(en): s for s, en, _ in GENRES}
_JUNK = {key(n) for n in JUNK}
_SKIP = object()


def _clean(text: str) -> str:
    text = text.replace("\ufeff", "").strip()
    text = re.sub(r"\s*/?\s*by:.*$", "", text)  # an uploader's mark: "Rap / Hip-hop / by:..."
    return text.strip(" /")


def _one(text: str) -> str | object | None:
    """The slug of one name, _SKIP when it isn't a genre, None when unknown."""
    k = key(text)
    if not k or k in _JUNK or re.search(r"www\.|\.(com|net|cn|kr)\b", text, re.I) or not any(c.isalpha() for c in text):
        return _SKIP
    return _KNOWN.get(k)


def _piece(text: str) -> list[str | object]:
    """One part of a tag: its genres (slugs), or the text itself when nothing knows it."""
    text = _clean(text)
    one = _one(text)
    if one is not None:
        return [one]
    m = re.match(r"^(.*?)\s*\(([^)]*)\)$", text)  # "팝 (Pop)", "발라드(Ballad)"
    if m:
        for part in (m[1], m[2]):
            if (one := _one(part)) is not None:
                return [one]
    if ">" in text:  # a Bugs style "팝 > 댄스 팝 (Dance Pop)": the most detailed one known
        for part in reversed([p.strip() for p in text.split(">") if p.strip()]):
            part = re.sub(r"\s*\([^)]*\)$", "", part)
            if (one := _one(part)) is not None:
                return [one]
    if "/" in text:  # "Pop / Hip-Hop / R&B", Genie's "발라드 / 가요"
        found = [one for part in re.split(r"\s*/\s*", text) if part.strip() and (one := _one(part)) is not None]
        if found:
            return found
    return [text[:200]]


def names(tag: str, aliases: dict[str, str] | None = None) -> list[str]:
    """The genres a tag value stands for, in order (the one to show first first): GENRES' English
    names, or names as tagged for what isn't known. `aliases`: merged names (merge.py), as tagged ->
    the name filed under."""
    aliases = aliases or {}
    tag = aliases.get(tag, tag)
    whole = _piece(tag) if _one(_clean(tag)) is not None else None
    found: list[str | object] = whole or [x for part in re.split(r"\s*[,;|]\s*", tag) if part.strip() for x in _piece(aliases.get(part.strip(), part))]
    out: list[str] = []
    for x in found:
        if x is _SKIP:
            continue
        name = BY_SLUG[x][0] if x in BY_SLUG else aliases.get(x, x)
        if name and name not in out:
            out.append(name)
    first = [n for n in out if BY_NAME.get(n) not in NOT_FIRST]
    return first + [n for n in out if n not in first]


def info(name: str) -> tuple[str | None, str | None, int | None]:
    """(slug, Korean name, sort) of one of GENRES by its English name, else Nones."""
    slug = BY_NAME.get(name)
    return (slug, BY_SLUG[slug][1], BY_SLUG[slug][2]) if slug else (None, None, None)
