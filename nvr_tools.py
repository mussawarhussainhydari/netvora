"""AinView SADP/ONVIF discovery and NVR camera helpers.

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


def http_auth_get(url, user, password):
    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    mgr.add_password(None, url, user, password)
    opener = urllib.request.build_opener(
        urllib.request.HTTPDigestAuthHandler(mgr),
        urllib.request.HTTPBasicAuthHandler(mgr),
    )
    try:
        with opener.open(url, timeout=6) as r:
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
