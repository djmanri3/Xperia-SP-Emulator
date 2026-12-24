import socket,struct,io
from PIL import Image

def capture():
    with socket.create_connection(('127.0.0.1',5037),timeout=4) as s:
        with s.makefile('rb') as f:
            for cmd in [b'host:transport:emulator-5554',b'framebuffer:']:
                s.sendall(b'%04x'%len(cmd)+cmd)
                if f.read(4)!=b'OKAY': raise OSError('ADB no disponible')
            ver,bpp,size,w,h,*colors=struct.unpack('<13I',f.read(52))
            if ver!=1 or size>5_000_000 or w*h!=720*1280: raise ValueError((ver,bpp,size,w,h))
            raw=f.read(size)
            mode='RGB' if bpp==32 else 'RGB'
            return Image.frombytes(mode,(w,h),raw,'raw',('RGBX' if colors[0]==0 else 'BGRX') if bpp==32 else 'BGR;16')
if __name__=='__main__': capture().save('/tmp/screen.png')
