"""The Audiobookshelf address, key and last import outcome survive a restart (settings.json)."""

import json

from app import abs_import, appconf


def _fresh(monkeypatch, tmp_path):
    monkeypatch.setattr(appconf, "_file", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(appconf, "_cache", None)
    monkeypatch.setattr(abs_import, "state", {"status": "idle"})


def test_address_and_key_kept(monkeypatch, tmp_path):
    _fresh(monkeypatch, tmp_path)
    appconf.update({"abs_url": "http://10.0.0.5:13378", "abs_api_key": "k-123"})
    appconf._cache = None  # as after a restart
    assert appconf.get("abs_url") == "http://10.0.0.5:13378"
    assert appconf.get("abs_api_key") == "k-123"
    assert "abs_api_key" in appconf.SECRETS
    assert oct((tmp_path / "settings.json").stat().st_mode & 0o777) == "0o600"


def test_last_import_shown_after_restart(monkeypatch, tmp_path):
    _fresh(monkeypatch, tmp_path)
    assert abs_import.current() == {"status": "idle"}
    abs_import.state.update(status="done", books=12, covers=3, progress=40, failed=["x"] * 300, error=None)
    abs_import._keep_last()
    abs_import.state.clear()
    abs_import.state["status"] = "idle"  # restarted
    appconf._cache = None
    last = abs_import.current()
    assert last["status"] == "done" and last["books"] == 12 and len(last["failed"]) == 200
    # a running import wins over the kept one
    abs_import.state.update(status="running", done=1, total=5)
    assert abs_import.current()["status"] == "running"
    json.loads((tmp_path / "settings.json").read_text())
