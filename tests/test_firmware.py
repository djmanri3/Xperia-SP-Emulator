import hashlib,io,struct,tempfile,unittest,zipfile
from pathlib import Path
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

    def test_reject(self):
        self.img.write_bytes(bytes(1024))
        with self.assertRaises(ValueError): prepare(self.img,self.root/'images')
        self.assertFalse(list((self.root/'images').iterdir()))
