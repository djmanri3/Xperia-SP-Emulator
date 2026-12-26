import json
import struct
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from backend import illumination
from backend.illumination import current, intensity, now_playing, read_guest, walkman_color

NOTIFY = ('Current Notification List:\n'
          '  NotificationRecord{41593ea0 pkg=com.sonyericsson.music user=UserHandle{0} id=1\n'
          '    tickerText=Rihanna - Where Have You Been?\n')


class LightTests(unittest.TestCase):
    def test_theme_and_owner(self):
        skin = 'enabled -> /data/resource-cache/system@app@GreenTheme.apk@idmap\r\n'
        adb = Mock(return_value=skin + '<string name="audio">com.other</string>')
        self.assertEqual(read_guest(adb), ('#31cf18', (), False, ''))
        adb.assert_called_once()
        info = skin + '<string name="audio">com.sonyericsson.music</string>'
        dump = ('u0_a48 2055 62 S com.sonyericsson.music\n'
                'Global session refs:\n 29 2055 2\nHardware status: 0\n'
                ' 0 576 3 1 0x00000003 29 1024 12288 A 0 3 44100\n'
                'mCurrentFocus=Window{abc com.sonyericsson.music/com.sonyericsson.music.MusicActivity paused=false}')
        for session, expected in [('29', {29}), ('30', set())]:
            adb.side_effect = [info, dump.replace('29 1024', session + ' 1024'), NOTIFY]
            self.assertEqual(read_guest(adb), ('#31cf18', expected, True, 'Rihanna - Where Have You Been?'))

    def test_now_playing(self):
        # The ticker holds 'Artist - Title' while playing and is cleared
        # (null) while paused; a missing record means the player was closed.
        self.assertEqual(now_playing(NOTIFY), 'Rihanna - Where Have You Been?')
        self.assertEqual(now_playing(NOTIFY.replace('Rihanna - Where Have You Been?', 'null')), '')
        self.assertIsNone(now_playing('Current Notification List:\n  (nothing)\n'))
        self.assertIsNone(now_playing(NOTIFY.replace('com.sonyericsson.music', 'com.other')))

    def test_api18_channels(self):
        read = illumination.sony_light
        theme = 'LED 3 ff006cff 0 0 0 1.0\r\n'
        button = 'LED 2 0022bb44 0 0 0 2.0\r\n'
        music = 'LED 7 ffd773ff 0 0 0 3.0\r\n'
        pulse = 'LED 4 00ff0000 1 400 600 4.0\r\n'
        self.assertEqual(read('LED 7 invalid'), (None, False, None))
        self.assertEqual(read(theme + button.replace('0022bb44','00000000')), ('#006cff', False, None))
        self.assertEqual(read(button + theme), ('#22bb44', False, None))
        self.assertEqual(read(music + button + theme), ('#d773ff', True, None))
        self.assertEqual(read(pulse + music + theme), ('#ff0000', False, [400, 600, '4.0']))
        self.assertEqual(now_playing(NOTIFY.replace('NotificationRecord{', 'NotificationRecord(0x')),
                         'Rihanna - Where Have You Been?')

    @patch.object(illumination.time, 'sleep')
    @patch.object(illumination, 'publish')
    def test_api18_monitor(self, publish, sleep):
        instance = Mock()
        instance.poll.side_effect = [None, None, None, None, 0]
        adb = Mock(side_effect=['Broadcast completed', 'LED 7 ffd773ff 0 0 0 3.0', NOTIFY,
                                'LED 3 ff006cff 0 0 0 1.0', ''])
        illumination.monitor18(instance, adb)
        self.assertIn('com.sonyericsson.illumination.service/.IlluminationReceiver',
                      adb.call_args_list[0].args[1])
        self.assertEqual([call.args for call in publish.call_args_list], [
            ('#d773ff', True, 'Rihanna - Where Have You Been?', None),
            ('#006cff', False, '', None)])

    def test_current_state(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'illumination.json'
            with patch.object(illumination, 'STATE', path):
                self.assertEqual(current(), (None, False, ''))  # Missing file.
                path.write_text(json.dumps([time.monotonic(), '#00aeff', True, 'A - B']))
                self.assertEqual(current(), ('#00aeff', True, 'A - B'))
                path.write_text(json.dumps([time.monotonic(), '#00aeff', False]))  # Legacy.
                self.assertEqual(current(), ('#00aeff', False, ''))
                illumination.publish('#22bb44', False, '', [400, 600, '4.0'])
                self.assertEqual(illumination.light_state(), ('#22bb44', False, '', [400, 600, '4.0']))
                path.write_text(json.dumps([time.monotonic() - 10, '#00aeff', True, 'A - B']))
                self.assertEqual(current(), (None, False, ''))  # Stale.

    def test_player_gradient(self):
        image = Mock(size=(450, 800))
        image.getpixel.side_effect = lambda xy: (150,42,180) if xy == (8,110) else (137,107,45)
        self.assertEqual(walkman_color(image), '#ffc754')
        image.size = (720, 1280)
        image.getpixel.side_effect = lambda xy: (150,42,180) if xy == (13,176) else (137,107,45)
        self.assertEqual(walkman_color(image), '#ffc754')
        image.getpixel.side_effect = lambda xy: (0,0,0)
        self.assertIsNone(walkman_color(image))

    def test_stereo_levels_ignore_headers(self):
        silent = struct.pack('<HHhh', 65535, 4, 0, 0)
        self.assertEqual(intensity(silent), 0)
        self.assertEqual(intensity(silent + struct.pack('<HHhh', 10, 4, 0, -8192)), .5)
