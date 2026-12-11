"""Remote control: one session plays, another (this app on a phone, a computer, an assistant)
tells it what to do.

Nothing here is kept on disk or in the database. A device is a browser session that holds a
WebSocket open right now, with the player's last known state. The server runs as one uvicorn
worker (entrypoint.sh: --workers 1), so this process's memory is the whole of it: no Redis and
no table, and after a restart the devices simply reconnect.

Commands go to the device over its own WebSocket, and the device answers with an ack (or the
wait runs out: a browser tab may have been frozen). The REST side (api/remote.py) waits for
that answer by looking in this same dict, which keeps it free of anything bound to one event
loop: uvicorn runs every connection and request on one loop, and the tests may not.
"""

import asyncio
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

log = logging.getLogger(__name__)

STATE_MAX_BYTES = 8_000  # a device's playback state, as the client sends it (a queue isn't in it)
DEVICES_MAX = 32  # sessions kept per account; a browser that reconnects replaces its own
ACK_KEEP_SECONDS = 60  # an ack whose waiter has gone is dropped after this
ACK_WAIT_SECONDS = 3.0  # how long a command waits for the device to say it ran


def now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Device:
    """A connected player: who it belongs to, what it is called, and what it last reported."""

    user_id: int
    device_id: str
    device_name: str
    websocket: object  # fastapi.WebSocket, used only from the event loop that accepted it
    receive: bool = False  # takes commands: turned on in Settings on that device (an assistant's own browser never is)
    connected_at: datetime = field(default_factory=now)
    last_seen: datetime = field(default_factory=now)
    state: dict | None = None

    def as_dict(self) -> dict:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "receive": self.receive,
            "connected_at": self.connected_at.isoformat(),
            "last_seen": self.last_seen.isoformat(),
            "state": self.state,
        }


class Hub:
    """The devices of every account, by user and device id."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._devices: dict[int, dict[str, Device]] = {}
        self._waiting: dict[str, float] = {}  # commands sent, whose answer is still looked for
        self._acks: dict[str, tuple[float, dict]] = {}

    # ---- connecting ----
    def connect(self, user_id: int, device_id: str, device_name: str, websocket: object, receive: bool = False) -> tuple[Device, Device | None]:
        """Registers a device. Returns it and the connection it replaces (the same device id from
        the same account: a reloaded page), which the caller closes."""
        device = Device(user_id=user_id, device_id=device_id, device_name=device_name, websocket=websocket, receive=receive)
        with self._lock:
            devices = self._devices.setdefault(user_id, {})
            replaced = devices.get(device_id)
            if replaced is not None:
                device.state = replaced.state  # a reload keeps what the player was doing
            devices[device_id] = device
            if len(devices) > DEVICES_MAX:
                # the ones that have been quiet longest go (a page left open on another computer)
                for old in sorted(devices.values(), key=lambda d: d.last_seen)[: len(devices) - DEVICES_MAX]:
                    if old is not device:
                        devices.pop(old.device_id, None)
        return device, replaced

    def disconnect(self, device: Device) -> bool:
        """Removes a device. False when a newer connection has taken its place meanwhile (the
        close of the old socket must not remove the new one)."""
        with self._lock:
            devices = self._devices.get(device.user_id, {})
            if devices.get(device.device_id) is device:
                devices.pop(device.device_id, None)
                if not devices:
                    self._devices.pop(device.user_id, None)
                return True
            return False

    # ---- looking at them ----
    def devices(self, user_id: int) -> list[Device]:
        with self._lock:
            return sorted(self._devices.get(user_id, {}).values(), key=lambda d: d.last_seen, reverse=True)

    def pick(self, user_id: int, device_id: str | None) -> Device | None:
        """The device a command is for: the one named, else of those that take commands the one
        active most recently (not just any page signed in: an assistant opening the site in its own
        browser must not become the player)."""
        with self._lock:
            devices = self._devices.get(user_id, {})
            if device_id:
                return devices.get(device_id)
            return max((d for d in devices.values() if d.receive), key=lambda d: d.last_seen, default=None)

    def touch(self, device: Device, state: dict | None = None) -> None:
        device.last_seen = now()
        if state is not None:
            device.state = state

    # ---- sending ----
    async def send(self, device: Device, message: dict) -> bool:
        """Sends one message to a device. False when the socket had already gone."""
        command_id = message.get("id") if message.get("type") == "command" else None
        if isinstance(command_id, str):
            # only a command's answer is kept, and only while somebody is waiting for it: a
            # device can't fill this up with acks for ids nobody sent
            with self._lock:
                cutoff = time.monotonic() - ACK_KEEP_SECONDS
                self._waiting = {k: v for k, v in self._waiting.items() if v > cutoff}
                self._waiting[command_id] = time.monotonic()
        try:
            await device.websocket.send_text(json.dumps(message))
            return True
        except Exception:  # the page was closed between the lookup and the send
            log.info("remote: %s could not be reached", device.device_id)
            return False

    # ---- acks: what the device did with a command ----
    def put_ack(self, command_id: str, ack: dict) -> None:
        """A device's answer to a command this hub sent (anything else is not kept)."""
        with self._lock:
            if self._waiting.pop(command_id, None) is None:
                return
            cutoff = time.monotonic() - ACK_KEEP_SECONDS
            self._acks = {k: v for k, v in self._acks.items() if v[0] > cutoff}
            self._acks[command_id] = (time.monotonic(), ack)

    def take_ack(self, command_id: str) -> dict | None:
        with self._lock:
            entry = self._acks.pop(command_id, None)
            return entry[1] if entry else None

    async def wait_ack(self, command_id: str, seconds: float | None = None) -> dict | None:
        """The device's answer, or None when it stayed quiet (frozen tab, old client, gone)."""
        deadline = time.monotonic() + (ACK_WAIT_SECONDS if seconds is None else seconds)
        while time.monotonic() < deadline:
            ack = self.take_ack(command_id)
            if ack is not None:
                return ack
            await asyncio.sleep(0.02)
        with self._lock:
            self._waiting.pop(command_id, None)
        return self.take_ack(command_id)


hub = Hub()
