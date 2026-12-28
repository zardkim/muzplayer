"""Album covers from the audio files: the front cover as tag editors show it, taken again by a
folder's metadata refresh."""
import io

import pytest
from mutagen.id3 import APIC, ID3, TIT2
from PIL import Image

from app import scanner
from app.models import Album


def jpeg(color: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 40), color).save(out, "JPEG")
    return out.getvalue()


def mp3(path, *pictures) -> None:
    """A few silent MPEG frames (128 kbps, 44.1 kHz: 417 bytes each) with ID3 tags."""
    path.write_bytes((b"\xff\xfb\x90\x00" + bytes(413)) * 8)
    tags = ID3()
    tags.add(TIT2(encoding=3, text="x"))
    for i, (kind, data) in enumerate(pictures):
        tags.add(APIC(encoding=3, mime="image/jpeg", type=kind, desc=str(i), data=data))
    tags.save(path)


@pytest.fixture
def covers(tmp_path, monkeypatch):
    monkeypatch.setattr(scanner, "cover_file", lambda album_id, size: tmp_path / f"{album_id}_{size}.jpg")
    monkeypatch.setattr(scanner, "settings", type("S", (), {"cover_dir": tmp_path})())
    return tmp_path


def color_of(album_id: int):
    return Image.open(scanner.cover_file(album_id, "thumb")).convert("RGB").getpixel((20, 20))


def test_front_cover_before_other_pictures(covers):
    f = covers / "a.mp3"
    mp3(f, (8, jpeg("blue")), (3, jpeg("red")))  # an artist photo first, the front cover second
    assert scanner._embedded_cover(f) == jpeg("red")
    g = covers / "b.mp3"
    mp3(g, (0, jpeg("green")))  # no front cover: the first picture
    assert scanner._embedded_cover(g) == jpeg("green")


def test_refresh_takes_the_cover_again(covers):
    album = Album(id=7, kind="chart", title="t", cover_version=0)
    f = covers / "a.mp3"
    mp3(f, (3, jpeg("red")))
    scanner._ensure_cover(album, f, "c/a.mp3", scanner.CoverTries())
    assert color_of(7)[0] > 200 and album.cover_version == 1

    mp3(f, (3, jpeg("blue")))
    scanner._ensure_cover(album, f, "c/a.mp3", scanner.CoverTries())  # a plain scan keeps it
    assert album.cover_version == 1

    tries = scanner.CoverTries()
    tries.repick = True
    scanner._ensure_cover(album, f, "c/a.mp3", tries)
    assert color_of(7)[2] > 200 and album.cover_version == 2
    scanner._ensure_cover(album, f, "c/a.mp3", tries)  # once per album in a scan
    assert album.cover_version == 2


def test_refresh_keeps_a_cover_the_files_lack(covers):
    album = Album(id=8, kind="chart", title="t", cover_version=0)
    f = covers / "a.mp3"
    mp3(f, (3, jpeg("red")))
    scanner._ensure_cover(album, f, "c/a.mp3", scanner.CoverTries())
    mp3(f)
    tries = scanner.CoverTries()
    tries.repick = True
    scanner._ensure_cover(album, f, "c/a.mp3", tries)
    assert album.cover_path and album.cover_version == 1 and color_of(8)[0] > 200
