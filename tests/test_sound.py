import queue
import struct
import threading
import unittest
from unittest.mock import patch

from backend.sound import Mixer


class MixerTests(unittest.TestCase):
    def setUp(self):
        with patch('backend.sound.socket.socket') as sock, patch('backend.sound.threading.Thread'):
            self.mixer = Mixer()
            self.recv = sock.return_value.recvfrom

    def feed(self, *blocks):
        self.recv.side_effect = [(block, ('127.0.0.1', 42)) for block in blocks]
        with self.assertRaises(StopIteration):
            self.mixer.read()

    def test_batch_and_timeout(self):
        self.feed(b'abcd', b'bad', b'efgh')
        header = struct.pack('<HH', 42, 4)
        self.assertEqual(self.mixer.drain(), header + b'abcd' + header + b'efgh')
        self.assertEqual(self.mixer.drain(timeout=.01), b'')

    def test_packet_wakes_waiting_reader(self):
        result = queue.Queue()
        started = threading.Event()

        def reader():
            with self.mixer.ready:
                started.set()
                result.put(self.mixer.drain(timeout=2))

        thread = threading.Thread(target=reader)
        thread.start()
        self.addCleanup(thread.join)
        self.assertTrue(started.wait(1))
        self.feed(b'abcd')
        self.assertEqual(result.get(timeout=1), struct.pack('<HH', 42, 4) + b'abcd')
