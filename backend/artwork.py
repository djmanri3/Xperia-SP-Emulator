"""Publish only the current WALKMAN album thumbnail on the private IPC volume."""
import hashlib
from pathlib import Path
import re
import subprocess
import time

if __package__:
    from . import illumination
else:
    import illumination

IPC = Path('/ipc')
THUMBS = '/storage/sdcard0/Android/data/com.android.providers.media/albumthumbs/'


def cover_path(track):
    key = hashlib.sha256(track.encode()).hexdigest()
    return IPC / f'cover-{key}.jpg'


def album_id(rows, track):
    matches = set()
    for row in rows.splitlines():
        match = re.fullmatch(r'Row: \d+ album_id=(\d+), artist=(.*?), title=(.*)', row)
        if match and f'{match[2]} - {match[3]}' == track:
            matches.add(match[1])
    # A ticker cannot disambiguate two releases with identical credits.
    return matches.pop() if len(matches) == 1 else None


def query(resource, projection):
    result = subprocess.run(
        ['adb', 'shell', 'content', 'query', '--uri',
         'content://media/external/audio/' + resource, '--projection', projection],
        capture_output=True, timeout=10, check=True)
    return result.stdout.decode(errors='replace').strip()


def fetch(track):
    album = album_id(query('media', 'album_id:artist:title'), track)
    if not album:
        return
    row = query('albums/' + album, 'album_art')
    match = re.fullmatch(r'Row: 0 album_art=(' + re.escape(THUMBS) + r'\d+)', row)
    if not match:
        return
    from PIL import Image
    tmp = IPC / 'cover.tmp'
    try:
        subprocess.run(['adb', 'pull', match[1], str(tmp)], check=True,
                       capture_output=True, timeout=6)
        if tmp.stat().st_size > 4 * 1024 * 1024:
            return
        with Image.open(tmp) as image:
            if image.format != 'JPEG' or max(image.size) > 4096:
                return
            image.verify()
        if illumination.current()[2] == track:
            tmp.replace(cover_path(track))
    finally:
        tmp.unlink(missing_ok=True)


def watch():
    from PIL import Image
    previous = None
    retry = 0
    while True:
        track = illumination.current()[2]
        try:
            if track != previous:
                for path in IPC.glob('cover-*.jpg'):
                    path.unlink(missing_ok=True)
                previous = track
                retry = 0
            if track and time.monotonic() >= retry and not cover_path(track).exists():
                retry = time.monotonic() + 60
                fetch(track)
        except (OSError, subprocess.SubprocessError, Image.DecompressionBombError):
            pass  # Missing media or offline guest. Playback is independent.
        time.sleep(.5)


if __name__ == '__main__':
    watch()
