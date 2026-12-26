import io,json,time,shutil,tempfile,os,re,subprocess,threading,zipfile
from pathlib import Path
from fastapi import FastAPI,Request,Response,HTTPException
from starlette.concurrency import run_in_threadpool
from firmware import prepare,GiB
import engine as e
import graphics
import resolution
from frame import capture
from sound import Mixer

app=FastAPI()
mixer=Mixer()
busy=threading.Lock()
ROOT=e.ROOT

def directory(key):
    if not re.fullmatch('[a-f0-9]{32}',key) or not (ROOT/key/'meta.json').is_file():
        raise ValueError('Instalación desconocida')
    return ROOT/key

@app.exception_handler(Exception)
async def error(request,exc):
    return Response(str(exc)[:400],status_code=400)

@app.on_event('shutdown')
def quit():
    e.stop()

@app.get('/status')
def status():
    items=[]
    for f in ROOT.glob('*/meta.json'):
        m=json.loads(f.read_text())
        m['gpu']=graphics.preference(f.parent)
        m['saved']=(f.parent/'saved').is_dir()
        m['compatible']=e.ready(e.profile(m))
        items.append(m)
    running=e.alive()
    state='Apagado'
    if running:
        state='Iniciando'
        try:
            if e.adb('shell','getprop','sys.boot_completed',timeout=2)=='1': state='En ejecución'
        except Exception: pass
    return dict(items=items,active=e.current.name if running else None,state=state,
                gpuModes=graphics.modes(),activeGpu=e.active_gpu if running else None,
                packets=mixer.packets,audible=time.monotonic()-mixer.last<3,
                engine=(e.TOOLS/'emulator64-arm').exists() and any(map(e.ready,e.PROFILES.values())) and e.platform.machine()=='x86_64')

@app.get('/logs')
def logs(key:str):
    d=directory(key)
    out=''
    log=d/'boot.log'
    if log.exists():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-3200))
            out=f.read().decode(errors='replace')
    if e.alive() and d==e.current:
        try: out+='\n'+e.adb('logcat','-t','36',timeout=3)[-5000:]
        except Exception: pass
    return Response(out or 'Sin registros de arranque.',media_type='text/plain')

@app.post('/upload')
async def upload(request:Request,name:str,kind:str):
    if not busy.acquire(False): raise ValueError('Otra importación en curso')
    try:
        with tempfile.NamedTemporaryFile(dir=ROOT) as f:
            async for chunk in request.stream():
                if f.tell()+len(chunk)>4*GiB or len(name)>240: raise ValueError('Límite de importación excedido')
                f.write(chunk)
            f.flush()
            if kind=='firmware':
                return await run_in_threadpool(prepare,Path(f.name),ROOT,Path(name).name)
            if not e.alive() or not re.fullmatch(r'[A-Za-z0-9_.-]{1,140}',name): raise ValueError('Usa un nombre sin espacios ni caracteres especiales')
            ext=Path(name).suffix.lower()
            if ext=='.apk':
                if not zipfile.is_zipfile(f.name): raise ValueError('APK inválido')
                apk=Path(f.name+'.apk')
                os.link(f.name,apk)
                try:
                    result=await run_in_threadpool(e.adb,'install','-r',apk,timeout=180)
                    if 'Success' not in result: raise ValueError(result)
                finally: apk.unlink(missing_ok=True)
            elif ext in ('.mp3','.wav','.ogg','.flac','.mp4','.jpg','.jpeg','.png','.m4a','.3gp'):
                path='/sdcard/'+name
                await run_in_threadpool(e.adb,'push',f.name,path,timeout=180)
                await run_in_threadpool(e.adb,'shell','am','broadcast','-a','android.intent.action.MEDIA_SCANNER_SCAN_FILE','-d','file://'+path)
            else: raise ValueError('Tipo de archivo no admitido')
            return {'ok':True}
    finally: busy.release()

@app.post('/machine')
def machine(body:dict):
    d=directory(body['id'])
    cmd=body['cmd']
    with e.lock:
        if e.alive() and d!=e.current: raise ValueError('Apaga primero la sesión activa')
        if cmd=='graphics':
            graphics.save_preference(d,body.get('mode'))
            return {'ok':True}
        if cmd in ('stop','restart'): e.stop()
        if cmd in ('start','restart'):
            e.launch(d,max(512,min(1024,int(body.get('ram',1024)))))
        elif cmd in ('save','restore','reset'):
            if e.alive(): raise ValueError('Apaga el dispositivo antes de modificar los datos')
            saved=d/'saved'
            disks=['user.img','sd.img']
            if cmd=='reset':
                for name in disks: (d/name).unlink(missing_ok=True)
            else:
                src,dst=(d,saved) if cmd=='save' else (saved,d)
                if not all((src/k).exists() for k in disks): raise ValueError('No hay datos disponibles')
                dst.mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory(dir=d) as tmp:
                    for k in disks: shutil.copyfile(src/k,Path(tmp)/k)
                    for k in disks: (Path(tmp)/k).replace(dst/k)
        elif cmd!='stop': raise ValueError('Operación no admitida')
    return {'ok':True}

# Internal endpoint. The web gateway owns the browser connection and resets
# the override when it closes, including on tab reload.
@app.post('/resolution')
def resize(body:dict):
    with e.lock:
        if not e.alive() or body.get('id')!=e.current.name:
            raise ValueError('La sesión de Android ha cambiado')
        size=None if body.get('reset') is True else resolution.fit(body.get('width'),body.get('height'))
        legacy=json.loads((e.current/'meta.json').read_text())['android']=='4.1.2'
        resolution.apply(e.adb,legacy,e.current,size)
        e.proc.window_sized=bool(size)
        return size or (720,1280)

@app.post('/control')
def control(b:dict):
    if not e.alive(): raise ValueError('Dispositivo apagado')
    k=b['type']
    # Media keys 86-88 and 126-127 drive the browser media controls (Media
    # Session); 85 is the play/pause toggle used by the lock screen too.
    if k=='key' and b['code'] in (3,4,24,25,26,27,66,67,82,85,86,87,88,126,127,187,19,20,21,22,23):
        if b['code']==26:
            e.adb('emu','event','send','1:116:1','0:0:0','1:116:0','0:0:0')
        else:
            e.adb('shell','input','keyevent',int(b['code']))
    elif k=='sound-enhancement':
        with e.lock:
            if not e.alive() or json.loads((e.current/'meta.json').read_text()).get('variant')!='walkman':
                raise ValueError('Selecciona el perfil WALKMAN')
            from walkman import open_enhancement
            open_enhancement(e.adb)
    elif k=='touch':
        coords=[max(0,min(int(x),719 if i%2==0 else 1279)) for i,x in enumerate(b['points'])]
        if len(coords) not in (2,4): raise ValueError('Coordenadas inválidas')
        e.adb('shell','input','tap' if len(coords)==2 else 'swipe',*coords)
    elif k=='text' and re.fullmatch('[a-zA-Z0-9 .@_-]{1,160}',b['text']):
        e.adb('shell','input','text',b['text'].replace(' ','%s'))
    elif k=='battery': e.adb('emu','power','capacity',max(0,min(100,int(b['level']))))
    elif k=='charge': e.adb('emu','power','ac','on' if b['on'] else 'off')
    elif k=='tilt': e.adb('emu','sensor','set','acceleration','9.8:0:0' if b['on'] else '0:9.8:0')
    else: raise ValueError('Entrada no válida')
    return {'ok':True}

@app.get('/frame')
def frame():
    if not e.alive(): raise HTTPException(409)
    try: img=capture()
    except Exception: raise HTTPException(503)
    buf=io.BytesIO()
    img.save(buf,'JPEG',quality=84)
    return Response(buf.getvalue(),media_type='image/jpeg')

@app.get('/pcm')
def pcm(wait:bool=False):
    return Response(mixer.drain(timeout=.4 if wait else 0),media_type='application/octet-stream')
