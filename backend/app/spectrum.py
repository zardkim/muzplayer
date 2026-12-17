"""The bars that move with the music, worked out here for screens that can't look at the sound
themselves: on an iPhone that would stop the music when the screen locks (frontend audioGraph.ts),
and the small players shouldn't change how every song is played.

ffmpeg decodes the song and a small program (tools/spectrum.c, built into the image) writes how loud
each band is, 25 times a second: about 150 KB for a song, made in a second or two the first time it
is shown playing and kept in DATA_DIR/spectrum (the KEEP most recently played). Without ffmpeg or the program
there are simply no bars.
"""

import functools
import logging
import os
import shutil
import subprocess
import threading
from pathlib import Path

from . import transcode
from .config import settings

log = logging.getLogger(__name__)

KEEP = 1000
TIMEOUT = 180  # seconds: an hour-long mix on a slow NAS
_one = threading.Semaphore(1)  # one song at a time: playback and conversions come first


@functools.cache
def program() -> str | None:
    return shutil.which("muz-spectrum")


def available() -> bool:
    return program() is not None and transcode.available()


def _dir() -> Path:
    d = settings.data_dir / "spectrum"
    d.mkdir(parents=True, exist_ok=True)
    return d


def levels(src: str, ident: str) -> Path | None:
    """The song's levels file, made now if there is none. `ident` names the source file as it is
    now (track id, size, mtime). None when it can't be made."""
    if not available():
        return None
    dest = _dir() / f"{ident}.mzs"
    if _kept(dest):
        return dest
    with _one:
        if _kept(dest):  # made while waiting (another screen showing the same song)
            return dest
        part = dest.with_name(dest.name + ".part")
        try:
            if _make(src, part):
                os.replace(part, dest)
                _evict()
                return dest
        except (OSError, subprocess.SubprocessError) as e:
            log.warning("levels of %s failed: %s", ident, e)
        part.unlink(missing_ok=True)
    return None


def _kept(p: Path) -> bool:
    try:
        os.utime(p)  # recently played: kept longer
        return True
    except OSError:
        return False


def _make(src: str, part: Path) -> bool:
    args = [
        transcode.ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", "-i", src,
        "-map", "0:a:0", "-ac", "1", "-ar", "32000", "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1",
    ]
    with open(part, "wb") as out, subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as dec:
        try:
            done = subprocess.run([program()], stdin=dec.stdout, stdout=out, timeout=TIMEOUT)
            dec.stdout.close()
            dec.wait(timeout=10)
        except BaseException:
            dec.kill()
            raise
    # (a file damaged at its end still gives the part before it)
    return done.returncode == 0 and part.stat().st_size > 8


def _evict():
    files = []
    for p in _dir().glob("*.mzs"):
        try:
            files.append((p.stat().st_mtime, p))
        except OSError:
            continue
    for _, p in sorted(files)[: max(0, len(files) - KEEP)]:
        p.unlink(missing_ok=True)
