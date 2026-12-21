"""AinV Solution SADP/ONVIF discovery and NVR camera helpers.

Official/authorized APIs only. Camera passwords are returned only when the
NVR API itself returns them in plaintext after admin login. Credentials are
never saved or logged by this module.
"""
import json
import re
import socket
import time
import urllib.error
import urllib.request
import uuid


def model_from_serial(serial, model=""):
    model=str(model or "").strip()
    if model and not model.isdigit(): return model
    s=str(serial or "").strip().upper()
    m=re.match(r"([A-Z]{2,4}-[A-Z0-9]+(?:-[A-Z0-9]+)?)",s)
    if not m: return model
    v=m.group(1)
    v=re.sub(r"(20\d{2}(0[1-9]|1[0-2])([0-2]\d|3[01])).*$","",v)
    v=re.sub(r"([A-Z]\d)\d{6,}$",r"\1",v)
    return v

def _tag(xml, name):
    m = re.search(r'<[^:>]*:?' + re.escape(name) + r'[^>]*>([^<]+)</', xml or '', re.I)
    return m.group(1).strip() if m else ''


def _probe_udp(port, payload, source, devices, seen):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.4)
    try:
        sock.sendto(payload.encode(), ('239.255.255.250', port))
        end = time.time() + 3
        while time.time() < end:
            try:
                data, addr = sock.recvfrom(8192)
            except socket.timeout:
                continue
            body = data.decode('utf-8', 'ignore')
            if source == 'SADP':
                ip = _tag(body, 'IPv4Address') or _tag(body, 'IPAddress') or addr[0]
                d = {
                    'source': source,
                    'ip': ip,
                    'model': _tag(body, 'DeviceType') or _tag(body, 'Model'),
                    'serial': _tag(body, 'DeviceSN') or _tag(body, 'SerialNumber'),
                    'mac': _tag(body, 'MAC'),
                    'firmware': _tag(body, 'SoftwareVersion') or _tag(body, 'FirmwareVersion'),
                    'activation': _tag(body, 'Activated') or _tag(body, 'Activation'),
                    'brand': 'Hikvision', 'manufacturer': 'Hikvision',
                    'deviceType': _tag(body, 'DeviceDescription') or _tag(body, 'DeviceType'),
                    'hostname': _tag(body, 'DeviceName') or _tag(body, 'Name'),
                    'scopes': '', 'title': '',
                }
            else:
                x = _tag(body, 'XAddrs')
                m = re.search(r'http://([^/: ]+)', x)
                ip = m.group(1) if m else addr[0]
                model = ''
                manufacturer = ''
                dev_name = ''
                scopes = _tag(body, 'Scopes')
                for sc in scopes.split():
                    if '/hardware/' in sc and not model:
                        model = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')
                    elif '/manufacturer/' in sc and not manufacturer:
                        manufacturer = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')
                    elif '/name/' in sc and not dev_name:
                        dev_name = sc.rsplit('/', 1)[-1].replace('%20', ' ').replace('_', ' ')
                d = {'source': source, 'ip': ip, 'model': model, 'serial': '', 'mac': '', 'firmware': '', 'activation': '', 'manufacturer': manufacturer, 'brand': manufacturer, 'vendor': manufacturer, 'hostname': dev_name, 'scopes': scopes, 'deviceType': '', 'title': ''}
            key = (source, d['ip'], d['serial'], d['mac'])
            if key not in seen:
                seen.add(key)
                devices.append(d)
    except Exception:
        pass
    finally:
        sock.close()


def discover_sadp_onvif():
    devices, seen = [], set()
    uid = str(uuid.uuid4())
    sadp = f'<?xml version="1.0" encoding="utf-8"?><Probe><Uuid>{uid}</Uuid><Types>inquiry</Types></Probe>'
    _probe_udp(37020, sadp, 'SADP', devices, seen)
    onvif = (
        '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
        'xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing" '
        'xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" '
        'xmlns:dn="http://www.onvif.org/ver10/network/wsdl">'
        '<s:Header><a:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</a:Action>'
        f'<a:MessageID>urn:uuid:{uid}</a:MessageID>'
        '<a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To></s:Header>'
        '<s:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></s:Body></s:Envelope>'
    )
    _probe_udp(3702, onvif, 'ONVIF', devices, seen)
    if devices:
        msg = f'Found {len(devices)} device(s) by SADP/ONVIF discovery.'
    else:
        msg = 'No SADP/ONVIF devices responded. Check same LAN/Wi-Fi, multicast, power and firewall.'
    return {'ok': True, 'message': msg, 'devices': devices}


def http_auth_get(url, user, password, timeout=6):
    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    mgr.add_password(None, url, user, password)
    opener = urllib.request.build_opener(
        urllib.request.HTTPDigestAuthHandler(mgr),
        urllib.request.HTTPBasicAuthHandler(mgr),
    )
    try:
        with opener.open(url, timeout=timeout) as r:
            return r.status, r.read().decode('utf-8', 'ignore')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'ignore')
    except Exception as e:
        return 0, str(e)


def _collect_unv(obj, cams):
    if isinstance(obj, dict):
        ip = obj.get('IPAddress') or obj.get('ipAddress') or obj.get('IP') or ''
        if ip:
            cams.append({
                'channel': len(cams) + 1,
                'ip': ip,
                'port': 80,
                'username': obj.get('UserName') or obj.get('username') or obj.get('User') or 'admin',
                'password': '',
                'exposed': False,
            })
        for v in obj.values():
            _collect_unv(v, cams)
    elif isinstance(obj, list):
        for v in obj:
            _collect_unv(v, cams)


def nvr_cameras(brand, ip, port, user, password):
    base = f'http://{ip}:{port or 80}'
    cams = []
    if brand == 'Hikvision':
        code, body = http_auth_get(base + '/ISAPI/ContentMgmt/InputProxy/channels', user, password)
        if code == 200:
            for block in body.split('<InputProxyChannel'):
                cip = _tag(block, 'ipAddress')
                if not cip:
                    continue
                pw = _tag(block, 'password')
                try:
                    cport = int(_tag(block, 'managePortNo') or 80)
                except Exception:
                    cport = 80
                cams.append({'channel': _tag(block, 'id'), 'ip': cip, 'port': cport,
                             'username': _tag(block, 'userName'), 'password': pw, 'exposed': bool(pw)})
            msg = ('Cameras returned by Hikvision ISAPI. Password shown only where the NVR returned it in plaintext.'
                   if cams else 'Logged in, but no IP camera channels were returned by ISAPI.')
        elif code == 401:
            msg = 'Login failed. Check NVR username/password and HTTP port.'
        else:
            msg = f'Hikvision ISAPI request failed (HTTP {code}). Check IP, HTTP port and that ISAPI is enabled.'
    elif brand in ('Dahua', 'CP Plus'):
        code, body = http_auth_get(base + '/cgi-bin/configManager.cgi?action=getConfig&name=RemoteDevice', user, password)
        if code == 200:
            found = {}
            for line in body.splitlines():
                m = re.match(r'table\.RemoteDevice\[(\d+)\]\.(\w+)=(.*)', line.strip())
                if not m:
                    continue
                idx, field, val = int(m.group(1)), m.group(2), m.group(3).strip()
                c = found.setdefault(idx, {'channel': idx + 1, 'ip': '', 'port': 80,
                                           'username': '', 'password': '', 'exposed': False})
                if field == 'Address':
                    c['ip'] = val
                elif field == 'UserName':
                    c['username'] = val
                elif field == 'Port':
                    try:
                        c['port'] = int(val)
                    except Exception:
                        pass
            cams = [found[k] for k in sorted(found) if found[k]['ip']]
            msg = (f'Cameras listed from {brand} config. Password not exposed by this NVR.'
                   if cams else 'Logged in, but no remote cameras were returned. Password not exposed by this NVR.')
        elif code == 401:
            msg = 'Login failed. Check NVR username/password and HTTP port.'
        else:
            msg = f'{brand} API request failed (HTTP {code}). Password not exposed by this NVR.'
    elif brand == 'UNV':
        code, body = http_auth_get(base + '/LAPI/V1.0/Channel/IPCameraInfo', user, password)
        if code == 200:
            try:
                _collect_unv(json.loads(body), cams)
            except Exception:
                pass
            msg = ('Cameras listed from UNV LAPI. Password not exposed by this NVR.'
                   if cams else 'UNV did not return a camera list here. Password not exposed by this NVR. Use EZTools/official export.')
        elif code == 401:
            msg = 'Login failed. Check NVR username/password and HTTP port.'
        else:
            msg = f'UNV LAPI request failed (HTTP {code}). Password not exposed by this NVR.'
    else:
        msg = 'Other brand: no official API is implemented in this build. Use the manufacturer tool/export. Password not exposed by this NVR.'
    return {'ok': True, 'message': msg, 'cameras': cams}


def test_camera_login(brand, ip, port, user, password):
    path = {
        'Hikvision': '/ISAPI/System/deviceInfo',
        'Dahua': '/cgi-bin/magicBox.cgi?action=getSystemInfo',
        'UNV': '/LAPI/V1.0/System/DeviceInfo',
    }.get(brand, '/')
    code, _ = http_auth_get(f'http://{ip}:{port or 80}{path}', user, password)
    return {'ok': code == 200,
            'message': 'camera accepted the login (HTTP 200).' if code == 200 else f'HTTP {code} from camera.'}


# ---------------------------------------------------------------------------
# Collect Data from NVR (v1.5.12.34): device info, channels, HDD health and
# recording backup-days estimate for PPM/CRM reports. Official APIs only.
# The admin password is used for these requests only: never saved, never
# logged, never included in the returned snapshot. Camera passwords that an
# NVR might return are deliberately NOT copied into the snapshot.
# ---------------------------------------------------------------------------
from datetime import datetime, timezone


def http_auth_post(url, user, password, body, content_type='application/xml'):
    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    mgr.add_password(None, url, user, password)
    opener = urllib.request.build_opener(
        urllib.request.HTTPDigestAuthHandler(mgr),
        urllib.request.HTTPBasicAuthHandler(mgr),
    )
    req = urllib.request.Request(url, data=body.encode('utf-8'), method='POST',
                                 headers={'Content-Type': content_type})
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, r.read().decode('utf-8', 'ignore')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'ignore')
    except Exception as e:
        return 0, str(e)


def _blocks(xml, tag):
    return re.findall(r'<' + tag + r'\b[^>]*>(.*?)</' + tag + r'>', xml or '', re.I | re.S)


def _num(v, default=0.0):
    try:
        return float(str(v).strip())
    except Exception:
        return default


def parse_hik_device_info(xml):
    return {
        'name': _tag(xml, 'deviceName'),
        'model': _tag(xml, 'model'),
        'serial': _tag(xml, 'serialNumber'),
        'firmware': _tag(xml, 'firmwareVersion'),
        'mac': _tag(xml, 'macAddress').upper(),
        'type': _tag(xml, 'deviceType'),
    }


def parse_hik_channels(channels_xml, status_xml=''):
    status = {}
    for block in _blocks(status_xml, 'InputProxyChannelStatus'):
        cid = _tag(block, 'id')
        online = _tag(block, 'online').lower()
        if cid:
            status[cid] = 'Online' if online in ('true', '1', 'online') else (
                'Offline' if online in ('false', '0', 'offline') else 'Unknown')
    channels = []
    for block in _blocks(channels_xml, 'InputProxyChannel'):
        cid = _tag(block, 'id')
        ip = _tag(block, 'ipAddress')
        if not cid and not ip:
            continue
        channels.append({
            'channel': cid or str(len(channels) + 1),
            'name': _tag(block, 'name'),
            'ip': ip,
            'model': _tag(block, 'model') or _tag(block, 'deviceType'),
            'serial': _tag(block, 'serialNumber'),
            'mac': _tag(block, 'macAddress').upper(),
            'brand': '', 'firmware': '',
            'status': status.get(cid, 'Unknown'),
            '_user': _tag(block, 'userName'), '_pass': _tag(block, 'password'),
            '_port': _tag(block, 'managePortNo'),
        })
    channels.sort(key=lambda c: int(c['channel']) if str(c['channel']).isdigit() else 999)
    return channels


def _hdd_health(status):
    s = str(status or '').strip().lower()
    if s in ('ok', 'normal', 'healthy', 'good', 'online'):
        return 'Healthy'
    if s in ('error', 'abnormal', 'bad', 'failed', 'fault', 'offline', 'unformatted'):
        return 'Problem (' + str(status) + ')'
    return str(status or 'Unknown')


def parse_hik_storage(xml):
    disks = []
    for block in _blocks(xml, 'hdd'):
        capacity_mb = _num(_tag(block, 'capacity'))
        free_mb = _num(_tag(block, 'freeSpace'))
        if not capacity_mb and not _tag(block, 'status'):
            continue
        capacity_gb = round(capacity_mb / 1024, 1)
        free_gb = round(free_mb / 1024, 1)
        disks.append({
            'id': _tag(block, 'id'),
            'name': _tag(block, 'hddName') or ('HDD ' + (_tag(block, 'id') or str(len(disks) + 1))),
            'type': _tag(block, 'hddType') or _tag(block, 'property'),
            'status': _tag(block, 'status'),
            'health': _hdd_health(_tag(block, 'status')),
            'capacityGB': capacity_gb,
            'freeGB': free_gb,
            'usedPercent': round((1 - free_mb / capacity_mb) * 100) if capacity_mb else 0,
        })
    return disks


def parse_hik_search_earliest(xml):
    """Earliest recording startTime in a CMSearchResult, or ''."""
    times = re.findall(r'<startTime>([^<]+)</startTime>', xml or '', re.I)
    times = [t.strip() for t in times if t.strip()]
    return min(times) if times else ''


def _parse_iso(v):
    v = str(v or '').strip().replace('Z', '+00:00')
    try:
        return datetime.fromisoformat(v)
    except Exception:
        return None


def backup_days_from(earliest_iso, now=None):
    start = _parse_iso(earliest_iso)
    if not start:
        return None
    end = now or datetime.now(timezone.utc)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    days = (end - start).total_seconds() / 86400
    return round(days, 1) if days >= 0 else None


def _hik_search_body(track_ids, end_iso):
    tracks = ''.join('<trackID>%d</trackID>' % t for t in track_ids)
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<CMSearchDescription><searchID>%s</searchID>'
            '<trackIDList>%s</trackIDList>'
            '<timeSpanList><timeSpan><startTime>2020-01-01T00:00:00Z</startTime>'
            '<endTime>%s</endTime></timeSpan></timeSpanList>'
            '<maxResults>5</maxResults><searchResultPostion>0</searchResultPostion>'
            '<metadataList><metadataDescriptor>//recordType.meta.std-cgi.com</metadataDescriptor></metadataList>'
            '</CMSearchDescription>' % (uuid.uuid4(), tracks, end_iso))


def parse_dahua_kv(body):
    out = {}
    for line in (body or '').splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            out[k.strip()] = v.strip()
    return out


def parse_dahua_storage(body):
    """Best-effort: storageDevice getDeviceAllInfo key=value variants."""
    disks = []
    groups = {}
    for line in (body or '').splitlines():
        m = re.match(r'(?:list|table\.StorageDevice|StorageDevice)\[(\d+)\]\.(?:Detail\[0\]\.)?(\w+)=(.*)',
                     line.strip(), re.I)
        if m:
            groups.setdefault(int(m.group(1)), {})[m.group(2).lower()] = m.group(3).strip()
    for idx in sorted(groups):
        g = groups[idx]
        capacity = _num(g.get('totalbytes') or g.get('capacity') or g.get('totalspace'))
        free = _num(g.get('remainbytes') or g.get('freespace') or g.get('remainspace'))
        # Dahua reports bytes in most firmwares; small values are already GB.
        div = 1024 ** 3 if capacity > 100000 else 1
        status = g.get('state') or g.get('status') or g.get('health') or ''
        if not capacity and not status:
            continue
        disks.append({
            'id': str(idx + 1),
            'name': g.get('name') or ('HDD %d' % (idx + 1)),
            'type': g.get('type') or '',
            'status': status,
            'health': _hdd_health(status),
            'capacityGB': round(capacity / div, 1),
            'freeGB': round(free / div, 1),
            'usedPercent': round((1 - free / capacity) * 100) if capacity else 0,
        })
    return disks



def merge_discovery_into_channels(channels, devices):
    """Fill serial/model/MAC/brand by IP from SADP/ONVIF scan rows.
    Hikvision InputProxy channel lists carry no serial/model (MQB 4 site,
    2026-12-21), but the same laptop scan found them for every camera."""
    by_ip = {}
    for d in devices or []:
        ip = str(d.get('ip') or '').strip()
        if ip and (d.get('serial') or d.get('model')):
            by_ip.setdefault(ip, d)
    filled = 0
    for c in channels:
        d = by_ip.get(str(c.get('ip') or '').strip())
        if not d:
            continue
        before = (c.get('serial'), c.get('model'))
        if not c.get('serial') and d.get('serial'):
            c['serial'] = str(d['serial']).strip()
        if not c.get('model') and d.get('model'):
            c['model'] = str(d['model']).strip()
        if not c.get('mac') and d.get('mac'):
            c['mac'] = str(d['mac']).strip().upper()
        if not c.get('brand'):
            c['brand'] = str(d.get('brand') or d.get('manufacturer') or '').strip()
        if not c.get('firmware') and d.get('firmware'):
            c['firmware'] = str(d['firmware']).strip()
        if (c.get('serial'), c.get('model')) != before:
            filled += 1
    return filled


def enrich_channels(channels, brand, user, password, http_get,
                    discovery=None, max_workers=8):
    """Discovery merge first, then per-camera deviceInfo for the rest.
    Camera credentials from the NVR channel entry are used when present,
    else the NVR admin login; passwords are never returned."""
    missing = [c for c in channels if c.get('ip') and
               (not c.get('serial') or not c.get('model'))]
    filled = 0
    if missing:
        try:
            result = discovery() if discovery else discover_sadp_onvif()
            devices = result.get('devices', []) if isinstance(result, dict) else result
        except Exception:
            devices = []
        filled += merge_discovery_into_channels(channels, devices)
    todo = [c for c in channels if c.get('ip') and c.get('status') != 'Offline'
            and (not c.get('serial') or not c.get('model'))]
    if todo and brand == 'Hikvision':
        from concurrent.futures import ThreadPoolExecutor

        def ask(c):
            cu = c.get('_user') or user
            cp = c.get('_pass') or password
            try:
                code, body = http_get(
                    'http://%s/ISAPI/System/deviceInfo' % c['ip'], cu, cp, timeout=3)
            except TypeError:
                code, body = http_get(
                    'http://%s/ISAPI/System/deviceInfo' % c['ip'], cu, cp)
            except Exception:
                return c, 0, ''
            return c, code, body

        with ThreadPoolExecutor(max_workers=min(max_workers, len(todo))) as ex:
            for c, code, body in ex.map(ask, todo):
                if code != 200:
                    continue
                info = parse_hik_device_info(body)
                if not c.get('serial') and info['serial']:
                    c['serial'] = info['serial']; filled += 1
                if not c.get('model') and info['model']:
                    c['model'] = info['model']
                if not c.get('mac') and info['mac']:
                    c['mac'] = info['mac']
                if not c.get('firmware') and info['firmware']:
                    c['firmware'] = info['firmware']
                if not c.get('brand'):
                    c['brand'] = 'Hikvision'
    for c in channels:
        if not c.get('model') and c.get('serial'):
            c['model'] = model_from_serial(c['serial'])
        for k in ('_user', '_pass', '_port'):
            c.pop(k, None)
    return filled

def collect_nvr(brand, ip, port, user, password, site='', label='',
                http_get=None, http_post=None, now=None, discovery=None):
    """Collect a PPM snapshot directly from an NVR. Password is used only
    for the requests below and is never returned, saved or logged."""
    http_get = http_get or http_auth_get
    http_post = http_post or http_auth_post
    brand = str(brand or '').strip()
    ip = str(ip or '').strip()
    collected = (now or datetime.now(timezone.utc)).isoformat()
    snap = {
        'ok': False, 'brand': brand, 'site': str(site or '').strip(),
        'nvrName': str(label or '').strip() or 'NVR 1', 'ip': ip,
        'collectedAt': collected,
        'device': {'name': '', 'model': '', 'serial': '', 'firmware': '', 'mac': '', 'type': ''},
        'channels': [], 'storage': [], 'backupDays': None,
        'backupNote': 'Backup days not available from API.',
        'message': '', 'warnings': [],
    }
    if not ip or not user or not password:
        snap['message'] = 'NVR IP, username and admin password are all required.'
        return snap
    base = 'http://%s:%s' % (ip, port or 80)

    if brand == 'Hikvision':
        code, body = http_get(base + '/ISAPI/System/deviceInfo', user, password)
        if code == 401:
            snap['message'] = 'Login failed. Check the NVR username/password and HTTP port.'
            return snap
        if code != 200:
            snap['message'] = ('Hikvision ISAPI is not responding (HTTP %s). '
                               'Check the IP, HTTP port and that ISAPI is enabled.' % code)
            return snap
        snap['device'] = parse_hik_device_info(body)
        code, channels_xml = http_get(base + '/ISAPI/ContentMgmt/InputProxy/channels', user, password)
        if code != 200:
            snap['warnings'].append('Channels API HTTP %s' % code)
            channels_xml = ''
        code_s, status_xml = http_get(base + '/ISAPI/ContentMgmt/InputProxy/channels/status', user, password)
        if code_s != 200:
            snap['warnings'].append('Channel status API HTTP %s, online/offline will stay Unknown.' % code_s)
            status_xml = ''
        snap['channels'] = parse_hik_channels(channels_xml, status_xml)
        enrich_channels(snap['channels'], brand, user, password, http_get, discovery=discovery)
        code_h, hdd_xml = http_get(base + '/ISAPI/ContentMgmt/Storage/hdd', user, password)
        if code_h == 200:
            snap['storage'] = parse_hik_storage(hdd_xml)
        if not snap['storage']:
            snap['warnings'].append('HDD health/capacity not available from API (HTTP %s).' % code_h)
        # Backup days: earliest recording found by content search (estimate).
        end = now or datetime.now(timezone.utc)
        end_iso = end.strftime('%Y-%m-%dT%H:%M:%SZ')
        track_ids = []
        for c in snap['channels'][:32]:
            if str(c['channel']).isdigit():
                track_ids.append(int(c['channel']) * 100 + 1)
        if not track_ids:
            track_ids = [101]
        try:
            code_r, search_xml = http_post(base + '/ISAPI/ContentMgmt/search', user, password,
                                           _hik_search_body(track_ids, end_iso))
        except Exception:
            code_r, search_xml = 0, ''
        earliest = parse_hik_search_earliest(search_xml) if code_r == 200 else ''
        days = backup_days_from(earliest, end) if earliest else None
        if days is not None:
            snap['backupDays'] = days
            snap['backupNote'] = ('Estimate: oldest recording found %s, '
                                  'about %s days of backup.' % (earliest, days))
        else:
            snap['backupNote'] = ('Backup days not available from API (recording search '
                                  'HTTP %s / no old recording found).' % code_r)
        snap['ok'] = True
        snap['message'] = 'Data collected from NVR: %d channels, %d HDD.' % (
            len(snap['channels']), len(snap['storage']))
        return snap

    if brand in ('Dahua', 'CP Plus'):
        code, body = http_get(base + '/cgi-bin/magicBox.cgi?action=getSystemInfo', user, password)
        if code == 401:
            snap['message'] = 'Login failed. Check the NVR username/password and HTTP port.'
            return snap
        if code != 200:
            snap['message'] = ('Dahua CGI is not responding (HTTP %s). '
                               'Check the IP and HTTP port.' % code)
            return snap
        info = parse_dahua_kv(body)
        snap['device'] = {
            'name': info.get('deviceName', ''),
            'model': info.get('deviceType', ''),
            'serial': info.get('serialNumber', ''),
            'firmware': info.get('version', ''),
            'mac': info.get('macAddress', '').upper(),
            'type': info.get('deviceType', ''),
        }
        code_v, ver_body = http_get(base + '/cgi-bin/magicBox.cgi?action=getSoftwareVersion', user, password)
        if code_v == 200:
            ver = parse_dahua_kv(ver_body)
            snap['device']['firmware'] = ver.get('version') or snap['device']['firmware']
        result = nvr_cameras(brand, ip, port, user, password) \
            if http_get is http_auth_get else None
        if result is None:
            code_c, cfg = http_get(base + '/cgi-bin/configManager.cgi?action=getConfig&name=RemoteDevice',
                                   user, password)
            found = {}
            if code_c == 200:
                for line in cfg.splitlines():
                    m = re.match(r'table\.RemoteDevice\[(\d+)\]\.(\w+)=(.*)', line.strip())
                    if m:
                        c = found.setdefault(int(m.group(1)),
                                             {'channel': int(m.group(1)) + 1, 'ip': '', 'name': '',
                                              'model': '', 'serial': '', 'status': 'Unknown'})
                        if m.group(2) == 'Address':
                            c['ip'] = m.group(3).strip()
                        elif m.group(2) in ('Name', 'DeviceName'):
                            c['name'] = m.group(3).strip()
            snap['channels'] = [found[k] for k in sorted(found) if found[k]['ip']]
        else:
            snap['channels'] = [{'channel': c.get('channel'), 'name': '', 'ip': c.get('ip', ''),
                                 'model': '', 'serial': '', 'status': 'Unknown'}
                                for c in result.get('cameras', [])]
        enrich_channels(snap['channels'], brand, user, password, http_get, discovery=discovery)
        code_h, hdd_body = http_get(base + '/cgi-bin/storageDevice.cgi?action=getDeviceAllInfo',
                                    user, password)
        if code_h == 200:
            snap['storage'] = parse_dahua_storage(hdd_body)
        if not snap['storage']:
            snap['warnings'].append('HDD health/capacity not available from Dahua API (HTTP %s).' % code_h)
        snap['backupNote'] = 'Backup days not available from Dahua API (best-effort collect).'
        snap['ok'] = True
        snap['message'] = 'Data collected from NVR (best-effort): %d channels, %d HDD.' % (
            len(snap['channels']), len(snap['storage']))
        return snap

    snap['message'] = ('%s direct Collect is not available yet. Hikvision ISAPI and '
                       'Dahua CGI are supported; for this brand use Excel/CSV import or '
                       'the manufacturer tool.' % (brand or 'This brand'))
    return snap
