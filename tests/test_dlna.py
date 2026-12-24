import unittest
from unittest.mock import patch, Mock
from backend.dlna import prepare, start

class DLNATests(unittest.TestCase):
    def test_servers_with_same_port(self):
        rules,data=prepare(['192.168.1.7 8200 MediaServer uuid:a /root.xml',
                            '192.168.1.9 8200 MediaRenderer uuid:b /device.xml'])
        self.assertEqual(len(data),2048)
        self.assertIn(b'http://10.0.2.16:8200/root.xml',data[:1024])
        self.assertIn(b'http://10.0.2.17:8200/device.xml',data[1024:])
        self.assertEqual((data[0],data[1024]),(0,1))
        self.assertIn('192.168.1.9:8200',rules[-1])

    def test_invalid_targets(self):
        for endpoint in ['127.0.0.1 80','169.254.169.254 80','8.8.8.8 53',
                         '192.168.1.7 65536','192.168.1.7 80;id']:
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                prepare([endpoint+' MediaServer uuid:a /root.xml'])

    @patch.dict('os.environ',{'XPERIA_OFFLINE':'true'})
    def test_offline(self):
        adb=Mock()
        start(adb)
        adb.assert_not_called()
