"""Install temporary routing in the running guest only. No disk image edits."""
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
import os
import re
import tempfile

NETWORKS = tuple(map(IPv4Network, ('10.0.0.0/8','192.168.0.0/16','172.16.0.0/12')))


def prepare(lines):
    rules = []
    packets = bytearray()
    if len(lines)>16:
        raise ValueError('Too many DLNA endpoints')
    for index,line in enumerate(lines):
        host,port,kind,udn,path = line.split()
        host = IPv4Address(host)
        port = int(port)
        if not (any(host in n for n in NETWORKS) and 0<port<=65535
                and kind in ('MediaServer','MediaRenderer')
                and re.fullmatch('uuid:[A-Za-z0-9._-]{1,100}',udn)
                and re.fullmatch(r'/[!-~]{0,400}',path)):
            raise ValueError('Invalid DLNA endpoint')
        addr = f'10.0.2.{16+index}'
        rules.extend([f'ip addr add {addr}/32 dev lo',
                      f'iptables -t nat -A OUTPUT -d {addr} -p tcp --dport {port} -j DNAT --to-destination {host}:{port}'])
        target = f'urn:schemas-upnp-org:device:{kind}:1'
        reply = ('HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\nEXT:\r\n'
                 f'LOCATION: http://{addr}:{port}{path}\r\nSERVER: Linux/3 UPnP/1.0 XperiaBridge/1\r\n'
                 f'ST: {target}\r\nUSN: {udn}::{target}\r\n\r\n').encode()
        packets.extend(bytes([kind=='MediaRenderer']) + reply.ljust(1023,b'\0'))
    return rules,packets


def start(adb):
    config = Path('/config/dlna.conf')
    if os.getenv('XPERIA_OFFLINE','false')!='false' or not config.is_file():
        return
    rules,packets = prepare(config.read_text().splitlines())
    if not packets:
        return
    root = '/data/local/tmp/sp-ssdp'
    with tempfile.NamedTemporaryFile() as f:
        f.write(packets)
        f.flush()
        adb('push',Path(__file__).with_name('sp-ssdp'),root)
        adb('push',f.name,root+'.bin')
    rules += ["trap '' HUP",f'chmod 700 {root}',f'{root} <{root}.bin >/dev/null 2>&1 &']
    # The helper is deliberately guest-local. No host port or ADB forwarding.
    adb('shell','; '.join(rules)+' sleep 1',timeout=12)
    result = adb('shell','ps')
    if not any(row.strip().endswith(root) for row in result.splitlines()):
        raise RuntimeError('DLNA helper did not start')
    adb('shell','iptables -t nat -I OUTPUT -d 239.255.255.250 -p udp --dport 1900 -j DNAT --to-destination 10.0.2.16:19190')
    print(f'DLNA relay ready for {len(packets)//1024} endpoints',flush=True)
