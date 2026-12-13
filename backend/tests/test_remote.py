"""Remote control, without a database or a browser.

The hub is the whole of the state, so most of this tests it as it is, with a socket that only
records what it is sent. The endpoints run through TestClient with a stand-in for the signed-in
user: a real one would need PostgreSQL for the session cookie.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import remote
from app.api import remote as remote_api
from app.main import app
from app.security import current_user

ME = 1
OTHER = 2


class FakeSocket:
    """A device's WebSocket: records what arrives and answers a command (or stays quiet)."""

    def __init__(self, answer: dict | None = None):
        self.sent: list[dict] = []
        self.answer = answer if answer is not None else {"ok": True, "error": None}
        self.closed: int | None = None

    async def send_text(self, text: str) -> None:
        message = json.loads(text)
        self.sent.append(message)
        if self.answer is not None and message.get("type") == "command":
            remote.hub.put_ack(message["id"], self.answer)

    async def close(self, code: int = 1000) -> None:
        self.closed = code

    def commands(self) -> list[dict]:
        return [m for m in self.sent if m.get("type") == "command"]


@pytest.fixture(autouse=True)
def first_device():
    """Every test starts with no devices and its own hub."""
    remote.hub = remote.Hub()
    yield


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(remote_api, "ws_user_id", lambda websocket: ME)
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(id=ME)
    yield TestClient(app)
    app.dependency_overrides.clear()


# ---- the hub ----
def test_a_new_connection_replaces_the_same_device_and_keeps_its_state():
    old = FakeSocket()
    first, replaced = remote.hub.connect(ME, "dev", "Old", old, receive=True)
    assert replaced is None
    remote.hub.touch(first, {"playing": True})

    second, replaced = remote.hub.connect(ME, "dev", "New", FakeSocket(), receive=True)
    assert replaced is first and replaced.websocket is old and second.state == {"playing": True}
    # the old socket closing must not take the new device away
    assert remote.hub.disconnect(first) is False
    assert [d.device_id for d in remote.hub.devices(ME)] == ["dev"]
    assert remote.hub.disconnect(second) is True
    assert remote.hub.devices(ME) == []


def test_pick_takes_the_named_device_else_the_one_seen_last():
    a, _ = remote.hub.connect(ME, "a", "A", FakeSocket(), receive=True)
    b, _ = remote.hub.connect(ME, "b", "B", FakeSocket(), receive=True)
    remote.hub.touch(a)
    assert remote.hub.pick(ME, None) is a
    remote.hub.touch(b)
    assert remote.hub.pick(ME, None) is b
    assert remote.hub.pick(ME, "a") is a
    assert remote.hub.pick(ME, "zzz") is None
    assert remote.hub.pick(OTHER, None) is None  # another account sees none of them


def test_a_device_that_does_not_receive_is_never_picked_by_itself():
    # the phone takes commands; a browser that only signed in (an assistant's own) does not
    phone, _ = remote.hub.connect(ME, "phone", "Phone", FakeSocket(), receive=True)
    remote.hub.connect(ME, "assistant", "Linux Chrome", FakeSocket())
    remote.hub.touch(remote.hub.pick(ME, "assistant"))
    assert remote.hub.pick(ME, None) is phone
    remote.hub.disconnect(phone)
    assert remote.hub.pick(ME, None) is None


def test_a_named_device_that_does_not_receive_refuses_commands(client):
    socket = FakeSocket()
    remote.hub.connect(ME, "tab", "Linux Chrome", socket)
    r = client.post("/api/v1/remote/command", json={"device_id": "tab", "command": "pause"})
    assert r.status_code == 409 and r.json()["detail"] == "device_not_receiving"
    assert socket.commands() == []
    assert client.post("/api/v1/remote/command", json={"command": "pause"}).json()["detail"] == "no_device_connected"


def test_play_tracks_needs_a_list_of_ids(client):
    socket = FakeSocket()
    remote.hub.connect(ME, "dev", "Phone", socket, receive=True)
    assert client.post("/api/v1/remote/command", json={"command": "play_tracks", "args": {"track_ids": "1,2"}}).status_code == 400
    r = client.post("/api/v1/remote/command", json={"command": "play_tracks", "args": {"track_ids": [3, 1, 2]}})
    assert r.json()["ok"] is True and socket.commands()[-1]["args"]["track_ids"] == [3, 1, 2]


def test_the_websocket_says_whether_the_device_receives(client):
    with client.websocket_connect("/api/v1/remote/ws?device_id=dev-1&receive=true") as ws:
        ws.receive_json()
        assert client.get("/api/v1/remote/devices").json()["devices"][0]["receive"] is True
    with client.websocket_connect("/api/v1/remote/ws?device_id=dev-2") as ws:
        ws.receive_json()
        assert client.get("/api/v1/remote/devices").json()["devices"][0]["receive"] is False


def test_a_command_is_sent_and_its_answer_waited_for():
    socket = FakeSocket()
    remote.hub.connect(ME, "dev", "Phone", socket, receive=True)
    command_id = "abc123"
    assert asyncio.run(remote.hub.send(remote.hub.pick(ME, None), {"type": "command", "id": command_id, "command": "pause"}))
    assert socket.commands() == [{"type": "command", "id": command_id, "command": "pause"}]
    assert asyncio.run(remote.hub.wait_ack("abc123")) == {"ok": True, "error": None}
    assert asyncio.run(remote.hub.wait_ack("abc123", 0.02)) is None  # taken once only


def test_a_device_answer_is_kept_only_for_a_command_that_was_sent():
    remote.hub.put_ack("never-sent", {"ok": True})  # (a device can't fill the hub with these)
    assert remote.hub.take_ack("never-sent") is None

    socket = FakeSocket()  # answers as it is sent
    remote.hub.connect(ME, "dev", "Phone", socket, receive=True)
    asyncio.run(remote.hub.send(remote.hub.pick(ME, None), {"type": "command", "id": "sent", "command": "pause"}))
    assert remote.hub.take_ack("sent") == {"ok": True, "error": None}

    # an answer nobody picked up is dropped the next time one is kept
    remote.hub._acks["stale"] = (-10_000.0, {"ok": True})
    asyncio.run(remote.hub.send(remote.hub.pick(ME, None), {"type": "command", "id": "second", "command": "pause"}))
    assert remote.hub.take_ack("second") == {"ok": True, "error": None}
    assert "stale" not in remote.hub._acks


def test_a_frozen_or_old_device_leaves_the_command_delivered_but_unanswered(monkeypatch):
    socket = FakeSocket(answer=None)  # receives it, never says anything
    remote.hub.connect(ME, "dev", "Frozen tab", socket, receive=True)
    monkeypatch.setattr(remote, "ACK_WAIT_SECONDS", 0.05)
    assert asyncio.run(remote.hub.wait_ack("nothing")) is None


# ---- REST ----
def test_no_device_connected(client):
    assert client.get("/api/v1/remote/devices").json() == {"devices": []}
    r = client.post("/api/v1/remote/command", json={"command": "pause"})
    assert r.status_code == 409 and r.json()["detail"] == "no_device_connected"


def test_the_endpoints_need_a_session(client):
    app.dependency_overrides.clear()
    assert client.get("/api/v1/remote/devices").status_code == 401
    assert client.post("/api/v1/remote/command", json={"command": "pause"}).status_code == 401


def test_a_command_reaches_the_device_and_reports_what_it_answered(client):
    socket = FakeSocket()
    remote.hub.connect(ME, "dev", "Living room", socket, receive=True)
    r = client.post("/api/v1/remote/command", json={"command": "next"})
    assert r.status_code == 200
    body = r.json()
    assert {k: body[k] for k in ("command", "device_id", "device_name", "delivered", "acked", "ok", "error")} == {
        "command": "next",
        "device_id": "dev",
        "device_name": "Living room",
        "delivered": True,
        "acked": True,
        "ok": True,
        "error": None,
    }
    assert socket.commands()[0]["command"] == "next"


def test_a_command_says_why_the_device_did_not_do_it(client):
    remote.hub.connect(ME, "dev", "Phone", FakeSocket(answer={"ok": False, "error": "autoplay_blocked"}), receive=True)
    body = client.post("/api/v1/remote/command", json={"command": "play"}).json()
    assert body["acked"] is True and body["ok"] is False and body["error"] == "autoplay_blocked"


def test_a_named_device_is_the_only_one_asked(client):
    older, _ = remote.hub.connect(ME, "older", "Old", FakeSocket(), receive=True)
    newer, _ = remote.hub.connect(ME, "newer", "New", FakeSocket(), receive=True)
    remote.hub.touch(older)  # "older" was seen last
    assert client.post("/api/v1/remote/command", json={"command": "pause"}).json()["device_id"] == "older"
    assert client.post("/api/v1/remote/command", json={"command": "pause", "device_id": "newer"}).json()["device_id"] == "newer"
    assert older.websocket.commands() == [m for m in older.websocket.sent if m.get("type") == "command"]
    r = client.post("/api/v1/remote/command", json={"command": "pause", "device_id": "gone"})
    assert r.status_code == 404 and r.json()["detail"] == "device_not_connected"
    assert len(newer.websocket.commands()) == 1


def test_another_account_cannot_reach_these_devices(client, monkeypatch):
    remote.hub.connect(OTHER, "dev", "Someone else", FakeSocket(), receive=True)
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(id=ME)
    assert client.get("/api/v1/remote/devices").json() == {"devices": []}
    assert client.post("/api/v1/remote/command", json={"command": "pause"}).status_code == 409


def test_a_command_and_its_arguments_are_checked(client):
    remote.hub.connect(ME, "dev", "Phone", FakeSocket(), receive=True)
    assert client.post("/api/v1/remote/command", json={"command": "explode"}).json()["detail"] == "unknown_command"
    assert client.post("/api/v1/remote/command", json={"command": "seek"}).json()["detail"] == "invalid_args"
    assert client.post("/api/v1/remote/command", json={"command": "volume", "args": {"volume": 0.5}}).status_code == 200


def test_play_book_needs_a_book_id(client):
    socket = FakeSocket()
    remote.hub.connect(ME, "dev", "Phone", socket, receive=True)
    for args in ({}, {"book_id": None}):
        r = client.post("/api/v1/remote/command", json={"command": "play_book", "args": args})
        assert r.status_code == 400 and r.json()["detail"] == "invalid_args"
    assert socket.commands() == []  # nothing reached the player

    r = client.post("/api/v1/remote/command", json={"command": "play_book", "args": {"book_id": 128}})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert socket.commands()[-1]["command"] == "play_book"
    assert socket.commands()[-1]["args"] == {"book_id": 128}


def test_play_book_passes_a_position_on_when_given(client):
    socket = FakeSocket()
    remote.hub.connect(ME, "dev", "Phone", socket, receive=True)
    r = client.post("/api/v1/remote/command", json={"command": "play_book", "args": {"book_id": 128, "position": 61.5}})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert socket.commands()[-1]["args"] == {"book_id": 128, "position": 61.5}


def test_the_devices_carry_what_each_last_reported(client):
    remote.hub.connect(ME, "dev", "Phone", FakeSocket(), receive=True)
    remote.hub.touch(remote.hub.pick(ME, "dev"), {"playing": True, "track": {"title": "Song"}})
    devices = client.get("/api/v1/remote/devices").json()["devices"]
    assert [(d["device_id"], d["device_name"], d["state"]["playing"]) for d in devices] == [("dev", "Phone", True)]


# ---- the player's own WebSocket ----
def test_the_websocket_registers_the_device_and_keeps_its_state(client):
    with client.websocket_connect("/api/v1/remote/ws?device_id=dev-1&device_name=Kitchen%20iPad") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "hello" and hello["device_id"] == "dev-1"
        ws.send_json({"type": "state", "state": {"playing": True, "mode": "music"}})
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
        devices = client.get("/api/v1/remote/devices").json
        assert devices()["devices"][0]["state"] == {"playing": True, "mode": "music"}
        assert devices()["devices"][0]["device_name"] == "Kitchen iPad"
    # the page closed: it is not a device any more
    assert client.get("/api/v1/remote/devices").json() == {"devices": []}


def test_the_websocket_needs_the_session_cookie(client, monkeypatch):
    monkeypatch.setattr(remote_api, "ws_user_id", lambda websocket: None)
    with pytest.raises(WebSocketDisconnect) as refused:
        with client.websocket_connect("/api/v1/remote/ws?device_id=dev-1") as ws:
            ws.receive_json()
    assert refused.value.code == 4401  # refused at the handshake: never accepted
    assert client.get("/api/v1/remote/devices").json() == {"devices": []}


def test_another_site_cannot_open_the_websocket(client):
    with pytest.raises(WebSocketDisconnect) as refused:
        with client.websocket_connect(
            "/api/v1/remote/ws?device_id=dev-1", headers={"origin": "https://somewhere-else.example"}
        ) as ws:
            ws.receive_json()
    assert refused.value.code == 4401
    assert client.get("/api/v1/remote/devices").json() == {"devices": []}


def test_the_browser_may_speak_from_the_same_origin_through_a_proxy(client):
    # behind a proxy the Host seen here may be another name: X-Forwarded-Host is the browser's
    with client.websocket_connect(
        "/api/v1/remote/ws?device_id=dev-1",
        headers={"origin": "https://music.example.com", "x-forwarded-host": "music.example.com:443"},
    ) as ws:
        assert ws.receive_json()["type"] == "hello"


def test_the_same_site_on_another_port_is_still_this_app(client):
    with client.websocket_connect("/api/v1/remote/ws?device_id=dev-1", headers={"origin": "http://testserver:8443"}) as ws:
        assert ws.receive_json()["type"] == "hello"


def test_a_device_id_is_checkable(client):
    with pytest.raises(WebSocketDisconnect) as refused:
        with client.websocket_connect("/api/v1/remote/ws?device_id=no%20spaces%20here") as ws:
            ws.receive_json()
    assert refused.value.code == 1008  # FastAPI's answer to a query parameter that fits no pattern


# ---- Siri (the Shortcuts' flat request; always a sentence to say) ----
def siri(client, lang="ko-KR", **body):
    r = client.post("/api/v1/remote/siri", json=body, headers={"Accept-Language": lang})
    assert r.status_code == 200
    return r.json()


def test_siri_says_what_plays_after_a_command(client):
    dev, _ = remote.hub.connect(ME, "dev", "Mac", FakeSocket(), receive=True)
    remote.hub.touch(dev, {"playing": True, "track": {"title": "밤편지", "artist": "아이유"}})
    assert siri(client, command="next") == {"ok": True, "say": "밤편지, 아이유"}
    assert siri(client, command="pause")["say"] == "일시정지했습니다."
    assert siri(client, lang="en-US", command="now") == {"ok": True, "say": "밤편지, 아이유"}


def test_siri_play_with_words_searches_and_without_them_resumes(client, monkeypatch):
    socket = FakeSocket()
    remote.hub.connect(ME, "dev", "Mac", socket, receive=True)
    monkeypatch.setattr(remote_api, "_search_ids", lambda user, q, limit: [7, 8] if q == "아이유" else [])
    assert siri(client, command="play", q="아이유")["ok"] is True
    assert socket.commands()[-1]["command"] == "play_tracks" and socket.commands()[-1]["args"] == {"track_ids": [7, 8]}
    assert siri(client, command="play", q="없는 노래") == {"ok": False, "say": "없는 노래에 맞는 곡이 없습니다."}
    siri(client, command="play")
    assert socket.commands()[-1]["command"] == "play"


def test_siri_plays_on_the_device_named_by_its_name(client):
    phone_socket, mac_socket = FakeSocket(), FakeSocket()
    remote.hub.connect(ME, "p1", "iPhone", phone_socket, receive=True)
    mac, _ = remote.hub.connect(ME, "m1", "Mac", mac_socket, receive=True)
    remote.hub.touch(mac)  # the Mac was seen last
    siri(client, command="next", device="iphone")
    assert len(phone_socket.commands()) == 1 and not mac_socket.commands()
    assert siri(client, command="next", device="TV") == {"ok": False, "say": "TV 기기가 열려 있지 않습니다."}


def test_siri_explains_a_failure_in_words(client):
    assert siri(client, command="next")["say"].startswith("음악을 받을 기기가 없습니다")
    remote.hub.connect(ME, "dev", "Phone", FakeSocket(answer={"ok": False, "error": "autoplay_blocked"}), receive=True)
    assert siri(client, lang="en", command="play") == {"ok": False, "say": "Press play once on that device."}
    assert siri(client, command="dance")["ok"] is False


def test_siri_speaks_the_language_the_shortcut_names(client):
    r = client.post("/api/v1/remote/siri", json={"command": "now", "lang": "en"}, headers={"Accept-Language": "ko-KR"})
    assert r.json()["say"] == "Nothing is playing."
    assert client.post("/api/v1/remote/siri", json={"command": "now"}).json()["say"] == "재생 중인 곡이 없습니다."
