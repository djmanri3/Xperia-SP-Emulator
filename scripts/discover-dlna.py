"""Opt-in SSDP discovery on the Linux host. Save only verified media endpoints."""
import http.client
import ipaddress
import json
import re
import socket
import subprocess
import time
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / 'config/dlna.conf'
TYPES = ('MediaServer', 'MediaRenderer')
PRIVATE = tuple(map(ipaddress.ip_network, ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')))


def discover():
    route = json.loads(subprocess.check_output(['ip','-j','route','get','239.255.255.250']))[0]
    local = route['prefsrc']
    addrs = json.loads(subprocess.check_output(['ip','-j','-4','addr','show','dev',route['dev']]))[0]
    subnet = next(ipaddress.ip_interface(f"{local}/{a['prefixlen']}").network
                  for a in addrs['addr_info'] if a['local']==local)
    seen = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((local,0))
        sock.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,1)
        for kind in TYPES:
            target = 'urn:schemas-upnp-org:device:'+kind+':1'
            sock.sendto(('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n'
                         'MAN: "ssdp:discover"\r\nMX: 2\r\nST: '+target+'\r\n\r\n').encode(),
                        ('239.255.255.250',1900))
        end = time.monotonic()+3
        while time.monotonic()<end and len(seen)<32:
            sock.settimeout(max(.01,end-time.monotonic()))
            try:
                packet,(host,_) = sock.recvfrom(8192)
            except TimeoutError:
                break
            ip = ipaddress.ip_address(host)
            if ip not in subnet or host==local or not any(ip in n for n in PRIVATE):
                continue
            if not packet.startswith(b'HTTP/1.1 200 '):
                continue
            headers = dict((k.strip().lower(),v.strip()) for line in packet.decode('latin1').splitlines()
                           for k,sep,v in [line.partition(':')] if sep)
            if not any(headers.get('st','').startswith('urn:schemas-upnp-org:device:'+k+':') for k in TYPES):
                continue
            try:
                url = urllib.parse.urlsplit(headers['location'])
                if url.scheme!='http' or url.hostname!=host or url.username is not None:
                    continue
                path = url.path+('?' + url.query if url.query else '')
                if re.fullmatch(r'/[!-~]{0,400}',path):
                    seen.add((host,url.port or 80,path))
            except (ValueError,KeyError):
                continue
    return sorted(seen)


def describe(host,port,path):
    conn = http.client.HTTPConnection(host,port,timeout=3)
    try:
        conn.request('GET',path)
        resp = conn.getresponse()
        data = resp.read(262145)
        if resp.status!=200 or len(data)>262144 or b'<!' in data.upper().replace(b'<!--',b''):
            return
        device = ET.fromstring(data).find('{*}device')
        if device is None:
            return
        dtype = device.findtext('{*}deviceType','').strip()
        udn = device.findtext('{*}UDN','').strip()
        for kind in TYPES:
            if (dtype.startswith('urn:schemas-upnp-org:device:'+kind+':')
                    and re.fullmatch('uuid:[A-Za-z0-9._-]{1,100}',udn)):
                return f'{host} {port} {kind} {udn} {path}'
    finally:
        conn.close()


if __name__=='__main__':
    items = []
    for endpoint in discover():
        try:
            line = describe(*endpoint)
        except (OSError,http.client.HTTPException,ET.ParseError,ValueError):
            continue
        if line and len(items)<16:
            items.append(line)
            print(line.split()[2],endpoint[0],endpoint[1])
    if not items:
        raise SystemExit('No DLNA devices confirmed. Configuration unchanged.')
    CONFIG.parent.mkdir(exist_ok=True)
    tmp = CONFIG.with_suffix('.tmp')
    tmp.write_text('\n'.join(items)+'\n')
    tmp.replace(CONFIG)
    print('Saved',len(items),'devices. Restart the Compose project to apply.')
