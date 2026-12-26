import resolution
import json, signal, fcntl, os, subprocess as sp, platform, time, threading
from pathlib import Path
from adapt import adapt, PROFILE18
from graphics import emulator_env, selected

from firmware import PROFILES, profile

def cpu_args(sdk):
    # Periodic alarms keep classic QEMU responsive during API 18 dexopt.
    if sdk.name=='api18':
        return ['-cpu','cortex-a9','-tb-size','128','-clock','unix']
    return ['-cpu','cortex-a8']

def ready(sdk):
    return sdk is not None and all((sdk/name).is_file() for name in
                                   ('kernel-qemu','ramdisk.img','system.img','userdata.img'))

TOOLS=Path('/sdk/tools')
ROOT=Path('/data')
proc=None
active_gpu=None
lease=None
current=None
lock=threading.RLock()

def adb(*args,timeout=6):
    p=sp.run(['adb',*map(str,args)],capture_output=True,timeout=timeout)
    if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace')[:300])
    return p.stdout.decode(errors='replace').strip()

def alive():
    return proc is not None and proc.poll() is None

def launch(d,ram=1024):
    global proc,current,lease,active_gpu
    with lock:
        if alive(): raise ValueError('Ya hay una sesión activa')
        meta=json.loads((d/'meta.json').read_text())
        sdk=profile(meta)
        if not sdk: raise ValueError('No hay perfil de arranque para esta imagen')
        if platform.machine()!='x86_64' or not (TOOLS/'emulator64-arm').exists() or not ready(sdk):
            raise ValueError(f'Falta el motor Goldfish de Linux AMD64 o el SDK {sdk.name}')
        # Classic QEMU treats a stale PID from another container as an active lock.
        # An advisory file lock survives PID namespace changes and expires on exit.
        if lease: lease.close()
        lease=(d/'.lease').open('a')
        fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for disk in ('user.img.lock','sd.img.lock'):
            (d/disk).unlink(missing_ok=True)
        stamp=d/'.profile18'
        upgrade=sdk.name=='api18' and (not stamp.is_file() or stamp.read_text()!=PROFILE18)
        if upgrade or not (d/'bridge-system.img').exists() or not (d/'gold.img').exists():
            adapt(d,sdk)
        current=d
        adb('start-server')
        if not (d/'sd.img').exists():
            sp.run(['/usr/sbin/mkfs.fat','-C',d/'sd.img','524288'],check=True)
        mode=selected(d)
        gpu='swiftshader' if mode=='software' else 'host'
        args=[TOOLS/'emulator64-arm','-sysdir',sdk,'-system',d/'bridge-system.img',
              '-kernel',sdk/'kernel-qemu','-ramdisk',d/'gold.img','-data',d/'user.img',
              '-initdata',sdk/'userdata.img','-sdcard',d/'sd.img','-dns-server','1.1.1.1,8.8.8.8',
              '-netfast','-prop','wifi.interface=eth0','-fixed-scale','-no-audio','-no-snapshot',
              '-gpu',gpu,'-skin','720x1280','-memory',str(ram),'-partition-size','1600',
              '-show-kernel','-prop','qemu.hw.mainkeys=0','-prop','qemu.sf.lcd_density=320',
              '-prop','dalvik.vm.execution-mode=int:fast','-qemu',*cpu_args(sdk)]
        with (d/'boot.log').open('wb') as log:
            proc=sp.Popen(args,cwd=sdk,stdout=log,stderr=sp.STDOUT,env={**os.environ,**emulator_env(mode),'QT_QPA_PLATFORM_PLUGIN_PATH':str(TOOLS/'lib64/qt/plugins/platforms'),'LD_LIBRARY_PATH':'/sdk/tools/lib64:/sdk/tools/lib64/qt/lib'})

        active_gpu=mode
        print('Graphics mode:', mode, flush=True)
        if sdk.name=='api18':
            threading.Thread(target=watch_timer,args=(proc,),daemon=True).start()
        threading.Thread(target=power_policy,args=(proc,sdk),daemon=True).start()

def check_timer(instance):
    # Classic QEMU can miss an alarm while executing ARM code. Probe its
    # console independently of Android, which may still be starting adbd.
    try:
        adb('emu','avd','status',timeout=3)
    except sp.TimeoutExpired:
        # SIGALRM would terminate a process that has not installed its handler.
        status=Path(f'/proc/{instance.pid}/status').read_text()
        caught=int(status.split('SigCgt:',1)[1].split()[0],16)
        if caught & (1 << (signal.SIGALRM-1)) and instance.poll() is None:
            instance.send_signal(signal.SIGALRM)
            print('Rearmed Goldfish timer after console timeout',flush=True)

def watch_timer(instance):
    while instance.poll() is None:
        time.sleep(8)
        if instance.poll() is not None: return
        try: check_timer(instance)
        except (RuntimeError,OSError): pass

def keep_display_awake():
    # Goldfish boots on AC. Stay-on prevents sleep, but Android still dims
    # the display after its normal timeout. API 16 has content, not settings.
    adb('shell','svc','power','stayon','true',timeout=8)
    try:
        adb('shell','content insert --uri content://settings/system '
            '--bind name:s:screen_off_timeout --bind value:i:2147483647',timeout=8)
    except (RuntimeError,sp.TimeoutExpired) as exc:
        # Keep audio, networking and storage setup independent of brightness.
        print(f'Display timeout: {exc}',flush=True)

def power_policy(instance,sdk):
    import runtime_audio
    legacy=sdk.name=='api16'
    initialized=not legacy
    mounted=False
    monitoring=False
    while instance.poll() is None:
        time.sleep(4)
        try:
            if instance.poll() is not None: return
            if not initialized and adb('shell','getprop init.svc.media',timeout=3)=='running':
                initialized=True
                try: runtime_audio.clock(adb)
                except Exception as exc: print(f'Audio clock: {exc}',flush=True)
            if legacy and not mounted and os.getenv('XPERIA_SDCARD')=='enabled' and adb('shell','getprop dhcp.eth0.result',timeout=3)=='ok':
                import sdcard
                try:
                    sdcard.mount(adb)
                    mounted=True
                except Exception as exc: print(f'microSD mount: {exc}',flush=True)
            if adb('shell','getprop','sys.boot_completed',timeout=3)=='1':
                import illumination
                if not monitoring:
                    monitor=illumination.monitor if legacy else illumination.monitor18
                    threading.Thread(target=monitor,args=(instance,adb),daemon=True).start()
                    monitoring=True
                # Recover an override left by an interrupted host or browser session.
                with lock:
                    if instance is not proc or not alive(): return
                    if not getattr(instance,"window_sized",False):
                        resolution.apply(adb,legacy,current,None)
                keep_display_awake()
                threading.Thread(target=runtime_audio.sony,args=(instance,adb),daemon=True).start()
                if adb('shell','getprop','dhcp.eth0.result',timeout=3)!='ok':
                    adb('shell','svc','wifi','enable',timeout=12)
                for _ in range(15):
                    if instance.poll() is not None: return
                    time.sleep(2)
                    if adb('shell','getprop','dhcp.eth0.result',timeout=3)=='ok':
                        adb('shell','setprop net.dns1 10.0.2.3; setprop net.eth0.dns1 10.0.2.3; ndc resolver setifdns eth0 10.0.2.3; ndc resolver setdefaultif eth0')
                        if os.getenv('XPERIA_SDCARD')=='enabled':
                            try:
                                if not mounted:
                                    import sdcard
                                    sdcard.mount(adb,secondary=not legacy)
                                    mounted=True
                                card='/storage/sdcard0' if legacy else '/storage/removable/sdcard1'
                                adb('shell',f'am broadcast -a android.intent.action.MEDIA_MOUNTED -d file://{card}',timeout=60)
                            except Exception as exc: print(f'microSD: {exc}',flush=True)
                        if not legacy: return
                        try:
                            import dlna
                            dlna.start(adb)
                        except Exception as exc:
                            print(f"DLNA unavailable: {exc}",flush=True)
                        break
                return
        except (RuntimeError,sp.TimeoutExpired): pass

def stop():
    with lock:
        if alive():
            try: adb('shell','sync',timeout=3)
            except Exception: pass
            try: adb('emu','kill',timeout=2)
            except Exception: proc.terminate()
            try: proc.wait(8)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()

if __name__=='__main__':
    launch(next(ROOT.glob('*/meta.json')).parent)
    proc.wait()
