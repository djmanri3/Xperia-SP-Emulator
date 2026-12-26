import gzip
import io
import zipfile
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'backend'), *sys.path]):
    import engine
    from adapt import ramdisk, theme_images


def entry(name, data=b''):
    name=name.encode()+b'\0'
    fields=[0,0o100644,0,0,1,0,len(data),0,0,0,0,len(name),0]
    header=b'070701'+b''.join(b'%08x'%n for n in fields)+name
    return header+bytes(-len(header)%4)+data+bytes(-len(data)%4)


class Profiles(unittest.TestCase):
    def test_selection(self):
        for model in ('C5302','C5303','C5306'):
            for android,api in [('4.1.2','api16'),('4.3','api18')]:
                self.assertEqual(engine.profile(dict(model=model,android=android)),Path('/sdk')/api)
        self.assertIsNone(engine.profile(dict(model='C5303',android='4.4')))
        self.assertIsNone(engine.profile(dict(model='C6603',android='4.3')))
        self.assertFalse(engine.ready(None))

    @patch.object(engine,'adb')
    def test_alarm_only_on_console_timeout_with_handler(self, adb):
        proc=Mock(pid=123)
        proc.poll.return_value=None
        engine.check_timer(proc)
        proc.send_signal.assert_not_called()
        adb.side_effect=engine.sp.TimeoutExpired('adb',3)
        with patch.object(Path,'read_text',return_value='SigCgt: 00000000'):
            engine.check_timer(proc)
            proc.send_signal.assert_not_called()
        with patch.object(Path,'read_text',return_value='SigCgt: 00002000'):
            engine.check_timer(proc)
            proc.send_signal.assert_called_once_with(engine.signal.SIGALRM)
            proc.poll.return_value=0
            engine.check_timer(proc)
            proc.send_signal.assert_called_once()

    def test_cpu_and_sdk_are_independent(self):
        self.assertEqual(engine.cpu_args(engine.PROFILES['4.1.2']),['-cpu','cortex-a8'])
        self.assertEqual(engine.cpu_args(engine.PROFILES['4.3']),
                         ['-cpu','cortex-a9','-tb-size','128','-clock','unix'])
        with tempfile.TemporaryDirectory() as tmp:
            sdk=Path(tmp)
            for name in ('kernel-qemu','ramdisk.img','system.img','userdata.img'):
                self.assertFalse(engine.ready(sdk))
                (sdk/name).write_bytes(b'image')
            self.assertTrue(engine.ready(sdk))

    def build(self, api, goldfish):
        with tempfile.TemporaryDirectory() as tmp:
            sdk=Path(tmp)/api
            sdk.mkdir()
            src=sdk/'ramdisk.img'
            init=b'    export BOOTCLASSPATH framework.jar:/system/framework/apache-xml.jar\n    --start-system-server\n'
            raw=(entry('init.rc',init)+entry('init.goldfish.rc',goldfish)
                 +entry('fstab.goldfish',b'/storage/sdcard vfat')+entry('TRAILER!!!'))
            src.write_bytes(gzip.compress(raw))
            dest=Path(tmp)/'gold.img'
            ramdisk(src,dest)
            self.assertEqual(gzip.decompress(src.read_bytes()),raw)
            self.assertFalse(engine.ready(sdk))
            return gzip.decompress(dest.read_bytes())

    def test_theme_images_are_taken_from_the_import(self):
        apk=io.BytesIO()
        with zipfile.ZipFile(apk,'w') as archive:
            archive.writestr('res/drawable-xhdpi/semc_theme_wallpaper.png',b'home')
            archive.writestr('res/drawable-xhdpi/semc_theme_lockscreen_wallpaper.png',b'lock')
            archive.writestr('res/drawable-xhdpi/semc_theme_preview.jpg',b'preview')
        self.assertEqual(dict(theme_images(apk.getvalue())),
                         {'etc/sp-home.png': b'home','etc/sp-lock.png': b'lock'})

    def test_legacy_storage_and_wifi(self):
        data=self.build('api16',b'symlink /mnt/sdcard /sdcard')
        for token in (b'/storage/sdcard0 /sdcard',b'framework_ext.jar',b'libspwifi.so'):
            self.assertIn(token,data)
        self.assertNotIn(b'telephony-msim.jar',data)

    def test_43_storage_and_framework(self):
        data=self.build('api18',b'on init\n    export EXTERNAL_STORAGE /storage/sdcard\non boot\n    start qemud\n# fusewrapped\nservice fuse_sdcard')
        for token in (b'EMULATED_STORAGE_SOURCE /mnt/shell/emulated',b'EMULATED_STORAGE_TARGET /storage/emulated',
                      b'/storage/removable/sdcard1 vfat',b'voldmanaged=usbdisk:auto',
                      b'mkdir /data/misc/quipc 0770 gps system',b'service sdcard ',b'service sp_wallpaper ',b'LD_PRELOAD /system/lib/libspwifi.so',
                      b'service dhcpcd_eth0 ',b'service sp_control ',b'service sp_wifi ',b'start qemud',b'telephony-msim.jar',b'com.sonyericsson.uxpres.jar'):
            self.assertIn(token,data)
        for token in (b'framework_ext.jar',b'service fuse_sdcard'):
            self.assertNotIn(token,data)
