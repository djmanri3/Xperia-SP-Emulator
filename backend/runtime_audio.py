"""Legacy output timing and Sony headphone routing for supported builds."""
from pathlib import Path
import hashlib
import re
import tempfile
import time

LEGACY='e0237e53c67a38c5891142c7732dec88c2abe250eb6372fef4708bb6b9bd5ee9'
TARGET='/system/lib/hw/audio.primary.goldfish.so'


def clock(adb):
    # Only overlay the exact old adapter shipped by this project. The Android
    # system partition stays read-only and the mount disappears at power-off.
    with tempfile.TemporaryDirectory() as d:
        old=Path(d)/'adapter'
        adb('pull',TARGET,old)
        if hashlib.sha256(old.read_bytes()).hexdigest()!=LEGACY: return
    adb('push',Path(__file__).with_name('audio.so'),'/dev/sp-clock.so')
    adb('shell',f'chmod 644 /dev/sp-clock.so; mount -t none -o bind /dev/sp-clock.so {TARGET}')
    if f'tmpfs {TARGET} tmpfs ' not in adb('shell','cat /proc/mounts'):
        raise RuntimeError('Audio adapter mount failed')
    adb('shell','stop media; sleep 1; start media',timeout=6)
    print('Real-time audio adapter loaded from RAM',flush=True)


def active_sessions(processes,flinger):
    pids={row.split()[1] for row in processes.splitlines()
          if row.split() and row.split()[-1]=='com.sonyericsson.music' and len(row.split())>=2}
    music={int(sid) for sid,pid in re.findall(r'(?m)^\s*(\d+)\s+(\d+)\s+\d+\s*$',flinger.split('Hardware status:')[0]) if pid in pids}
    active={int(s) for s in re.findall(r'(?m)^\s*\d+\s+\d+\s+3\s+\d+\s+0x[0-9a-fA-F]+\s+(\d+)\s+\d+\s+\d+\s+A\s',flinger)}
    return music & active


def missing_sessions(processes,flinger):
    present={int(group.split(':',1)[0]) for group in flinger.split('Effects for session ')[1:]
             if '- name: Preeffect' in group.split('Output thread')[0]}
    return active_sessions(processes,flinger)-present


def sony(instance,adb):
    # IAudioService.setWiredDeviceConnectionState(int,int,String) is build-specific.
    if adb('shell','getprop ro.product.model')!='C5303':
        return
    build=adb('shell','getprop ro.build.display.id')
    transaction={'12.0.A.1.257':66,'12.1.A.1.205':68}.get(build)
    if transaction is None:
        return
    adb('shell',f'service call audio {transaction} i32 8 i32 1 s16 Xperia')
    if build!='12.0.A.1.257':
        return
    # A restarted media service can invalidate WALKMAN's effects session.
    sent={}
    while instance.poll() is None:
        time.sleep(8)
        if instance.poll() is not None: return
        try:
            ps=adb('shell','ps',timeout=3)
            if 'com.sonyericsson.music' not in ps: continue
            mixer=adb('shell','dumpsys media.audio_flinger',timeout=4)
            for sid in missing_sessions(ps,mixer):
                if time.monotonic()-sent.get(sid,-60)<60: continue
                adb('shell','am broadcast -a android.media.action.OPEN_AUDIO_EFFECT_CONTROL_SESSION '
                    '-n com.sonyericsson.soundenhancement/.SoundEnhancementReceiver '
                    '--es android.media.extra.PACKAGE_NAME com.sonyericsson.music '
                    f'--ei android.media.extra.AUDIO_SESSION {sid}')
                sent[sid]=time.monotonic()
        except Exception as exc:
            print(f'Audio session check: {exc}',flush=True)
