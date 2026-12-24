"""Generate disposable Goldfish derivatives. Never edit the source partitions."""
from pathlib import Path
import gzip, shutil, subprocess, tempfile, sys

def ramdisk(src,dst):
    raw=gzip.decompress(src.read_bytes())
    pos=0
    result=bytearray()
    while raw[pos:pos+6]==b'070701':
        h=bytearray(raw[pos:pos+110])
        name=raw[pos+110:pos+110+int(h[94:102],16)]
        start=(pos+110+len(name)+3)&~3
        end=start+int(h[54:62],16)
        body=raw[start:end]
        if name==b'init.goldfish.rc\0':
            body=body.replace(b'/mnt/sdcard',b'/storage/sdcard0').replace(b'symlink /storage/sdcard0 /sdcard',b'symlink /storage/sdcard0 /sdcard\n    symlink /storage/sdcard0 /mnt/sdcard')
            body+=b'\non post-fs-data\n    mount tmpfs tmpfs /storage mode=0755,uid=0,gid=1000\n    mkdir /storage/sdcard0 0775 system sdcard_rw\n    mount vfat /dev/block/mmcblk0 /storage/sdcard0 nosuid nodev noexec uid=1000,gid=1015,fmask=0002,dmask=0002\n'
        if name==b'init.rc\0':
            body=body.replace(b'chown system system /sys/power/state',b'chown root root /sys/power/state').replace(b'chmod 0660 /sys/power/state',b'chmod 0444 /sys/power/state')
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
            body=body.replace(b'framework.jar:',b'framework.jar:/system/framework/framework_ext.jar:')
        h[54:62]=b'%08x'%len(body)
        result+=h+raw[pos+110:start]+body
        result+=bytes(-len(result)%4)
        pos=(end+3)&~3
    if b'framework_ext.jar' not in result: raise ValueError('Ramdisk no compatible')
    dst.write_bytes(gzip.compress(result))

def debug(img,cmd,write=False):
    return subprocess.run(['/usr/sbin/debugfs',*(['-w'] if write else []),'-R',cmd,img],capture_output=True,check=True,timeout=20).stdout

def adapt(d,sdk):
    ramdisk(sdk/'ramdisk.img',d/'gold.img')
    out=d/'working.img'
    shutil.copyfile(d/'system.img',out)
    with tempfile.TemporaryDirectory() as t:
        temp=Path(t)/'part'
        # API 16 init has only 247 property slots. Omit settings for absent
        # Qualcomm peripherals so DNS, DHCP and boot completion fit.
        props=debug(out,'cat /build.prop')
        unused=(b'persist.cne.',b'persist.actionsafe.',b'persist.gps.',b'debug.mdpcomp.',
                b'persist.audio.',b'lpa.',b'ro.vendor.extension_library=',b'debug.enable.wl_log=')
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
        for file in ['bin/debuggerd','bin/qemud','bin/qemu-props','etc/init.goldfish.sh','lib/hw/lights.goldfish.so','lib/hw/sensors.goldfish.so']:
            debug(sdk/'system.img',f'dump /{file} {temp}')
            if not temp.exists(): raise ValueError(file)
            debug(out,f'write {temp} /{file}',True)
            debug(out,f'set_inode_field /{file} mode 0100755',True)
            temp.unlink()
        import hashlib
        debug(out,f'dump /lib/hw/audio.primary.default.so {temp}')
        if temp.exists() and hashlib.sha256(temp.read_bytes()).hexdigest()=='d29a3af48613136b6841af68b7fa8324681d23cd0ae382a6cd98a2c86643f486':
            adapter=Path(__file__).resolve().with_name('audio.so')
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

if __name__=='__main__': adapt(Path(sys.argv[1]),Path(sys.argv[2]))
