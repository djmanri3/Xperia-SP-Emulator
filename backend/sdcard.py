"""Small FUSE 7.12 server for the optional, dedicated Docker bind mount."""
import errno
import os
import socket
import stat
import struct
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

pack = struct.pack
unpack = struct.unpack_from
DIR = os.O_DIRECTORY | os.O_NOFOLLOW
MAX_IO = 131072


def check(ok, error=errno.EINVAL):
    if not ok:
        raise OSError(error, os.strerror(error))


def filename(raw):
    name = raw.partition(b'\0')[0]
    check(name not in (b'', b'.', b'..') and b'/' not in name and len(name)<=255)
    return os.fsdecode(name)


def regular(st):
    return stat.S_ISDIR(st.st_mode) or (stat.S_ISREG(st.st_mode) and st.st_nlink==1)


class Card:
    def __init__(self, root, readonly=False):
        self.root = os.open(root, DIR)
        self.readonly = readonly
        self.nodes = {1: ()}
        self.ids = {(): 1}
        self.handles = {}
        self.serial = 1

    def close(self):
        for fd in self.handles.values():
            if isinstance(fd,int):
                os.close(fd)
        os.close(self.root)

    @contextmanager
    def parent(self, parts):
        # Resolve one component at a time under a pinned directory. Never
        # follow a symlink, including after a rename by the host.
        fd = os.dup(self.root)
        try:
            for part in parts[:-1]:
                child = os.open(part, DIR, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd, parts[-1] if parts else '.'
        finally:
            os.close(fd)

    def info(self, parts):
        with self.parent(parts) as (fd,name):
            st = os.stat(name,dir_fd=fd,follow_symlinks=False)
            check(regular(st),errno.EACCES)
            return st

    def node(self, parts):
        if parts not in self.ids:
            check(len(self.nodes)<250000,errno.ENOSPC)
            self.serial+=1
            self.ids[parts]=self.serial
            self.nodes[self.serial]=parts
        return self.ids[parts]

    def attr(self, parts):
        st=self.info(parts)
        mode=stat.S_IFMT(st.st_mode) | (0o775 if stat.S_ISDIR(st.st_mode) else 0o664)
        if self.readonly: mode &= ~0o222
        return pack('<6Q10I',self.node(parts),st.st_size,st.st_blocks,
                    int(st.st_atime),int(st.st_mtime),int(st.st_ctime),
                    st.st_atime_ns%10**9,st.st_mtime_ns%10**9,st.st_ctime_ns%10**9,
                    mode,st.st_nlink,1000,1015,0,4096,0)

    def entry(self, parts):
        attr=self.attr(parts)
        return pack('<4Q2I',self.node(parts),1,0,0,250000000,250000000)+attr

    def opened(self, value):
        self.serial+=1
        self.handles[self.serial]=value
        return pack('<QII',self.serial,0,0)

    def open(self, parts, flags, create=False):
        access=flags & os.O_ACCMODE
        check(access in (os.O_RDONLY,os.O_WRONLY,os.O_RDWR))
        check(not self.readonly or (not create and not access and not flags & os.O_TRUNC),errno.EROFS)
        if not create: self.info(parts)
        with self.parent(parts) as (parent,name):
            mode=access | os.O_NOFOLLOW | os.O_NONBLOCK
            if create: mode |= os.O_CREAT | os.O_EXCL
            fd=os.open(name,mode,0o664,dir_fd=parent)
        try:
            st=os.fstat(fd)
            check(stat.S_ISREG(st.st_mode) and st.st_nlink==1,errno.EACCES)
            if flags & os.O_TRUNC: os.ftruncate(fd,0)
            return fd
        except Exception:
            os.close(fd)
            raise

    def directory(self, parts):
        entries=[(b'.',4),(b'..',4)]
        with self.parent(parts) as (fd,name):
            child=os.open(name,DIR,dir_fd=fd)
            try:
                with os.scandir(child) as files:
                    for item in files:
                        try: st=item.stat(follow_symlinks=False)
                        except FileNotFoundError: continue
                        if regular(st):
                            entries.append((os.fsencode(item.name),4 if stat.S_ISDIR(st.st_mode) else 8))
            finally:
                os.close(child)
        return entries

    def request(self, op, node, b):
        if op==26: # INIT
            major,minor,ahead,flags=unpack('<4I',b)
            check(major==7 and minor>=12,errno.EPROTO)
            return pack('<IIIIHHI',7,12,min(ahead,MAX_IO),flags & 33,0,0,MAX_IO)
        if op in (18,29):
            handle=self.handles.pop(unpack('<Q',b)[0])
            if isinstance(handle,int): os.close(handle)
            return b''
        if op in (25,30,34,38): return b''
        if op==17:
            s=os.fstatvfs(self.root)
            return pack('<5Q10I',s.f_blocks,s.f_bfree,s.f_bavail,s.f_files,s.f_ffree,
                        s.f_bsize,255,s.f_frsize,0,0,0,0,0,0,0)
        if op in (15,16,28):
            fh,offset,size=unpack('<QQI',b)
            check(size<=MAX_IO)
            handle=self.handles[fh]
            if op==28:
                out=bytearray()
                for i in range(offset,len(handle)):
                    name,kind=handle[i]
                    rec=pack('<QQII',0,i+1,len(name),kind)+name
                    rec+=bytes(-len(rec)%8)
                    if len(out)+len(rec)>size: break
                    out.extend(rec)
                return out
            if op==15: return os.pread(handle,size,offset)
            check(not self.readonly,errno.EROFS)
            check(len(b)==40+size)
            return pack('<II',os.pwrite(handle,b[40:],offset),0)
        if op==20:
            os.fsync(self.handles[unpack('<Q',b)[0]])
            return b''
        parts=self.nodes[node]
        if op==1: return self.entry(parts+(filename(b),))
        if op==3: return pack('<QII',0,250000000,0)+self.attr(parts)
        if op==27: return self.opened(self.directory(parts))
        if op==14: return self.opened(self.open(parts,unpack('<I',b)[0]))
        if op not in (4,8,9,10,11,12,35): raise OSError(errno.ENOSYS,'unsupported')
        check(not self.readonly,errno.EROFS)
        if op==4: # FAT-like fixed owner and mode
            valid,_,fh,size=unpack('<IIQQ',b)
            if valid & 8:
                if valid & 64: os.ftruncate(self.handles[fh],size)
                else:
                    fd=self.open(parts,os.O_WRONLY)
                    try: os.ftruncate(fd,size)
                    finally: os.close(fd)
            if valid & 48:
                st=self.info(parts)
                at,mt=unpack('<QQ',b,32)
                an,mn=unpack('<II',b,56)
                at=time.time_ns() if valid & 128 else at*10**9+an
                mt=time.time_ns() if valid & 256 else mt*10**9+mn
                with self.parent(parts) as (fd,name):
                    os.utime(name,ns=(at if valid&16 else st.st_atime_ns,mt if valid&32 else st.st_mtime_ns),
                             dir_fd=fd,follow_symlinks=False)
            return pack('<QII',0,0,0)+self.attr(parts)
        if op in (35,8):
            target=parts+(filename(b[16:]),)
            fd=self.open(target,unpack('<I',b)[0] if op==35 else os.O_WRONLY,True)
            if op==35: return self.entry(target)+self.opened(fd)
            os.close(fd)
            return self.entry(target)
        if op==9:
            target=parts+(filename(b[8:]),)
            with self.parent(target) as (fd,name): os.mkdir(name,0o775,dir_fd=fd)
            return self.entry(target)
        if op in (10,11):
            target=parts+(filename(b),)
            self.info(target)
            with self.parent(target) as (fd,name):
                (os.unlink if op==10 else os.rmdir)(name,dir_fd=fd)
            return b''
        old,_,new=b[8:].partition(b'\0')
        src=parts+(filename(old),)
        dst=self.nodes[unpack('<Q',b)[0]]+(filename(new),)
        self.info(src)
        try: self.info(dst)
        except FileNotFoundError: pass
        with self.parent(src) as (a,x), self.parent(dst) as (d,y):
            os.rename(x,y,src_dir_fd=a,dst_dir_fd=d)
        for key in list(self.ids):
            if key[:len(src)]==src:
                value=self.ids.pop(key)
                path=dst+key[len(src):]
                self.nodes[value]=path
                self.ids[path]=value
        return b''


def receive(sock,n):
    data=sock.recv(n,socket.MSG_WAITALL)
    if len(data)!=n: raise EOFError()
    return data


def serve(sock,card):
    while True:
        size,op,unique,node=unpack('<IIQQ',receive(sock,40))
        check(40<=size<=140000)
        payload=receive(sock,size-40)
        if op in (2,42): continue
        try:
            result=card.request(op,node,payload)
            status=0
        except OSError as exc:
            status=-(exc.errno or errno.EIO)
            result=b''
        except (ValueError,TypeError,OverflowError,KeyError,struct.error):
            status=-errno.EINVAL
            result=b''
        sock.sendall(pack('<IiQ',16+len(result),status,unique)+result)


def mount(adb,root='/microsd',secondary=False):
    readonly=bool(os.statvfs(root).f_flag & os.ST_RDONLY)
    check(readonly or os.access(root,os.W_OK),errno.EACCES)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen(1)
        listener.settimeout(8)
        ticket=os.urandom(32)
        with tempfile.NamedTemporaryFile() as temp:
            temp.write(pack('!HB',listener.getsockname()[1],readonly | (2 if secondary else 0))+ticket)
            temp.flush()
            adb('push',Path(__file__).with_name('sp-sdcard'),'/dev/sp-sdcard')
            adb('push',temp.name,'/dev/sp-card-key')
        adb('shell',"chmod 600 /dev/sp-card-key; chmod 700 /dev/sp-sdcard; trap '' HUP; /dev/sp-sdcard </dev/sp-card-key >/dev/null 2>&1 & sleep 1")
        sock,_=listener.accept()
    try:
        sock.settimeout(4)
        check(receive(sock,32)==ticket,errno.EACCES)
        status=unpack('<i',receive(sock,4))[0]
        check(status==0,-status)
        sock.settimeout(None)
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        card=Card(root,readonly)
    except Exception:
        sock.close()
        raise
    def run():
        try: serve(sock,card)
        except (EOFError,OSError): pass
        finally:
            sock.close()
            card.close()
    threading.Thread(target=run,daemon=True).start()
    print('microSD mounted '+('read-only' if readonly else 'read/write'),flush=True)
