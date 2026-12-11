"""Remote control over HTTP and WebSocket (remote.py holds the connected devices).

A player session opens the WebSocket as itself (the usual session cookie) and says which device
it is. Anything else signed in as the same person can then see those devices and their state, and
send one a command with a plain POST: an assistant, a script, a phone that is not the one playing.

The command is delivered over the device's own socket and waited on for a moment, so the answer
says whether the device took it (and why not), not only that it was sent.
"""

import json
import logging
import uuid
from contextlib import suppress

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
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
    message = {"type": "command", "id": command_id, "command": command, "args": args}
    if not await remote.hub.send(device, message):
        # the socket had gone since the lookup: the page was closed or reloaded just now
        remote.hub.disconnect(device)
        raise api_error(409, "device_not_connected")

    ack = await remote.hub.wait_ack(command_id)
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
