import struct
import unittest
from unittest.mock import Mock

from backend.illumination import intensity, read_guest, walkman_color


class LightTests(unittest.TestCase):
    def test_theme_and_owner(self):
        skin = 'enabled -> /data/resource-cache/system@app@GreenTheme.apk@idmap\r\n'
        adb = Mock(return_value=skin + '<string name="audio">com.other</string>')
        self.assertEqual(read_guest(adb), ('#31cf18', (), False))
        adb.assert_called_once()
        info = skin + '<string name="audio">com.sonyericsson.music</string>'
        dump = ('u0_a48 2055 62 S com.sonyericsson.music\n'
                'Global session refs:\n 29 2055 2\nHardware status: 0\n'
                ' 0 576 3 1 0x00000003 29 1024 12288 A 0 3 44100\n'
                'mCurrentFocus=Window{abc com.sonyericsson.music/com.sonyericsson.music.MusicActivity paused=false}')
        for session, expected in [('29', {29}), ('30', set())]:
            adb.side_effect = [info, dump.replace('29 1024', session + ' 1024')]
            self.assertEqual(read_guest(adb), ('#31cf18', expected, True))

    def test_player_gradient(self):
        image = Mock(size=(450, 800))
        image.getpixel.side_effect = lambda xy: (150,42,180) if xy == (8,110) else (137,107,45)
        self.assertEqual(walkman_color(image), '#ffc754')
        image.getpixel.side_effect = lambda xy: (0,0,0)
        self.assertIsNone(walkman_color(image))

    def test_stereo_levels_ignore_headers(self):
        silent = struct.pack('<HHhh', 65535, 4, 0, 0)
        self.assertEqual(intensity(silent), 0)
        self.assertEqual(intensity(silent + struct.pack('<HHhh', 10, 4, 0, -8192)), .5)
