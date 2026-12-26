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
input keyevent 82
am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n com.sonyericsson.music/.MusicActivity
