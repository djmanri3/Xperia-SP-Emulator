import gzip
import json
import io
import zipfile
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'backend'), *sys.path]):
    import adapt, engine, runtime_audio, walkman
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

    @patch.object(engine,'adb')
    def test_keep_awake_without_simulating_input(self, adb):
        engine.keep_display_awake()
        self.assertEqual([c.args for c in adb.call_args_list], [
            ('shell','svc','power','stayon','true'),
            ('shell','content insert --uri content://settings/system '
             '--bind name:s:screen_off_timeout --bind value:i:2147483647'),
        ])

    @patch.object(engine,'adb')
    def test_display_timeout_failure_does_not_block_boot(self, adb):
        adb.side_effect=['',engine.sp.TimeoutExpired('content',8)]
        engine.keep_display_awake()
        self.assertEqual(adb.call_count,2)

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

    def build(self, api, goldfish, walkman=False):
        with tempfile.TemporaryDirectory() as tmp:
            sdk=Path(tmp)/api
            sdk.mkdir()
            src=sdk/'ramdisk.img'
            init=b'    export BOOTCLASSPATH framework.jar:/system/framework/apache-xml.jar\n    --start-system-server\n'
            raw=(entry('init.rc',init)+entry('init.goldfish.rc',goldfish)
                 +entry('fstab.goldfish',b'/storage/sdcard vfat')+entry('TRAILER!!!'))
            src.write_bytes(gzip.compress(raw))
            dest=Path(tmp)/'gold.img'
            ramdisk(src,dest,walkman)
            self.assertEqual(gzip.decompress(src.read_bytes()),raw)
            self.assertFalse(engine.ready(sdk))
            return gzip.decompress(dest.read_bytes())

    def test_enhancement_uses_walkman_preference_bounds(self):
        xml="""<hierarchy>
        <node package="com.sonyericsson.music" resource-id="android:id/title" text="ClearAudio+"/>
        <node package="com.sonyericsson.music" resource-id="android:id/title"
              text="Mejoras de sonido" bounds="[48,369][398,417]" enabled="true"/>
        </hierarchy>"""
        self.assertEqual(walkman.enhancement_position(xml),(223,393))
        for invalid in (xml.replace('true','false'),xml.replace('ClearAudio+',''),
                        xml.replace('com.sonyericsson.music','another.app')):
            with self.assertRaises(ValueError):
                walkman.enhancement_position(invalid)

    def test_legacy_enhancement_without_resource_ids(self):
        xml="""<hierarchy><node class="android.widget.ListView">
        <node><node>
        <node package="com.sonyericsson.music" class="android.widget.TextView" index="0" text="ClearAudio+"/>
        <node package="com.sonyericsson.music" class="android.widget.TextView" index="1" text="Description"/>
        </node></node>
        <node><node><node package="com.sonyericsson.music" class="android.widget.TextView" index="0"
              text="Sound enhancements" bounds="[48,369][388,417]" enabled="true"/></node></node>
        </node></hierarchy>"""
        self.assertEqual(walkman.enhancement_position(xml),(218,393))
        with self.assertRaises(ValueError):
            walkman.enhancement_position(xml.replace('enabled="true"','enabled="false"'))

    def test_43_audio_policy_supports_headphones(self):
        policy=Path(adapt.__file__).with_name('audio_policy18.conf').read_text()
        self.assertIn('devices AUDIO_DEVICE_OUT_SPEAKER|AUDIO_DEVICE_OUT_WIRED_HEADPHONE',policy)
        self.assertIn('default_output_device AUDIO_DEVICE_OUT_SPEAKER',policy)

    def test_headphone_routing_is_build_specific(self):
        for model,build,code in [('C5303','12.0.A.1.257',66),('C5303','12.1.A.1.205',68),
                                 ('C5302','12.1.A.1.205',None),('C5303','unknown',None)]:
            adb=Mock(side_effect=[model,build,''])
            runtime_audio.sony(Mock(),adb)
            calls=[args[1] for args,kwargs in adb.call_args_list if args[1].startswith('service call')]
            self.assertEqual(calls,[] if code is None else [f'service call audio {code} i32 8 i32 1 s16 Xperia'])

    def test_walkman_boot_is_opt_in(self):
        rc=b'on init\non boot\n# fusewrapped'
        self.assertIn(b'mkdir /dev/sp-lights 0755 system system',self.build('api18',rc))
        self.assertNotIn(b'/dev/sp-lights',self.build('api16',rc))
        self.assertNotIn(b'sp_walkman',self.build('api18',rc))
        self.assertIn(b'start sp_walkman',self.build('api18',rc,True))
        self.assertNotIn(b'sp_walkman',self.build('api16',rc))
        self.assertIn(b'start sp_walkman',self.build('api16',rc,True))

    @patch.object(adapt.subprocess,'run')
    @patch.object(adapt,'debug')
    def test_walkman_removes_home_and_preloads(self, debug, run):
        music=b'/10/100644/0/0/SemcMusic.apk/100/\n/11/100644/0/0/SemcMusic.odex/42/\n'
        home=b'/12/100644/0/0/Home.apk/100/\n'
        preload=b'/13/100644/0/0/extra.apk/100/\n'
        debug.side_effect=[music+home,preload,preload,music,b'',b'']
        adapt.trim_walkman('copy.img')
        self.assertEqual(run.call_args.kwargs['input'].splitlines(),[
            b'rm /app/Home.apk',b'rm /etc/customization/applications/extra.apk',
            b'rm /etc/product/applications/extra.apk'])

    @patch.object(walkman,'adapt')
    def test_walkman_has_separate_disks(self, adapt):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/'original'
            src.mkdir()
            meta=dict(id='original',model='C5303',android='4.3',build='12.1.A.1.205')
            (src/'meta.json').write_text(json.dumps(meta))
            for disk in ('system.img','user.img','sd.img'):
                (src/disk).write_bytes(b'original')
            dest=walkman.create(src,root)
            self.assertEqual(json.loads((dest/'meta.json').read_text())['variant'],'walkman')
            self.assertFalse((dest/'user.img').exists())
            self.assertFalse((dest/'sd.img').exists())
            (dest/'system.img').write_bytes(b'changed')
            self.assertEqual((src/'system.img').read_bytes(),b'original')
            self.assertEqual(json.loads((src/'meta.json').read_text()),meta)
            with self.assertRaises(ValueError):
                walkman.create(dest,root)
            adapt.assert_called_once()
            meta.update(android='4.1.2',build='12.0.A.1.257')
            (src/'meta.json').write_text(json.dumps(meta))
            legacy=walkman.create(src,root)
            self.assertNotEqual(legacy,dest)
            self.assertEqual(adapt.call_args.args[1],engine.PROFILES['4.1.2'])
            self.assertEqual(json.loads((legacy/'meta.json').read_text())['build'],'12.0.A.1.257 · WALKMAN')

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
