"""Generate disposable Goldfish derivatives. Never edit the source partitions."""
from pathlib import Path
import json, os, re, io, zipfile, gzip, shutil, subprocess, tempfile, sys

PROFILE18='wifi-wallpaper-pcm-v4'

def profile18_stamp(walkman):
    return PROFILE18+'-headphones-v1' if walkman else PROFILE18

def audio_policy18(walkman):
    policy=Path(__file__).with_name('audio_policy18.conf').read_bytes()
    if not walkman:
        return policy
    # Keep system sounds on the speaker and expose headphones on the same mixer.
    policy,count=re.subn(rb'(?m)^([ \t]+devices[ \t]+AUDIO_DEVICE_OUT_SPEAKER)$',
                         rb'\1|AUDIO_DEVICE_OUT_WIRED_HEADPHONE',policy)
    if count!=1:
        raise ValueError('Salida de audio WALKMAN no disponible')
    return policy

def theme_images(apk):
    with zipfile.ZipFile(io.BytesIO(apk)) as theme:
        for target,resource in [('home','semc_theme_wallpaper.png'),('lock','semc_theme_lockscreen_wallpaper.png')]:
            for entry in theme.infolist():
                if entry.filename.endswith('/'+resource) and entry.file_size<=12*1024*1024:
                    yield f'etc/sp-{target}.png',theme.read(entry)
                    break

def storage18(body):
    # Sony's Dalvik mounts per-user storage in each child of Zygote.
    start=body.index(b'on init\n')
    end=body.index(b'on boot\n',start)
    return body[:start]+b'''on init
    mkdir /mnt/shell/emulated 0700 shell shell
    mkdir /storage/emulated 0555 root root
    mkdir /storage/emulated/legacy 0555 root root
    export EXTERNAL_STORAGE /storage/emulated/legacy
    export EMULATED_STORAGE_SOURCE /mnt/shell/emulated
    export EMULATED_STORAGE_TARGET /storage/emulated
    export SECONDARY_STORAGE /storage/removable/sdcard1
    export EXTERNAL_STORAGE_USB /storage/removable/usbdisk
    symlink /storage/emulated/legacy /sdcard
    symlink /storage/emulated/legacy /mnt/sdcard
    symlink /storage/emulated/legacy /storage/sdcard0
    mkdir /storage/removable 0755 system system
    mkdir /storage/removable/sdcard1 0000 system system
    mkdir /storage/removable/usbdisk 0000 system system
    symlink /storage/removable/usbdisk /storage/usbdisk
    symlink /storage/removable/sdcard1 /storage/sdcard1

on post-fs-data
    mkdir /data/system/users 0775 system system
    mkdir /data/system/users/0 0700 system system
    mkdir /data/app-skin 0771 system system
    mkdir /data/system/runtime-skin 0770 system system
    start sp_wallpaper
    mkdir /data/misc/quipc 0770 gps system
    mkdir /data/misc/gpsone_d 0770 system gps
    mkdir /data/misc/location 0770 gps gps
    mkdir /data/misc/location/mq 0770 gps gps
    mkdir /data/misc/location/xtwifi 0770 gps gps
    mkdir /data/media 0770 media_rw media_rw
    mkdir /data/media/0 0770 media_rw media_rw
    start sdcard
    wait /mnt/shell/emulated/0
    mount none /mnt/shell/emulated/0 /storage/emulated/legacy bind

on property:sys.boot_completed=1
    start sp_wallpaper

on property:init.svc.dhcpcd_eth0=stopped
    start sp_control

service sp_control /system/bin/sh /system/etc/sp-control.sh
    class main
    disabled
    oneshot

service sp_wallpaper /system/bin/sh /system/etc/sp-wallpaper.sh
    class main
    disabled
    oneshot

service sdcard /system/bin/sdcard /data/media /mnt/shell/emulated 1023 1023
    class late_start
    disabled

'''+body[end:body.index(b'# fusewrapped')]

def ramdisk(src,dst,walkman=False):
    api18=src.parent.name=="api18"
    raw=gzip.decompress(src.read_bytes())
    pos=0
    result=bytearray()
    while raw[pos:pos+6]==b'070701':
        h=bytearray(raw[pos:pos+110])
        name=raw[pos+110:pos+110+int(h[94:102],16)]
        start=(pos+110+len(name)+3)&~3
        end=start+int(h[54:62],16)
        body=raw[start:end]
        if api18 and name==b'fstab.goldfish\0':
            body=body.replace(b'/storage/sdcard',b'/storage/removable/sdcard1')
            # SystemUI also queries this volume when no USB disk is attached.
            body+=b'\n/devices/platform/msm_hsusb_host /storage/removable/usbdisk auto nosuid,nodev voldmanaged=usbdisk:auto\n'
        if name==b'init.goldfish.rc\0':
            if api18:
                body=storage18(body)
            else:
                body=body.replace(b'/mnt/sdcard',b'/storage/sdcard0').replace(b'symlink /storage/sdcard0 /sdcard',b'symlink /storage/sdcard0 /sdcard\n    symlink /storage/sdcard0 /mnt/sdcard')
                body+=b'\non post-fs-data\n    mount tmpfs tmpfs /storage mode=0755,uid=0,gid=1000\n    mkdir /storage/sdcard0 0775 system sdcard_rw\n    mount vfat /dev/block/mmcblk0 /storage/sdcard0 nosuid nodev noexec uid=1000,gid=1015,fmask=0002,dmask=0002\n'
            if walkman:
                body+=b"""
on property:init.svc.zygote=running
    start sp_walkman

service sp_walkman /system/bin/sh /system/etc/sp-walkman.sh
    class main
    disabled
    oneshot
"""

        if name==b'init.rc\0':
            body=body.replace(b'chown system system /sys/power/state',b'chown root root /sys/power/state').replace(b'chmod 0660 /sys/power/state',b'chmod 0444 /sys/power/state')
            if walkman:
                body=body.replace(b'service ril-daemon /system/bin/rild\n',
                                      b'service ril-daemon /system/bin/rild\n    disabled\n')
            if api18:
                extra=b':'.join(b'/system/framework/'+jar+b'.jar' for jar in
                    b'telephony-msim qcom.fmradio qcmediaplayer WfdCommon com.sonyericsson.uxp com.sonyericsson.uxpres'.split())
                body=body.replace(b'apache-xml.jar',b'apache-xml.jar:'+extra)
            body=body.replace(b'    mkdir /storage 0751 root sdcard_r',b'    mkdir /storage 0751 root sdcard_r\n    setprop wifi.interface eth0\n')
            body=body.replace(b'    mkdir /data/misc/wifi 0770 wifi wifi', b'    mkdir /data/misc/wifi 0770 wifi wifi\n    mkdir /data/misc/dhcp 0770 dhcp wifi')
            body=body.replace(b'--start-system-server\n',b'--start-system-server\n    setenv LD_PRELOAD /system/lib/libspwifi.so\n')
            body+=b'\nservice dhcpcd_eth0 /system/bin/dhcpcd -ABKL\n    class main\n    disabled\n    oneshot\n\nservice iprenew_eth0 /system/bin/dhcpcd -n\n    class main\n    disabled\n    oneshot\n'
            body+=b'''
on property:sys.boot_completed=1
    start sp_wifi

service sp_wifi /system/bin/sh /system/bin/svc wifi enable
    class main
    disabled
    oneshot

on property:dhcp.eth0.result=ok
    setprop net.dns1 10.0.2.3
    setprop net.eth0.dns1 10.0.2.3
'''
            if not api18: body=body.replace(b'framework.jar:',b'framework.jar:/system/framework/framework_ext.jar:')
        h[54:62]=b'%08x'%len(body)
        result+=h+raw[pos+110:start]+body
        result+=bytes(-len(result)%4)
        pos=(end+3)&~3
    if (b'telephony-msim.jar' if api18 else b'framework_ext.jar') not in result: raise ValueError('Ramdisk no compatible')
    dst.write_bytes(gzip.compress(result))

def debug(img,cmd,write=False):
    return subprocess.run(['/usr/sbin/debugfs',*(['-w'] if write else []),'-R',cmd,img],capture_output=True,check=True,timeout=20).stdout

WALKMAN_APPS=set("""
AudioEffectService BlackThemeBlueAccent DefaultContainerService DownloadProvider DrmProvider
FusedLocation InputDevices MediaProvider MusicFX SemcIllumination SemcMusic
SettingsProvider Shell SoundEnhancement SystemUI UserDictionaryProvider textinput-tng
""".split())

def trim_walkman(img):
    # Sony also installs bundled third-party apps into /data on first boot.
    def apps():
        paths=set()
        for directory in ('/app','/etc/customization/applications','/etc/product/applications'):
            for row in debug(img,'ls -p '+directory).decode().splitlines():
                fields=row.split('/')
                if len(fields)<7 or fields[1]=='0' or not fields[5].endswith(('.apk','.odex')):
                    continue
                if not re.fullmatch(r'[A-Za-z0-9._+-]+',fields[5]):
                    raise ValueError('Nombre de aplicación inesperado')
                paths.add(directory+'/'+fields[5])
        return paths

    names=apps()
    if '/app/SemcMusic.apk' not in names:
        raise ValueError('Falta WALKMAN en el firmware')
    keep={f'/app/{name}.{ext}' for name in WALKMAN_APPS for ext in ('apk','odex')}
    commands=''.join(f'rm {path}\n' for path in sorted(names-keep))
    subprocess.run(['/usr/sbin/debugfs','-w','-f','-',img],input=commands.encode(),
                   capture_output=True,check=True,timeout=60)
    if apps()!=names & keep:
        raise ValueError('No se pudo reducir el perfil WALKMAN')

def adapt(d,sdk):
    walkman=(d/'meta.json').exists() and json.loads((d/'meta.json').read_text()).get('variant')=='walkman'
    ramdisk(sdk/'ramdisk.img',d/'gold.img',walkman)
    out=d/'working.img'
    shutil.copyfile(d/'system.img',out)
    if walkman:
        # Flush the large copy before starting timed debugfs operations.
        with out.open('rb') as image:
            os.fsync(image.fileno())
    with tempfile.TemporaryDirectory() as t:
        temp=Path(t)/'part'
        # API 16 init has only 247 property slots. Omit settings for absent
        # Qualcomm peripherals so DNS, DHCP and boot completion fit.
        props=debug(out,'cat /build.prop')
        unused=(b'persist.cne.',b'persist.actionsafe.',b'persist.gps.',b'debug.mdpcomp.',
                b'persist.audio.',b'lpa.',b'ro.vendor.extension_library=',b'debug.enable.wl_log=')
        if walkman:
            props+=b'\nro.lockscreen.disable.default=true\nro.radio.noril=true\n'
        temp.write_bytes(b''.join(line for line in props.splitlines(True) if not line.startswith(unused)))
        debug(out,'rm /build.prop',True)
        debug(out,f'write {temp} /build.prop',True)
        debug(out,'set_inode_field /build.prop mode 0100644',True)
        if debug(out,'cat /build.prop')!=temp.read_bytes(): raise ValueError('build.prop')
        temp.unlink()
        debug(out,'rm /app/SemcAutoPowerOff.apk',True)
        for file in ['gralloc','hwcomposer','copybit','audio.primary','audio_policy','camera']:
            debug(out,'rm /lib/hw/'+file+'.msm8960.so',True)
        debug(out,'rm /bin/debuggerd',True)
        components=['bin/debuggerd','bin/qemud','bin/qemu-props','etc/init.goldfish.sh','lib/hw/lights.goldfish.so','lib/hw/sensors.goldfish.so']
        files=[]
        if sdk.name=='api18':
            theme=debug(out,'cat /app/BlackThemeBlueAccent.apk')
            files+=[('etc/sp-wallpaper.sh',Path(__file__).with_name('wallpaper.sh').read_bytes()),
                   ('etc/sp-control.sh',Path(__file__).with_name('control-link.sh').read_bytes())]
            if theme:
                files.extend(theme_images(theme))
        if walkman:
            trim_walkman(out)
            files.append(('etc/sp-walkman.sh',Path(__file__).with_name('walkman.sh').read_bytes()))
        for name,data in files:
            temp.write_bytes(data)
            debug(out,f'write {temp} /{name}',True)
            if debug(out,f'cat /{name}')!=data: raise ValueError(name)
            temp.unlink()
        if sdk.name=='api18':
            # StartupFlagV2 asks DownloadAgent to write the physical Trim Area.
            # Skip that first-boot activity, leaving the Sony setup wizard intact.
            for suffix in ('apk','odex'):
                debug(out,f'rm /app/StartupFlagV2.{suffix}',True)
            # The Sony FUSE daemon requires kernel options absent on Goldfish.
            debug(out,'rm /bin/sdcard',True)
            components.append('bin/sdcard')
        for file in components:
            debug(sdk/'system.img',f'dump /{file} {temp}')
            if not temp.exists(): raise ValueError(file)
            debug(out,f'write {temp} /{file}',True)
            debug(out,f'set_inode_field /{file} mode 0100755',True)
            temp.unlink()
        import hashlib
        debug(out,f'dump /lib/hw/audio.primary.default.so {temp}')
        adapters={
            ('api16','d29a3af48613136b6841af68b7fa8324681d23cd0ae382a6cd98a2c86643f486'):'audio.so',
            ('api18','232bcaa1b85fa8a93396606481ab080ba1f388ff8c7213c681a5b1ec42f68921'):'audio18.so',
        }
        adapter_name=adapters.get((sdk.name,hashlib.sha256(temp.read_bytes()).hexdigest())) if temp.exists() else None
        if adapter_name:
            if sdk.name=='api18':
                # Sony direct and tunnel outputs require Qualcomm hardware.
                # Route tracks through the stereo mixer implemented by Goldfish.
                policy=Path(t)/'audio_policy.conf'
                policy.write_bytes(audio_policy18(walkman))
                debug(out,'rm /etc/audio_policy.conf',True)
                debug(out,f'write {policy} /etc/audio_policy.conf',True)
                debug(out,'set_inode_field /etc/audio_policy.conf mode 0100644',True)
                if debug(out,'cat /etc/audio_policy.conf')!=policy.read_bytes():
                    raise ValueError('audio_policy.conf')
            adapter=Path(__file__).resolve().with_name(adapter_name)
            if not adapter.is_file(): raise ValueError('Falta el adaptador PCM')
            shutil.copyfile(adapter,temp)
            debug(out,f'write {temp} /lib/hw/audio.primary.goldfish.so',True)
            if debug(out,'cat /lib/hw/audio.primary.goldfish.so')!=adapter.read_bytes():
                raise ValueError('Error al instalar HAL de audio')
        files='hw/gralloc.goldfish.so egl/egl.cfg egl/libEGL_emulation.so egl/libGLESv1_CM_emulation.so egl/libGLESv2_emulation.so libOpenglSystemCommon.so lib_renderControl_enc.so libGLESv1_enc.so libGLESv2_enc.so'
        for file in files.split():
            temp.unlink(missing_ok=True)
            debug(sdk/'system.img',f'dump /lib/{file} {temp}')
            if not temp.is_file(): raise ValueError(file)
            if file=='hw/gralloc.goldfish.so': file='hw/gralloc.sdk.so'
            debug(out,f'rm /lib/{file}',True)
            debug(out,f'write {temp} /lib/{file}',True)
            if debug(out,f'cat /lib/{file}')!=temp.read_bytes(): raise ValueError(file)
        shutil.copyfile(Path(__file__).with_name('gralloc.so'),temp)
        debug(out,f'write {temp} /lib/hw/gralloc.goldfish.so',True)
        if debug(out,'cat /lib/hw/gralloc.goldfish.so')!=temp.read_bytes(): raise ValueError('gralloc')
        shutil.copyfile(Path(__file__).with_name('libspwifi.so'),temp)
        debug(out,f'write {temp} /lib/libspwifi.so',True)
        if debug(out,'cat /lib/libspwifi.so')!=temp.read_bytes(): raise ValueError('Wi-Fi HAL')
    out.replace(d/'bridge-system.img')
    if sdk.name=='api18': (d/'.profile18').write_text(profile18_stamp(walkman))

if __name__=='__main__': adapt(Path(sys.argv[1]),Path(sys.argv[2]))
