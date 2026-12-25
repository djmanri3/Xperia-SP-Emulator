import fcntl, os, subprocess as sp, platform, time, threading
from pathlib import Path
from adapt import adapt
from graphics import emulator_env, selected

SDK=Path('/sdk/api16')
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
        if platform.machine()!='x86_64' or not (TOOLS/'emulator64-arm').exists() or not (SDK/'kernel-qemu').exists():
            raise ValueError('Falta el motor Goldfish de Linux AMD64 o el SDK API 16')
        # Classic QEMU treats a stale PID from another container as an active lock.
        # An advisory file lock survives PID namespace changes and expires on exit.
        if lease: lease.close()
        lease=(d/'.lease').open('a')
        fcntl.flock(lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for disk in ('user.img.lock','sd.img.lock'):
            (d/disk).unlink(missing_ok=True)
        if not (d/'bridge-system.img').exists(): adapt(d,SDK)
        current=d
        adb('start-server')
        if not (d/'sd.img').exists():
            sp.run(['/usr/sbin/mkfs.fat','-C',d/'sd.img','524288'],check=True)
        mode=selected(d)
        gpu='swiftshader' if mode=='software' else 'host'
        args=[TOOLS/'emulator64-arm','-sysdir',SDK,'-system',d/'bridge-system.img','-kernel',SDK/'kernel-qemu','-ramdisk',d/'gold.img','-data',d/'user.img','-initdata',SDK/'userdata.img','-sdcard',d/'sd.img','-dns-server','1.1.1.1,8.8.8.8','-netfast','-prop','wifi.interface=eth0','-fixed-scale','-no-audio','-no-snapshot','-gpu',gpu,'-skin','720x1280','-memory',str(ram),'-partition-size','1600','-show-kernel','-prop','qemu.hw.mainkeys=0','-prop','qemu.sf.lcd_density=320','-prop','dalvik.vm.execution-mode=int:fast','-qemu','-cpu','cortex-a8']
        with (d/'boot.log').open('wb') as log:
            proc=sp.Popen(args,cwd=SDK,stdout=log,stderr=sp.STDOUT,env={**os.environ,**emulator_env(mode),'QT_QPA_PLATFORM_PLUGIN_PATH':str(TOOLS/'lib64/qt/plugins/platforms'),'LD_LIBRARY_PATH':'/sdk/tools/lib64:/sdk/tools/lib64/qt/lib'})

        active_gpu=mode
        print('Graphics mode:', mode, flush=True)
        threading.Thread(target=power_policy,args=(proc,),daemon=True).start()

def power_policy(instance):
    import runtime_audio
    initialized=False
    mounted=False
    while instance.poll() is None:
        time.sleep(4)
        try:
            if instance.poll() is not None: return
            if not initialized and adb('shell','getprop init.svc.media',timeout=3)=='running':
                initialized=True
                try: runtime_audio.clock(adb)
                except Exception as exc: print(f'Audio clock: {exc}',flush=True)
            if not mounted and os.getenv('XPERIA_SDCARD')=='enabled' and adb('shell','getprop dhcp.eth0.result',timeout=3)=='ok':
                import sdcard
                try:
                    sdcard.mount(adb)
                    mounted=True
                except Exception as exc: print(f'microSD mount: {exc}',flush=True)
            if adb('shell','getprop','sys.boot_completed',timeout=3)=='1':
                import illumination
                threading.Thread(target=illumination.monitor,args=(instance,adb),daemon=True).start()
                threading.Thread(target=runtime_audio.sony,args=(instance,adb),daemon=True).start()
                adb('shell','svc','power','stayon','true',timeout=8)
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
                                    sdcard.mount(adb)
                                    mounted=True
                                adb('shell','am broadcast -a android.intent.action.MEDIA_MOUNTED -d file:///storage/sdcard0',timeout=15)
                            except Exception as exc: print(f'microSD: {exc}',flush=True)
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
