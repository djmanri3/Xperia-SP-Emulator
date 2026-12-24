"""Read the Sony light owner and runtime skin without touching the guest."""
import io
import json
from statistics import median
import struct
from pathlib import Path
import re
import time
from subprocess import TimeoutExpired

# semc_theme_illumination_color from the bundled C5303 themes.
COLORS = {
    'BlackTheme': '#ffffff', 'BlackThemeBlueAccent': '#006cff',
    'BlueTheme': '#00aeff', 'GreenTheme': '#31cf18', 'OrangeTheme': '#ff7e00',
    'PinkTheme': '#dd0f0f', 'PurpleTheme': '#9900ff',
}
STATE = Path('/ipc/illumination.json')
QUERY = ('ls -l /data/system/runtime-skin/system@framework@SemcGenericUxpRes.apk/enabled; '
         'cat /data/data/com.sonyericsson.illumination.service/shared_prefs/package_name_file.xml')


def walkman_color(image):
    # The Sony player paints its cover-derived gradient under the seek bar.
    # Check the now-playing title marker to exclude library pages and dialogs.
    if image.size != (450, 800):
        return None
    r, g, b = image.getpixel((8, 110))
    if min(r, b) - g < 45:
        return None
    pixels = [image.getpixel((x, y)) for x in (154, 193, 225, 257, 296)
              for y in (680, 703, 714)]
    rgb = [median(channel) for channel in zip(*pixels)]
    if max(rgb) < 30:
        return None
    # Keep Sony's hue, leaving the brightness modulation to the PCM envelope.
    return '#' + ''.join(f'{round(c * 255 / max(rgb)):02x}' for c in rgb)


def player_tint(client):
    import httpx
    from PIL import Image
    try:
        frame = client.get('http://display/frame')
        if frame.is_success:
            with Image.open(io.BytesIO(frame.content)) as image:
                return walkman_color(image)
    except (httpx.HTTPError, OSError):
        pass
    return None


def now_playing(dump):
    """Walkman's now-playing tickerText: the 'Artist - Title' string, '' while
    the player is paused (the ticker is cleared) or None once the notification
    is gone (the player was closed)."""
    seen = False
    for block in dump.split('NotificationRecord{')[1:]:
        head, _, body = block.partition('\n')
        if 'pkg=com.sonyericsson.music' not in head: continue
        seen = True
        ticker = re.search(r'tickerText=(.+)', body)
        text = ticker.group(1).strip() if ticker else ''
        if text and text != 'null': return text
    return '' if seen else None


def read_guest(adb):
    info = adb('shell', QUERY, timeout=2)
    skin = re.search(r'@([A-Za-z]+)\.apk@idmap\s*$', info, re.M)
    color = COLORS.get(skin[1]) if skin else None
    if '<string name="audio">com.sonyericsson.music</string>' not in info:
        return color, (), False, ''
    if __package__:
        from .runtime_audio import active_sessions
    else:
        from runtime_audio import active_sessions
    dump = adb('shell', 'ps; dumpsys media.audio_flinger; dumpsys window windows', timeout=2)
    visible = bool(re.search(r'mCurrentFocus=Window\{[^\n]* com\.sonyericsson\.music/com\.sonyericsson\.music\.MusicActivity\s', dump))
    return color, active_sessions(dump, dump), visible, now_playing(adb('shell', 'dumpsys notification', timeout=2))


def monitor(instance, adb):
    import httpx
    with httpx.Client(transport=httpx.HTTPTransport(uds='/ipc/display.sock'), timeout=.4) as client:
        watch(instance, adb, client)


def watch(instance, adb, client):
    previous = tint = track = None
    while instance.poll() is None:
        try:
            color, sessions, visible, now = read_guest(adb)
            if sessions != previous:
                previous, tint = sessions, None
            if sessions and visible:
                tint = player_tint(client) or tint
            if now:
                track = now
            elif now is None:
                track = ''
            music = bool(sessions)
            color = tint or color
            if instance.poll() is not None:
                return
            tmp = STATE.with_suffix('.tmp')
            tmp.write_text(json.dumps([time.monotonic(), color, music, track or '']))
            tmp.replace(STATE)
        except (RuntimeError, OSError, TimeoutExpired):
            pass  # The reader expires old values when Android goes offline.
        time.sleep(.65)


def current():
    try:
        data = json.loads(STATE.read_text())
        if 0 <= time.monotonic() - data[0] < 2.5:
            # Older state files predate the track field.
            return data[1], data[2], data[3] if len(data) > 3 else ''
    except (OSError, ValueError, IndexError, TypeError):
        pass
    return None, False, ''


def intensity(blocks):
    """Sample each stereo block, skipping the mixer's port and length fields."""
    view = memoryview(blocks)
    offset = peak = 0
    while offset + 4 <= len(view):
        size = struct.unpack_from('<H', view, offset + 2)[0]
        offset += 4
        if not size or size % 4 or offset + size > len(view):
            break
        samples = view[offset:offset+size].cast('h')
        peak = max(peak, max(map(abs, samples[::16])), max(map(abs, samples[1::16])))
        offset += size
    return (peak / 32768) ** .5
