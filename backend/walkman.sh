#!/system/bin/sh
export PATH=/system/bin:/system/xbin
# Without a HOME activity Android waits for the first window before boot_completed.
while true; do
    case "$(ps)" in *com.android.systemui*) break ;; esac
    sleep 1
done
if [ -x /system/bin/settings ]; then
    settings put global device_provisioned 1
    settings put secure user_setup_complete 1
fi
# C5303 12.1.A.1.205 IAudioService.setWiredDeviceConnectionState(int,int,String).
# The speaker path filters bass below 200 Hz. API 16 is handled by runtime_audio.
if [ "$(getprop ro.product.model)" = C5303 ] && [ "$(getprop ro.build.display.id)" = 12.1.A.1.205 ]; then
    service call audio 68 i32 8 i32 1 s16 Xperia
fi
input keyevent 82
am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n com.sonyericsson.music/.MusicActivity
