import os
import tempfile
import unittest
from pathlib import Path
from struct import pack,unpack_from
from unittest.mock import patch
from backend.sdcard import Card,filename,mount


class CardTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'card'
        self.root.mkdir()
        self.card=Card(self.root)
        self.addCleanup(self.card.close)

    def test_mount_ticket(self):
        class TicketCaptured(Exception): pass
        def adb(command,source,target):
            if target=='/dev/sp-card-key':
                ticket=Path(source).read_bytes()
                self.assertEqual(len(ticket),35)
                self.assertEqual(ticket[2],expected)
                raise TicketCaptured
        for expected in range(4):
            with self.subTest(flags=expected), patch('backend.sdcard.os.statvfs') as stat:
                stat.return_value.f_flag=os.ST_RDONLY if expected & 1 else 0
                with self.assertRaises(TicketCaptured):
                    mount(adb,self.root,secondary=bool(expected & 2))

    def test_roundtrip(self):
        c=self.card
        folder=c.request(9,1,bytes(8)+'Música local'.encode())
        node=unpack_from('<Q',folder)[0]
        created=c.request(35,node,pack('<4I',os.O_RDWR,0,0,0)+b'one.bin')
        handle=unpack_from('<Q',created,128)[0]
        header=pack('<QQI',handle,0,4)+bytes(20)
        c.request(16,0,header+b'test')
        path=self.root/'Música local'/'one.bin'
        self.assertEqual(path.read_bytes(),b'test')
        path.write_bytes(b'host')
        self.assertEqual(c.request(15,0,header),b'host')
        c.request(18,0,pack('<Q',handle))
        c.request(12,node,pack('<Q',1)+b'one.bin\0two.bin\0')
        self.assertEqual((self.root/'two.bin').read_bytes(),b'host')
        c.request(10,1,b'two.bin')
        self.assertFalse((self.root/'two.bin').exists())

    def test_boundaries(self):
        for raw in (b'..',b'.',b'',b'../outside',b'/etc',b'a/b'):
            with self.assertRaises(OSError): filename(raw)
        outside=self.root.parent/'outside'
        outside.write_text('safe')
        (self.root/'link').symlink_to(outside)
        os.link(outside,self.root/'hard')
        for name in (b'link',b'hard'):
            with self.assertRaises(OSError): self.card.request(1,1,name)
        folder=self.root/'folder'
        folder.mkdir()
        key=self.card.node(('folder',))
        folder.rmdir()
        folder.symlink_to(self.root.parent)
        with self.assertRaises(OSError): self.card.request(1,key,b'outside')
        self.assertEqual(outside.read_text(),'safe')

    def test_readonly(self):
        self.card.readonly=True
        (self.root/'test').write_bytes(b'test')
        self.card.request(1,1,b'test')
        with self.assertRaises(OSError): self.card.request(10,1,b'test')
        with self.assertRaises(OSError): self.card.open(('test',),os.O_WRONLY)
