#!/system/bin/sh
# Android clears eth0 after stopping DHCP. ADB uses this same Goldfish link.
# Restore only the local subnet, without adding a gateway or enabling Wi-Fi.
sleep 2
if [ "$(getprop init.svc.dhcpcd_eth0)" = stopped ]; then
    ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
fi
