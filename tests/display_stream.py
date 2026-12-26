"""Run inside the application image with python3 - < tests/display_stream.py."""
import ctypes as c
import io
import os
import subprocess
from pathlib import Path
from PIL import Image
import threading
import time
import unittest

import display


class CaptureTests(unittest.TestCase):
    def setUp(self):
        display.latest = b'first'
        display.stamp = '1'
        display.last_request = time.monotonic()

    def test_native_capture(self):
        # Private Xvfb with a known solid color, no guest or GPU required.
        os.environ['DISPLAY'] = ':19'
        server = subprocess.Popen(['Xvfb', ':19', '-screen', '0', '1100x1600x24', '-nolisten', 'tcp'])
        self.addCleanup(server.wait, 5)
        self.addCleanup(server.terminate)
        for _ in range(100):
            if Path('/tmp/.X11-unix/X19').is_socket():
                break
            time.sleep(.025)
        x = c.CDLL('libX11.so.6')
        x.XOpenDisplay.restype = c.c_void_p
        d = c.c_void_p(x.XOpenDisplay(None))
        self.assertTrue(d)
        self.addCleanup(x.XCloseDisplay, d)
        root = x.XDefaultRootWindow(d)
        win = x.XCreateSimpleWindow(d, root, 20, 20, 720, 1280, 0, 0, 0xff0000)
        x.XMapWindow(d, win)
        x.XSync(d, 0)
        capture = c.CDLL('/app/capture.so').capture_frame
        capture.restype = c.c_long
        ptr = c.c_void_p()
        size = capture(2, c.byref(ptr), 0)
        self.assertGreater(size, 0)
        image = Image.open(io.BytesIO(c.string_at(ptr, size)))
        self.assertEqual(image.size, (450, 800))
        red, green, blue = image.getpixel((225, 400))
        self.assertTrue(red > 240 and green < 10 and blue < 10)
        self.assertEqual(capture(0, c.byref(ptr), 0), 0)
        # Switching quality must refresh a still screen in both directions.
        for full, expected in [(1, (720, 1280)), (0, (450, 800))]:
            size = capture(0, c.byref(ptr), full)
            self.assertGreater(size, 0)
            image = Image.open(io.BytesIO(c.string_at(ptr, size)))
            self.assertEqual(image.size, expected)
            self.assertEqual(capture(0, c.byref(ptr), full), 0)
        x.XSetWindowBackground(d, win, 0x0000ff)
        x.XClearWindow(d, win)
        x.XSync(d, 0)
        self.assertGreater(capture(0, c.byref(ptr), 0), 0)

    def test_static_screen_does_not_repeat_jpeg(self):
        response = display.frame('1')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.headers['x-stamp'], '1')

    def test_multiple_readers_and_slow_client(self):
        def publish():
            with display.changed:
                display.latest = b'newest'
                display.stamp = '3'
                display.changed.notify_all()

        timer = threading.Timer(.04, publish)
        timer.start()
        self.assertEqual(display.frame('1').body, b'newest')
        timer.join()
        self.assertEqual(display.frame('2').body, b'newest')
        self.assertEqual(display.frame().headers['x-stamp'], '3')

    def test_no_device(self):
        display.latest = None
        self.assertEqual(display.frame().status_code, 503)


unittest.main()
