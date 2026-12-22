"""Remote control over HTTP and WebSocket (remote.py holds the connected devices).

A player session opens the WebSocket as itself (the usual session cookie) and says which device
it is. Anything else signed in as the same person can then see those devices and their state, and
send one a command with a plain POST: an assistant, a script, a phone that is not the one playing.

The command is delivered over the device's own socket and waited on for a moment, so the answer
says whether the device took it (and why not), not only that it was sent.
"""

import json
import logging
import time
import uuid
from contextlib import suppress

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import remote
from ..db import SessionLocal, get_db
from ..models import Track, User
from ..remote import STATE_MAX_BYTES, now
from ..security import COOKIE_NAME, api_error, current_user, session_user
from .library import track_out, track_query

log = logging.getLogger(__name__)

router = APIRouter()

DEVICE_ID_PATTERN = r"^[A-Za-z0-9._-]{1,64}$"
WS_CLOSE_UNAUTHORIZED = 4401
WS_CLOSE_TOO_BIG = 4409
WS_CLOSE_REPLACED = 4000  # the same device id opened a new socket (the app does not retry this one)

# what a device can be asked to do; frontend/src/remote.ts runs them against stores/player.ts
COMMANDS = {
    "play",
    "pause",
    "toggle",
    "next",
    "prev",
    "seek",
    "volume",
    "shuffle",
    "repeat",
    "play_track",
    "play_album",
    "play_playlist",
    "play_station",
    "play_tracks",
    "play_search",  # found here (the library's search, best first) and sent on as play_tracks
    "play_book",
}
# the argument each of those cannot do without (the rest are optional and checked by the app)
NEEDS: dict[str, tuple[str, ...]] = {
    "seek": ("seconds",),
    "volume": ("volume",),
    "play_track": ("track_id",),
    "play_album": ("album_id",),
    "play_playlist": ("playlist_id",),
    "play_station": ("station_id",),
    "play_tracks": ("track_ids",),
    "play_search": ("q",),
    "play_book": ("book_id",),  # optional position = seconds on the whole-book timeline
}
SEARCH_LIMIT = 50  # play_search: at most this many of the best matches
TRACKS_MAX = 500


# ---- REST: what is playing where, and telling one of them what to do ----
@router.get("/remote/devices")
def list_devices(user: User = Depends(current_user)):
    """The player sessions this account has connected now, with what each last reported."""
    return {"devices": [d.as_dict() for d in remote.hub.devices(user.id)]}


class CommandIn(BaseModel):
    device_id: str | None = Field(None, max_length=64)  # left out: the one active most recently
    command: str = Field(min_length=1, max_length=32)
    args: dict | None = None


@router.post("/remote/command")
async def send_command(body: CommandIn, user: User = Depends(current_user)):
    """Asks one of this account's players to do something, and says what it answered."""
    command = body.command.strip()
    if command not in COMMANDS:
        raise api_error(400, "unknown_command")
    args = body.args or {}
    missing = [key for key in NEEDS.get(command, ()) if args.get(key) is None]
    if missing:
        raise api_error(400, "invalid_args")

    device = remote.hub.pick(user.id, body.device_id)
    if device is None:
        if body.device_id:
            raise api_error(404, "device_not_connected")  # named, but that page is not open now
        raise api_error(409, "no_device_connected")  # none open that takes commands (Settings → connect)
    if not device.receive:
        raise api_error(409, "device_not_receiving")

    if command == "play_search":
        # the songs a search finds, best first, played as a list
        q = str(args.get("q") or "").strip()[:200]
        try:
            limit = min(SEARCH_LIMIT, max(1, int(args.get("limit") or SEARCH_LIMIT)))
        except (TypeError, ValueError):
            limit = SEARCH_LIMIT
        ids = await run_in_threadpool(_search_ids, user, q, limit)
        if not ids:
            raise api_error(404, "no_match")
        command, args = "play_tracks", {"track_ids": ids}
    elif command == "play_tracks":
        ids = args.get("track_ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids):
            raise api_error(400, "invalid_args")
        args = {**args, "track_ids": ids[:TRACKS_MAX]}

    command_id = uuid.uuid4().hex
    # sent_at: a page asleep in the background (an iPhone) gets it only when it wakes, maybe much
    # later (a call, an alarm): the page drops one that old (frontend/src/remote.ts)
    message = {"type": "command", "id": command_id, "command": command, "args": args, "sent_at": int(time.time() * 1000)}
    log.info("remote: %s to device %s of user %s", command, device.device_id, user.id)
    if not await remote.hub.send(device, message):
        # the socket had gone since the lookup: the page was closed or reloaded just now
        remote.hub.disconnect(device)
        raise api_error(409, "device_not_connected")

    ack = await remote.hub.wait_ack(command_id)
    if ack is None:
        # no answer: the page is asleep. Taken back, so it doesn't run when the page wakes
        with suppress(Exception):
            await remote.hub.send(device, {"type": "cancel", "id": command_id})
    out = {
        "id": command_id,
        "command": command,
        "device_id": device.device_id,
        "device_name": device.device_name,
        "delivered": True,
        "acked": ack is not None,
        "ok": bool(ack and ack.get("ok")),
        "error": (ack or {}).get("error"),
        "state": device.state,  # what the device was playing when it answered
    }
    return out


# ---- Siri (the iPhone / Mac Shortcuts in clients/shortcuts) ----
# One flat request and always an answer to say: the shortcut only shows `say` (Siri reads it out),
# so a failure is a sentence too, not a status code a shortcut can't explain.
SIRI_COMMANDS = {"play", "pause", "toggle", "next", "prev", "now"}
SAY = {
    "ko": {
        "playing": "{title}, {artist}",
        "paused": "일시정지했습니다.",
        "nothing": "재생 중인 곡이 없습니다.",
        "now_paused": "멈춤: {title}, {artist}",
        "sent": "명령을 보냈지만 기기가 답하지 않았습니다. 그 기기의 화면이 꺼져 있을 수 있습니다.",
        "no_device_connected": "음악을 받을 기기가 없습니다. muzplayer 앱의 설정, 외부 연동에서 이 기기에서 원격 재생 받기를 켜 주세요.",
        "device_not_connected": "{device} 기기가 열려 있지 않습니다.",
        "device_not_receiving": "{device} 기기는 원격 재생 받기가 꺼져 있습니다.",
        "no_match": "{q}에 맞는 곡이 없습니다.",
        "autoplay_blocked": "그 기기에서 재생 버튼을 한 번 눌러 주세요.",
        "queue_empty": "재생 목록이 비어 있습니다.",
        "unknown_command": "모르는 명령입니다.",
        "failed": "하지 못했습니다.",
    },
    "en": {
        "playing": "{title}, {artist}",
        "paused": "Paused.",
        "nothing": "Nothing is playing.",
        "now_paused": "Paused: {title}, {artist}",
        "sent": "Sent, but the device didn't answer. Its screen may be off.",
        "no_device_connected": "No device takes music. In the muzplayer app, turn on Settings, Integrations, receive remote playback on this device.",
        "device_not_connected": "{device} isn't open.",
        "device_not_receiving": "{device} doesn't take remote playback.",
        "no_match": "Nothing matches {q}.",
        "autoplay_blocked": "Press play once on that device.",
        "queue_empty": "The queue is empty.",
        "unknown_command": "Unknown command.",
        "failed": "Couldn't do that.",
    },
}


class SiriIn(BaseModel):
    command: str = Field(min_length=1, max_length=32)  # play (with q: search), pause, toggle, next, prev, now
    q: str | None = Field(None, max_length=200)
    device: str | None = Field(None, max_length=64)  # a device's name or id; left out: the most recent
    lang: str | None = Field(None, max_length=8)  # ko / en (the shortcut says; else the request's Accept-Language)


def _say_track(words: dict, state: dict | None) -> str:
    track = (state or {}).get("track") or {}
    if not track.get("title"):
        return words["nothing"]
    key = "playing" if (state or {}).get("playing") else "now_paused"
    return words[key].format(title=track["title"], artist=track.get("artist") or "").strip(", ")


@router.post("/remote/siri")
async def siri(body: SiriIn, request: Request, user: User = Depends(current_user)):
    """A Shortcuts-friendly remote: {command, q?, device?} in, {ok, say} out (in the phone's language)."""
    lang = (body.lang or request.headers.get("accept-language", "ko"))[:2].lower()
    words = SAY["en" if lang == "en" else "ko"]
    name = (body.device or "").strip()
    device_id = None
    if name:
        devices = remote.hub.devices(user.id)
        found = next((d for d in devices if d.device_id == name), None) or next((d for d in devices if d.device_name.casefold() == name.casefold()), None)
        if found is None:
            return {"ok": False, "say": words["device_not_connected"].format(device=name)}
        device_id = found.device_id
    command = body.command.strip().lower()
    q = (body.q or "").strip()

    if command == "now":
        receiving = [d for d in remote.hub.devices(user.id) if d.receive and (device_id is None or d.device_id == device_id)]
        device = next((d for d in receiving if (d.state or {}).get("playing")), None) or next((d for d in receiving if (d.state or {}).get("track")), None)
        return {"ok": True, "say": _say_track(words, device.state if device else None)}
    if command not in SIRI_COMMANDS:
        return {"ok": False, "say": words["unknown_command"]}

    cmd = CommandIn(device_id=device_id, command="play_search" if command == "play" and q else command, args={"q": q} if command == "play" and q else None)
    try:
        out = await send_command(cmd, user)
    except HTTPException as e:
        code = str(e.detail)
        return {"ok": False, "say": words.get(code, words["failed"]).format(device=name, q=q)}
    if not out["acked"]:
        return {"ok": False, "say": words["sent"]}
    if not out["ok"]:
        return {"ok": False, "say": words.get(out["error"] or "", words["failed"]).format(device=name, q=q)}
    if command == "pause" or (command == "toggle" and not (out["state"] or {}).get("playing")):
        return {"ok": True, "say": words["paused"]}
    return {"ok": True, "say": _say_track(words, out["state"])}


def _search_ids(user: User, q: str, limit: int) -> list[int]:
    from .library import list_tracks

    with SessionLocal() as db:
        return [t["id"] for t in list_tracks(q=q, sort="relevance", limit=limit, offset=0, genre_id=None, album_id=None, artist_id=None, kind=None, user=user, db=db)["items"] if not t.get("missing")]


@router.get("/remote/tracks")
def remote_tracks(ids: str = Query(max_length=5000), user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """Songs in the shape the player's queue holds them, in the order asked (play_tracks)."""
    wanted = [int(x) for x in ids.split(",") if x.strip().isdigit()][:TRACKS_MAX]
    rows = {r[0].id: track_out(r) for r in db.execute(track_query(user.id).where(Track.id.in_(wanted or [-1])))}
    return {"items": [rows[i] for i in wanted if i in rows]}


@router.get("/remote/tracks/{track_id}")
def remote_track(track_id: int, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")):
    """One song in the shape the player's queue holds it, for a `play_track` command whose
    sender only knows the id."""
    row = db.execute(track_query(user.id).where(Track.id == track_id)).first()
    if row is None:
        raise api_error(404, "not_found")
    return track_out(row)


# ---- the player's own connection ----
def ws_user_id(websocket: WebSocket) -> int | None:
    """The account whose session cookie this handshake carries (None: not signed in)."""
    token = websocket.cookies.get(COOKIE_NAME)
    if not token:
        return None
    with SessionLocal() as db:
        user = session_user(db, token)
        return user.id if user is not None else None


def _hostname(value: str) -> str:
    return value.split("://", 1)[-1].strip().rstrip("/").lower().partition(":")[0]


def ws_same_origin(websocket: WebSocket) -> bool:
    """A page from another site must not hold this socket open with the user's cookie (SameSite=lax
    already keeps the cookie off a cross-site handshake; this is the second lock). The port is not
    compared and X-Forwarded-Host is used first: behind a proxy the Host seen here may not be the
    one the browser used."""
    origin = websocket.headers.get("origin")
    if not origin:
        return True  # no Origin: not a browser page (a script or an app)
    host = websocket.headers.get("x-forwarded-host") or websocket.headers.get("host") or ""
    return not host or _hostname(origin) == _hostname(host)


def read_state(state: object) -> dict | None:
    """The playback state a device sent, or None when it is not one (or too big to keep)."""
    if not isinstance(state, dict):
        return None
    return state if len(json.dumps(state).encode()) <= STATE_MAX_BYTES else None


@router.websocket("/remote/ws")
async def remote_socket(
    websocket: WebSocket,
    device_id: str = Query(..., pattern=DEVICE_ID_PATTERN),
    device_name: str = Query("", max_length=80),
    receive: bool = False,  # this device takes commands (Settings → connect on it)
):
    """A player session: registers itself, sends its playback state, and runs the commands it is
    sent from elsewhere. Signed in with the app's session cookie."""
    if not ws_same_origin(websocket):
        await websocket.close(code=WS_CLOSE_UNAUTHORIZED)
        return
    user_id = ws_user_id(websocket)
    if user_id is None:
        await websocket.close(code=WS_CLOSE_UNAUTHORIZED)
        return

    await websocket.accept()
    device, replaced = remote.hub.connect(user_id, device_id, device_name.strip()[:80], websocket, receive)
    if replaced is not None:
        # the same device opened a new socket (a reload, or the account changed): the old one is
        # of no use to anyone, and a client that keeps trying would only close the new one
        with suppress(Exception):
            await replaced.websocket.close(code=WS_CLOSE_REPLACED)
    await remote.hub.send(
        device,
        {"type": "hello", "device_id": device.device_id, "device_name": device.device_name, "server_time": now().isoformat()},
    )
    log.info("remote: device %s of user %s connected", device.device_id, user_id)
    try:
        while True:
            text = await websocket.receive_text()
            if len(text.encode()) > STATE_MAX_BYTES:
                await websocket.close(code=WS_CLOSE_TOO_BIG)
                break
            try:
                message = json.loads(text)
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue
            kind = message.get("type")
            if kind == "state":
                remote.hub.touch(device, read_state(message.get("state")))
            elif kind == "ack":
                command_id = message.get("id")
                if isinstance(command_id, str):
                    remote.hub.put_ack(
                        command_id,
                        {
                            "ok": bool(message.get("ok")),
                            "error": message.get("error") if isinstance(message.get("error"), str) else None,
                        },
                    )
            elif kind == "ping":
                remote.hub.touch(device)
                await remote.hub.send(device, {"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:  # a broken frame or a closed tab: the connection is over either way
        log.exception("remote: device %s", device_id)
    finally:
        remote.hub.disconnect(device)
        log.info("remote: device %s of user %s gone", device.device_id, user_id)
