import hashlib, json, os, re, shutil, struct, subprocess, sys, tempfile, uuid, zipfile
from pathlib import Path

GiB = 1 << 30

PROFILES={'4.1.2':Path('/sdk/api16'),'4.3':Path('/sdk/api18')}

def profile(meta):
    if meta.get('model') in ('C5302','C5303','C5306'):
        return PROFILES.get(meta.get('android'))

def has_walkman(img):
    result=subprocess.run(['/usr/sbin/debugfs','-R','stat /app/SemcMusic.apk',img],
                          capture_output=True,timeout=10)
    return b'Type: regular' in result.stdout

def stage_walkman(source,meta,staging):
    key=uuid.uuid4().hex
    dest=staging/key
    dest.mkdir()
    shutil.copyfile(source/'system.img',dest/'system.img')
    variant=dict(meta,id=key,variant='walkman',sourceId=meta['id'],
                 build=(meta.get('build') or meta['android'])+' · WALKMAN')
    (dest/'meta.json').write_text(json.dumps(variant))
    return dest

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def unsin(src, dest):
    head = src.read(15)
    check(len(head)==15 and head[0]==2 and not head[1] and not head[10], "Se requiere SIN v2 sin compresión")
    size = int.from_bytes(head[2:6], 'big')
    n = int.from_bytes(head[11:], 'big')
    check(0<n<=size-15 and size<=16<<20, "Cabecera SIN inválida")
    table = src.read(n)
    check(len(src.read(size-15-n))==size-15-n, "Cabecera truncada")
    i = last = total = 0
    with dest.open('xb') as out:
        while i<n:
            offset, length, digest = struct.unpack_from('>IIB',table,i)
            if head[8] == 8: offset *= 4096
            check(digest==32 and 0<length<=32<<20 and offset+length<=8*GiB, "Bloque SIN inválido")
            buf = src.read(length)
            check(len(buf)==length and hashlib.sha256(buf).digest()==table[i+9:i+41], f"SHA-256 incorrecto en bloque {i//41}")
            total += length
            check(total<=4*GiB,"SIN demasiado grande")
            if i or length!=16 or n==41:
                check(offset>=last,"Solapamiento de bloques")
                out.seek(offset)
                out.write(buf)
                last=offset+length
            i+=41
        check(not src.read(1) and last,"Longitud SIN inesperada")
        out.seek(0)
    with dest.open('rb+') as out:
        sb=out.read(2048)[1024:]
        if sb[56:58]==b'\x53\xef':
            shift=int.from_bytes(sb[24:28],'little')
            check(shift<=6,"Tamaño de bloque inválido")
            length=int.from_bytes(sb[4:8],'little')*(1024<<shift)
            check(0<length<=8*GiB,"Tamaño ext4 inválido")
            out.truncate(length)
    return i//41

def props(img):
    with img.open('rb') as f:
        f.seek(1080)
        check(f.read(2)==b'\x53\xef','Se requiere system.img ext4 sin comprimir')
        # Flush the extracted image before the timed debugfs probes.
        os.fsync(f.fileno())
    p=subprocess.run(['/usr/sbin/debugfs','-R','cat /build.prop',img],capture_output=True,timeout=10)
    return dict(re.findall(r'^([\w.]+)=([^\r\n]*)',p.stdout[:65536].decode(errors='replace'),re.M))

def prepare(src,root,name=None):
    name=name or src.name
    ext=Path(name).suffix.lower()
    check(ext in ('.ftf','.sin','.img') and 0<src.stat().st_size<=4*GiB,'Archivo no válido o mayor de 4 GiB')
    root.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        d=Path(temp)/'content'
        d.mkdir()
        original=d/('original'+ext)
        shutil.copyfile(src,original)
        original.chmod(0o400)
        with original.open('rb') as f:
            sha=hashlib.file_digest(f,'sha256').hexdigest()
        meta=dict(id=uuid.uuid4().hex,name=name,sha256=sha,blocks={})
        if ext=='.ftf':
            with zipfile.ZipFile(original) as z:
                check(len(z.infolist())<=256 and sum(x.file_size for x in z.infolist())<=5*GiB,'FTF excesivo')
                for item in z.infolist():
                    key=item.filename.lower()
                    if key=='meta-inf/manifest.mf' and item.file_size<8192:
                        manifest=dict(re.findall(r'([\w-]+): ([^\r\n]+)',z.read(item).decode(errors='replace')))
                        meta.update(model=manifest.get('device'),region=manifest.get('branding'),build=manifest.get('version'))
                    if key in ['kernel.sin','system.sin','userdata.sin','cache.sin','fotakernel.sin']:
                        with z.open(item) as f:
                            meta['blocks'][key]=unsin(f,d/(key[:-4]+'.img'))
        elif ext=='.sin':
            key=Path(name).stem.lower()
            key=key if key in ['kernel','userdata','cache','system'] else 'partition'
            with original.open('rb') as f:
                meta['blocks'][key]=unsin(f,d/(key+'.img'))
        else:
            os.link(original,d/'system.img')
        if (d/'system.img').exists():
            p=props(d/'system.img')
            meta.update(android=p.get('ro.build.version.release'),model=p.get('ro.product.model') or meta.get('model'),build=p.get('ro.build.display.id') or meta.get('build'),board=p.get('ro.board.platform'))
        check(meta['blocks'] or meta.get('android'),'No se reconoce la partición Android')
        (d/'meta.json').write_text(json.dumps(meta))
        # Keep both installations out of the selector until copying succeeds.
        # As for a normal import, engine.launch builds the derivative on first use.
        companion=None
        if profile(meta) and has_walkman(d/'system.img'):
            companion=stage_walkman(d,meta,Path(temp))
        original_dir=root/meta['id']
        d.rename(original_dir)
        if companion:
            try:
                companion.rename(root/companion.name)
            except OSError:
                original_dir.rename(d)
                raise
            return dict(meta,walkmanId=companion.name)
        return meta

if __name__=='__main__':
    print(json.dumps(prepare(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
