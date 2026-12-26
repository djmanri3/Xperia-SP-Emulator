# Networking, DLNA and shared storage

[Documentation index](README.md) · [Containers](architecture.md) · [Private disks](engine.md)

## How Android connects to the network

[wifi.c](../native/wifi.c) presents a virtual Wi-Fi station called `Xperia-Bridge` to Android. Android manages association and DHCP over `eth0`, Goldfish’s virtual link. The host can use either Ethernet or Wi-Fi.

![Android Wi-Fi settings showing Xperia-Bridge connected](xperia-wifi.jpg)

[engine.py](../backend/engine.py) waits for DHCP and sets the guest’s DNS resolver to `10.0.2.3`. On Android 4.3, [control-link.sh](../backend/control-link.sh) restores the local subnet address when DHCP stops. This preserves the control link without adding a gateway.

Traffic passes through Goldfish’s network address translation and Docker’s network. [network.sh](../backend/network.sh) installs nftables rules inside `uplink`. Run it only in that network namespace. The default rules allow outbound web connections to public addresses on TCP ports 80 and 443 and UDP DNS queries to the two configured resolvers. They block general access to private networks.

`XPERIA_OFFLINE=true` makes the Compose network internal and disables the DLNA bridge. The web panel remains accessible through its published port. The initial SDK download runs separately.

## DLNA discovery

The bridge starts on Android 4.1.2. Use the standard profile because the reduced profile omits Sony components required for sharing media.

1. On a trusted network, [discover-dlna.py](../scripts/discover-dlna.py) searches for devices from the host and validates their descriptions. It saves up to 16 endpoints in `config/dlna.conf`. If the search finds nothing, it keeps the previous list.
2. When you recreate the services, `uplink` adds TCP exceptions only for the listed endpoints. Review the addresses and ports before applying the list.
3. [dlna.py](../backend/dlna.py) assigns each endpoint a virtual address and installs temporary rules inside Android. [ssdp.c](../native/ssdp.c) answers local discovery requests with the configured devices. Subsequent connections are redirected to the corresponding endpoints.

See the [activation instructions](../README.md#optional-dlna-discovery-for-walkman). If a server’s IP address changes, refresh the list and recreate the services.

## Host microSD folder

Set `XPERIA_SDCARD_DIR` to a dedicated directory to share it with Android. Compose mounts it at `/microsd`. In the registry deployment, `init` recursively changes ownership of this directory to UID and GID 1000. Choose a directory where that ownership change is appropriate.

| Version | Shared directory mount point |
| --- | --- |
| 4.1.2 | `/storage/sdcard0` as the primary card. |
| 4.3 | `/storage/removable/sdcard1`, separate from internal storage. |

[sdcard.py](../backend/sdcard.py) opens a temporary local port and delivers a session key through ADB to [sdcard.c](../native/sdcard.c). The ARM helper mounts FUSE inside Android and forwards file operations to the server. The server resolves paths relative to the configured directory, rejects symbolic links and restricts files with multiple hard links.

With write access enabled, deleting a file in Android can delete it on the host. Set `XPERIA_SDCARD_READ_ONLY=true` to give the guest a read-only library. Profiles that mount the same directory see the same files.

The engine notifies the media scanner when it mounts the card. [rescan-sdcard.sh](../scripts/rescan-sdcard.sh) checks specifically for `/storage/sdcard0`. To request another scan of the external card on Android 4.3, use its own path once the directory is mounted.

```bash
docker compose exec -T engine adb shell am broadcast \
  -a android.intent.action.MEDIA_MOUNTED -d file:///storage/removable/sdcard1
```
