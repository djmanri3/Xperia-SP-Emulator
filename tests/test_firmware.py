import hashlib,io,json,struct,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from backend.firmware import prepare,unsin

def sin(blocks,sector=False):
    table=b''.join(struct.pack('>IIB',offset,len(data),32)+hashlib.sha256(data).digest() for offset,data in blocks)
    head=bytearray(15)
    head[0]=2
    head[8]=8 if sector else 0
    head[2:6]=struct.pack('>I',len(table)+15)
    head[11:]=struct.pack('>I',len(table))
    return head+table+b''.join(d for _,d in blocks)

class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.img=self.root/'test.img'

    def test_sparse(self):
        payload=sin([(0,bytes(16)),(0,b'one'),(1,b'two')],True)
        self.assertEqual(unsin(io.BytesIO(payload),self.img),3)
        self.assertEqual(self.img.read_bytes(),b'one'+bytes(4093)+b'two')

    def test_corruption(self):
        payload=sin([(0,b'one')])
        payload[-1]^=1
        with self.assertRaisesRegex(ValueError,'SHA-256'): unsin(io.BytesIO(payload),self.img)

    def test_overlap(self):
        with self.assertRaisesRegex(ValueError,'Solapamiento'):
            unsin(io.BytesIO(sin([(0,b'one'),(2,b'two')])),self.img)

    def test_ftf(self):
        src=self.root/'firmware.ftf'
        with zipfile.ZipFile(src,'w') as f:
            f.writestr('kernel.sin',sin([(0,b'kernel')]))
            f.writestr('META-INF/MANIFEST.MF','device: C5303\r\nversion: 12.0.A.1.257\r\n')
            f.writestr('../escape',b'no')
        m=prepare(src,self.root/'images')
        self.assertEqual(m['model'],'C5303')
        self.assertEqual((self.root/'images'/m['id']/'original.ftf').read_bytes(),src.read_bytes())
        self.assertFalse(list(self.root.rglob('escape')))
        self.assertNotEqual(m['id'],prepare(src,self.root/'images')['id'])

    @patch('backend.firmware.has_walkman',return_value=True)
    @patch('backend.firmware.props')
    def test_import_adds_independent_walkman(self, props, has_walkman):
        root=self.root/'images'
        for release in ('4.1.2','4.3'):
            props.return_value={'ro.product.model':'C5303','ro.build.version.release':release}
            self.img.write_bytes(b'original')
            result=prepare(self.img,root)
            normal=root/result['id']
            music=root/result['walkmanId']
            meta=json.loads((music/'meta.json').read_text())
            self.assertEqual(meta['variant'],'walkman')
            self.assertEqual(meta['sourceId'],normal.name)
            self.assertEqual(meta['android'],release)
            self.assertEqual((music/'system.img').read_bytes(),b'original')
            (music/'system.img').write_bytes(b'edited')
            self.assertEqual((normal/'system.img').read_bytes(),b'original')
            self.assertEqual((normal/'original.img').read_bytes(),b'original')
        self.assertEqual(len(list(root.glob('*/meta.json'))),4)

    @patch('backend.firmware.has_walkman',return_value=False)
    @patch('backend.firmware.props')
    def test_no_walkman_for_unsupported_or_missing_app(self, props, has_walkman):
        self.img.write_bytes(b'image')
        for model,release in [('C5303','4.4'),('C6603','4.3'),('C5303','4.3')]:
            props.return_value={'ro.product.model':model,'ro.build.version.release':release}
            self.assertNotIn('walkmanId',prepare(self.img,self.root/'images'))
        has_walkman.assert_called_once()

    @patch('backend.firmware.has_walkman',return_value=True)
    @patch('backend.firmware.props',return_value={'ro.product.model':'C5303','ro.build.version.release':'4.3'})
    def test_failed_companion_copy_is_not_published(self, props, has_walkman):
        self.img.write_bytes(b'image')
        root=self.root/'images'
        with patch('backend.firmware.stage_walkman',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                prepare(self.img,root)
        self.assertFalse(list(root.iterdir()))

    def test_reject(self):
        self.img.write_bytes(bytes(1024))
        with self.assertRaises(ValueError): prepare(self.img,self.root/'images')
        self.assertFalse(list((self.root/'images').iterdir()))
