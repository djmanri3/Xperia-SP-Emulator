#!/system/bin/sh
# Seed missing Sony defaults before SystemUI starts. Never replace user images.
home=/data/system/users/0
if [ ! -e "$home/wallpaper" ] && ! grep -q 'component=' "$home/wallpaper_info.xml" 2>/dev/null; then
    cp /system/etc/sp-home.png "$home/.sp-home" &&
        chown system:system "$home/.sp-home" && chmod 600 "$home/.sp-home" &&
        mv "$home/.sp-home" "$home/wallpaper"
fi

# Sony's lock screen provider owns its cache under a dynamically assigned UID.
pkg=com.sonyericsson.lockscreen.uxpnxt
dest=/data/data/$pkg/wallpaper.png
if [ -d "/data/data/$pkg" ] && [ ! -e "$dest" ]; then
    while read name appuid rest; do
        [ "$name" = "$pkg" ] || continue
        case "$appuid" in ''|*[!0-9]*) break ;; esac
        cp /system/etc/sp-lock.png /data/system/.sp-lock &&
            chown "$appuid:$appuid" /data/system/.sp-lock && chmod 600 /data/system/.sp-lock &&
            mv /data/system/.sp-lock "$dest"
        break
    done < /data/system/packages.list
fi
