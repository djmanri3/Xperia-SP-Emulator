"""Bridge Sony illumination to the browser on API 16 and API 18."""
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
    if image.size not in ((450, 800), (720, 1280)):
        return None
    scale = image.size[0] / 450
    def sample(x, y):
        return image.getpixel((round(x * scale), round(y * scale)))
    r, g, b = sample(8, 110)
    if min(r, b) - g < 45:
        return None
    pixels = [sample(x, y) for x in (154, 193, 225, 257, 296)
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
    for block in re.split(r'NotificationRecord[{(]', dump)[1:]:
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


# API 18's SemcIllumination writes each channel through libLightsJni. The
# adapter stores the most recent command per channel in the guest's tmpfs.
# FLAG_RECEIVER_FOREGROUND avoids waiting behind the full ROM's boot queue.
THEME_REFRESH = ('am broadcast -f 0x10000000 -a com.sonyericsson.theme.intent.action.SKIN_PACKAGE_CHANGED '
                 '-n com.sonyericsson.illumination.service/.IlluminationReceiver')
LED_QUERY = 'cat /dev/sp-lights/* 2>/dev/null'
LED_RECORD = re.compile(r'^LED ([1-7]) ([0-9a-f]{8}) ([01]) (\d+) (\d+) (\d+\.\d+)\r?$', re.M)


def sony_light(dump):
    # The physical bar is shared. A notification pattern takes priority over
    # music, followed by transient button colors and the persistent theme.
    active = []
    for channel, argb, mode, on, off, stamp in LED_RECORD.findall(dump):
        if not int(argb, 16):
            continue
        priority = {'3': 0, '1': 1, '2': 1, '7': 2}.get(channel, 3)
        pulse = None
        if mode == '1' and int(on) and int(off):
            pulse = [int(on), int(off), stamp]
        active.append((priority, float(stamp), channel, '#'+argb[2:], pulse))
    if not active:
        return None, False, None
    _, _, channel, color, pulse = max(active, key=lambda command: command[:2])
    return color, channel == '7', pulse


def publish(color, music, track, pulse=None):
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps([time.monotonic(), color, music, track or '', pulse]))
    tmp.replace(STATE)


def monitor18(instance, adb):
    # The initial-boot receiver disables itself after the first installation.
    # Ask Sony to resolve the current theme again after each cold boot.
    try:
        adb('shell', THEME_REFRESH, timeout=8)
    except (RuntimeError, OSError, TimeoutExpired):
        pass
    track = ''
    while instance.poll() is None:
        try:
            dump = adb('shell', LED_QUERY, timeout=3)
            color, music, pulse = sony_light(dump)
            if music or track:
                now = now_playing(adb('shell', 'dumpsys notification', timeout=2))
                track = (now or track) if now is not None else ''
            if instance.poll() is not None:
                return
            publish(color, music, track, pulse)
        except (RuntimeError, OSError, TimeoutExpired):
            pass
        time.sleep(.25)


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
            publish(color, music, track)
        except (RuntimeError, OSError, TimeoutExpired):
            pass  # The reader expires old values when Android goes offline.
        time.sleep(.65)


def light_state():
    try:
        data = json.loads(STATE.read_text())
        if 0 <= time.monotonic() - data[0] < 2.5:
            # Older state files predate the track field.
            return data[1], data[2], data[3] if len(data) > 3 else '', data[4] if len(data) > 4 else None
    except (OSError, ValueError, IndexError, TypeError):
        pass
    return None, False, '', None


def current():
    return light_state()[:3]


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
