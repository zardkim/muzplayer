"""YouTube for album/song videos: search (Data API, needs the key an admin sets in the app) and checking a picked
or pasted video (oEmbed, no key). The key goes in a header, never in a URL or the logs."""

import html
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from . import appconf

log = logging.getLogger(__name__)

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
OEMBED_URL = "https://www.youtube.com/oembed"
TIMEOUT = 15
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
# watch?v=, youtu.be/, shorts/, embed/, live/, music.youtube.com
URL_ID = re.compile(r"(?:v=|youtu\.be/|/shorts/|/embed/|/live/)([A-Za-z0-9_-]{11})")


class YoutubeError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def configured() -> bool:
    return bool(appconf.get("youtube_api_key"))


def video_id(text: str) -> str | None:
    """The 11-character id from a YouTube link (or the id itself)."""
    text = text.strip()
    if VIDEO_ID.match(text):
        return text
    m = URL_ID.search(text)
    return m.group(1) if m else None


def _get(url: str, params: dict, key: bool) -> dict:
    headers = {"Accept": "application/json"}
    if key:
        headers["x-goog-api-key"] = appconf.get("youtube_api_key")
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:  # noqa: S310 - fixed API hosts
            return json.loads(res.read())
    except urllib.error.HTTPError as exc:
        if url == OEMBED_URL:
            # 400/404: no such video (or private); 401/403: its owner turned embedding off
            if exc.code in (401, 403):
                raise YoutubeError("video_not_embeddable") from None
            if exc.code in (400, 404):
                raise YoutubeError("video_not_found") from None
            raise YoutubeError("youtube_rate" if exc.code == 429 else "youtube_unreachable") from None
        try:
            body = exc.read(4000).decode("utf-8", "replace")
        except OSError:
            body = ""
        log.warning("youtube search: %s %s", exc.code, body[:400])
        raise YoutubeError(api_error_code(exc.code, body)) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise YoutubeError("youtube_unreachable") from None


# Google's reasons (error.errors[].reason, error.details[].reason) -> what the person is told
_REASONS = [
    ("youtube_quota", {"quotaexceeded", "dailylimitexceeded", "dailylimitexceededunreg"}),
    ("youtube_rate", {"ratelimitexceeded", "userratelimitexceeded", "rate_limit_exceeded"}),
    ("youtube_api_disabled", {"accessnotconfigured", "service_disabled", "api_key_service_blocked"}),
    ("youtube_key_restricted", {"iprefererblocked", "api_key_http_referrer_blocked", "api_key_ip_address_blocked", "api_key_android_app_blocked", "api_key_ios_app_blocked"}),
    ("youtube_unauthorized", {"keyinvalid", "api_key_invalid", "keyexpired", "api_key_expired", "unauthorized", "autherror"}),
]


def api_error_code(status: int, body: str) -> str:
    """The error code for a failed Data API call, from the reason Google gives (else from the status)."""
    reasons: set[str] = set()
    try:
        err = json.loads(body).get("error", {})
        reasons |= {str(e.get("reason", "")).casefold() for e in err.get("errors") or [] if isinstance(e, dict)}
        reasons |= {str(d.get("reason", "")).casefold() for d in err.get("details") or [] if isinstance(d, dict)}
    except (ValueError, AttributeError):
        pass
    for code, names in _REASONS:
        if reasons & names:
            return code
    if status == 429:
        return "youtube_rate"
    if status in (400, 401):
        return "youtube_unauthorized"
    if status == 403:
        return "youtube_forbidden"
    return "youtube_unreachable" if status >= 500 else "youtube_failed"


def _seconds(iso: str) -> int | None:
    """PT4M13S -> 253."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def search(q: str) -> list[dict]:
    """Up to 50 videos (the most one call gives) that can be played on other sites. Costs 101 of the
    10,000 daily units, whatever the number."""
    vid = video_id(q) if "youtu" in q.casefold() else None
    if vid:  # a pasted link: that video, checked without the key (no search, no quota)
        info = check(vid)
        return [{"youtube_id": vid, "title": info["title"] or vid, "channel": info["channel"], "published_at": None, "duration": None}]
    if not configured():
        raise YoutubeError("youtube_not_configured")
    data = _get(
        SEARCH_URL,
        {"part": "snippet", "type": "video", "videoEmbeddable": "true", "maxResults": 50, "q": q, "regionCode": "KR"},
        key=True,
    )
    items = [i for i in data.get("items", []) if i.get("id", {}).get("videoId")]
    ids = [i["id"]["videoId"] for i in items]
    durations: dict[str, int | None] = {}
    if ids:
        details = _get(VIDEOS_URL, {"part": "contentDetails", "id": ",".join(ids)}, key=True)
        durations = {d["id"]: _seconds(d.get("contentDetails", {}).get("duration", "")) for d in details.get("items", [])}
    out = []
    for item in items:
        snippet = item.get("snippet", {})
        vid = item["id"]["videoId"]
        out.append(
            {
                "youtube_id": vid,
                "title": html.unescape(snippet.get("title", "")),  # the API escapes &, ' and "
                "channel": html.unescape(snippet.get("channelTitle", "")),
                "published_at": snippet.get("publishedAt"),
                "duration": durations.get(vid),
            }
        )
    return out


def check(youtube_id: str) -> dict:
    """Title and channel of one video, which must exist and allow embedding."""
    data = _get(OEMBED_URL, {"url": f"https://www.youtube.com/watch?v={youtube_id}", "format": "json"}, key=False)
    return {"title": str(data.get("title", ""))[:500], "channel": str(data.get("author_name", ""))[:200]}
