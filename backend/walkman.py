"""Create an independent WALKMAN installation from an imported Sony image."""
import json, os
from pathlib import Path
import sys
import tempfile

from adapt import adapt
from firmware import profile, stage_walkman

def create(source, root):
    meta=json.loads((source/'meta.json').read_text())
    sdk=profile(meta)
    if not sdk or meta.get('variant'):
        raise ValueError('Selecciona el firmware Xperia SP 4.1.2 o 4.3 original')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        dest=stage_walkman(source,meta,Path(tmp))
        with (dest/'system.img').open('rb') as image:
            os.fsync(image.fileno())
        adapt(dest,sdk)
        dest.rename(root/dest.name)
    return root/dest.name

def enhancement_position(xml):
    import re
    from xml.etree import ElementTree
    # In Sony's settings the manual effects row follows the ClearAudio+ switch.
    # Read its actual bounds to support rotation, different languages and fonts.
    root=ElementTree.fromstring(xml)
    titles=root.findall(".//node[@package='com.sonyericsson.music'][@resource-id='android:id/title']")
    if not titles:
        # API 16 omits resource IDs. Each preference starts with a title,
        # followed by its description (index 1).
        titles=root.findall(".//node[@class='android.widget.ListView']/node/node/"
                            "node[@package='com.sonyericsson.music'][@class='android.widget.TextView'][@index='0']")
    for previous,title in zip(titles,titles[1:]):
        if 'ClearAudio+' not in previous.get('text','') or title.get('enabled')!='true':
            continue
        bounds=re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]',title.get('bounds',''))
        if bounds:
            x,y,right,bottom=map(int,bounds.groups())
            return (x+right)//2,(y+bottom)//2
    raise ValueError('Abre Mejoras de sonido en WALKMAN. Si está desactivado, desmarca ClearAudio+.')


def open_enhancement(adb):
    import time
    def focus():
        windows=adb('shell','dumpsys window windows')
        return next((line for line in windows.splitlines() if 'mCurrentFocus=' in line),'')
    panel='com.sonyericsson.soundenhancement.SoundEnhancementActivity'
    if panel in focus(): return
    # Sony requires a result-bearing intent from the player itself.
    adb('shell','am start -W -n com.sonyericsson.music/.SettingsActivity',timeout=15)
    xml=adb('shell','uiautomator dump /data/local/tmp/sp-audio.xml >/dev/null && cat /data/local/tmp/sp-audio.xml',timeout=15)
    x,y=enhancement_position(xml)
    if 'com.sonyericsson.music.SettingsActivity' not in focus():
        raise ValueError('WALKMAN ya no está en primer plano')
    adb('shell','input','tap',x,y)
    for _ in range(12):
        if panel in focus(): return
        time.sleep(.4)
    raise ValueError('No se pudo abrir Sound Enhancement desde WALKMAN')


if __name__=='__main__':
    print(create(Path(sys.argv[1]),Path('/data')))
