"""AinV Solution Bandwidth / Load backend (original code).

Measured bitrate only from the device's own encoder config:
- Hikvision ISAPI /ISAPI/Streaming/channels (videoMaxBitrate, kbps)
- Dahua CGI configManager Encode (MainFormat Video.BitRate, kbps)
- ONVIF GetVideoEncoderConfigurations (BitrateLimit, kbps) via app.onvif_call
Switch uplink load via SNMP v2c interface counters (user-supplied community,
never stored). Online switch specs search ONLY when confirm=True (the user
tapped OK in the app); only the model string leaves the device.
Credentials are used for the single device request and never saved/logged.
"""
import html
import re
import socket
import time
import urllib.parse
import urllib.request

from nvr_tools import http_auth_get


def _valid_ip(ip):
    parts = str(ip or "").split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def measured_bitrate(ip, brand, username, password, onvif_call=None):
    ip = str(ip or "").strip()
    if not _valid_ip(ip):
        return {"error": "Sahi device IP likhein."}
    brand = str(brand or "").strip().lower()
    errors = []
    if brand in ("hikvision", "unv", ""):
        try:
            code, body = http_auth_get(
                "http://%s/ISAPI/Streaming/channels" % ip, username, password)
            vals = [int(v) for v in re.findall(
                r"<videoMaxBitRate>(\d+)</videoMaxBitRate>", body or "")]
            if code == 200 and vals:
                main = max(vals)
                return {"ok": True, "mbps": round(main / 1000.0, 2),
                        "source": "Hikvision ISAPI encoder config (max bitrate)"}
            errors.append("ISAPI jawab nahi (HTTP %s)" % code)
        except Exception as e:
            errors.append("ISAPI: %s" % e)
    if brand in ("dahua", "cp plus", ""):
        try:
            code, body = http_auth_get(
                "http://%s/cgi-bin/configManager.cgi?action=getConfig&name=Encode" % ip,
                username, password)
            vals = [int(v) for v in re.findall(
                r"MainFormat\[\d+\]\.Video\.BitRate=(\d+)", body or "")]
            if code == 200 and vals:
                return {"ok": True, "mbps": round(max(vals) / 1000.0, 2),
                        "source": "Dahua Encode config (main stream bitrate)"}
            errors.append("Dahua CGI jawab nahi (HTTP %s)" % code)
        except Exception as e:
            errors.append("Dahua CGI: %s" % e)
    if onvif_call is not None:
        try:
            body = ("<trt:GetVideoEncoderConfigurations "
                    "xmlns:trt='http://www.onvif.org/ver10/media/wsdl'/>")
            xml = onvif_call(ip, body, username, password)
            vals = [int(v) for v in re.findall(
                r"<[^:>]*:?BitrateLimit[^>]*>(\d+)</", xml or "")]
            if vals:
                return {"ok": True, "mbps": round(max(vals) / 1000.0, 2),
                        "source": "ONVIF encoder config (BitrateLimit)"}
            errors.append("ONVIF encoder config khali")
        except Exception as e:
            errors.append("ONVIF: %s" % e)
    return {"error": "Measured bitrate nahi mila. " + "; ".join(errors[:3])}


# ---------------- SNMP v2c (minimal BER, read-only) ----------------
def _ber_len(n):
    if n < 128:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, val):
    return bytes([tag]) + _ber_len(len(val)) + val


def _oid_bytes(oid):
    parts = [int(x) for x in oid.split(".")]
    out = bytes([parts[0] * 40 + parts[1]])
    for p in parts[2:]:
        chunk = [p & 0x7F]
        p >>= 7
        while p:
            chunk.insert(0, 0x80 | (p & 0x7F))
            p >>= 7
        out += bytes(chunk)
    return _tlv(0x06, out)


def _snmp_get(ip, community, oids, timeout=3):
    req_id = int(time.time()) & 0x7FFFFFFF
    varbinds = b"".join(_tlv(0x30, _oid_bytes(o) + b"\x05\x00") for o in oids)
    pdu = _tlv(0xA0, _tlv(0x02, req_id.to_bytes(4, "big")) +
               _tlv(0x02, b"\x00") + _tlv(0x02, b"\x00") + _tlv(0x30, varbinds))
    msg = _tlv(0x30, _tlv(0x02, b"\x01") +
               _tlv(0x04, community.encode()) + pdu)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(msg, (ip, 161))
        data, _ = sock.recvfrom(8192)
    finally:
        sock.close()
    return _parse_varbinds(data)


def _read_tlv(data, i):
    tag = data[i]; i += 1
    ln = data[i]; i += 1
    if ln & 0x80:
        n = ln & 0x7F
        ln = int.from_bytes(data[i:i + n], "big"); i += n
    return tag, data[i:i + ln], i + ln


def _parse_varbinds(data):
    out = []
    # walk: SEQUENCE { version, community, PDU { reqid, err, erridx, SEQUENCE { varbinds } } }
    _, body, _ = _read_tlv(data, 0)
    i = 0
    _, _, i = _read_tlv(body, i)          # version
    _, _, i = _read_tlv(body, i)          # community
    _, pdu, _ = _read_tlv(body, i)
    j = 0
    for _ in range(3):
        _, _, j = _read_tlv(pdu, j)
    _, vblist, _ = _read_tlv(pdu, j)
    k = 0
    while k < len(vblist):
        _, vb, k = _read_tlv(vblist, k)
        _, oid_raw, m = _read_tlv(vb, 0)
        tag, val, _ = _read_tlv(vb, m)
        first = oid_raw[0]
        oid = "%d.%d" % (first // 40, first % 40)
        acc = 0
        for b in oid_raw[1:]:
            acc = (acc << 7) | (b & 0x7F)
            if not (b & 0x80):
                oid += ".%d" % acc
                acc = 0
        if tag in (0x02, 0x41, 0x42, 0x43, 0x46):  # int/counter/gauge/timeticks/counter64
            out.append((oid, int.from_bytes(val, "big") if val else 0))
        elif tag == 0x04:
            out.append((oid, val.decode("utf-8", "ignore")))
        else:
            out.append((oid, None))
    return out


def snmp_uplink(ip, community):
    ip = str(ip or "").strip()
    if not _valid_ip(ip):
        return {"error": "Sahi switch IP likhein."}
    if not community:
        return {"error": "SNMP community likhein."}
    # ifIndex 1..8 counters + speed; pick busiest interface
    oids = []
    for idx in range(1, 9):
        oids += ["1.3.6.1.2.1.2.2.1.10.%d" % idx,
                 "1.3.6.1.2.1.2.2.1.16.%d" % idx,
                 "1.3.6.1.2.1.2.2.1.5.%d" % idx]
    try:
        first = dict(_snmp_get(ip, community, oids))
        time.sleep(1.0)
        second = dict(_snmp_get(ip, community, oids))
    except Exception as e:
        return {"error": "SNMP jawab nahi (%s)" % e}
    best = None
    for idx in range(1, 9):
        kin, kout, ksp = ("1.3.6.1.2.1.2.2.1.10.%d" % idx,
                          "1.3.6.1.2.1.2.2.1.16.%d" % idx,
                          "1.3.6.1.2.1.2.2.1.5.%d" % idx)
        if first.get(kin) is None or second.get(kin) is None:
            continue
        din = (second[kin] - first[kin]) % (1 << 32)
        dout = (second.get(kout, 0) - first.get(kout, 0)) % (1 << 32)
        cand = (din + dout, din * 8 / 1e6, dout * 8 / 1e6,
                (second.get(ksp) or 0) / 1e6)
        if best is None or cand[0] > best[0]:
            best = cand
    if best is None:
        return {"error": "SNMP interface counters nahi mile."}
    return {"ok": True, "inMbps": round(best[1], 2), "outMbps": round(best[2], 2),
            "speedMbps": round(best[3], 1)}


# ---------------- online switch specs (permission-gated) ----------------
def online_switch_specs(model, confirm):
    model = str(model or "").strip()
    if not model:
        return {"error": "Model likhein."}
    if confirm is not True:
        return {"error": "permission_required",
                "message": "Online search ke liye pehle app mein OK dabayein."}
    q = urllib.parse.quote(model + " switch specifications switching capacity PoE budget uplink")
    url = "https://html.duckduckgo.com/html/?q=" + q
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AinV Solution"})
        with urllib.request.urlopen(req, timeout=12) as r:
            page = r.read().decode("utf-8", "ignore")
    except Exception as e:
        return {"found": False, "error": "internet nahi mila (%s)" % e}
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S)
    texts = [html.unescape(re.sub(r"<[^>]+>", " ", t)).strip() for t in snippets[:5]]
    texts = [re.sub(r"\s+", " ", t) for t in texts if t]
    if not texts:
        return {"found": False, "error": "search result khali"}
    joined = " ".join(texts)
    cap = 0.0
    m = re.search(r"switching capacity[^0-9]{0,20}([0-9]+(?:\.[0-9]+)?)\s*Gbps", joined, re.I)
    if m:
        cap = float(m.group(1))
    poe = 0
    m = re.search(r"PoE[^0-9]{0,30}([0-9]{2,4})\s*W", joined, re.I)
    if m:
        poe = int(m.group(1))
    up = 10000 if re.search(r"10\s*G(?:bps|igabit|E SFP)", joined, re.I) else 1000
    if re.search(r"10/100\s*Mbps", joined) and not re.search(r"1000|Gigabit", joined, re.I):
        up = 100
    return {"found": True, "model": model, "cap": cap, "up": up, "poe": poe,
            "ports": 0, "summary": texts[0][:400],
            "source": "DuckDuckGo search: " + model}


# ---------------- switch MAC table (port mapping) ----------------
def _snmp_pdu(ip, community, oid, pdu_tag, timeout=3):
    req_id = int(time.time() * 1000) & 0x7FFFFFFF
    varbinds = _tlv(0x30, _oid_bytes(oid) + b"\x05\x00")
    pdu = _tlv(pdu_tag, _tlv(0x02, req_id.to_bytes(4, "big")) +
               _tlv(0x02, b"\x00") + _tlv(0x02, b"\x00") + _tlv(0x30, varbinds))
    msg = _tlv(0x30, _tlv(0x02, b"\x01") + _tlv(0x04, community.encode()) + pdu)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(msg, (ip, 161))
        data, _ = sock.recvfrom(16384)
    finally:
        sock.close()
    return _parse_varbinds(data)


def _snmp_walk(ip, community, base_oid, cap=2000):
    """GETNEXT walk under base_oid. Returns [(oid, value), ...]."""
    out, cur = [], base_oid
    for _ in range(cap):
        res = _snmp_pdu(ip, community, cur, 0xA1)  # GetNextRequest
        if not res:
            break
        oid, val = res[0]
        if val is None or not (oid == base_oid or oid.startswith(base_oid + ".")):
            break
        out.append((oid, val))
        if oid == cur:
            break
        cur = oid
    return out


def _mac_table_from_walks(fdb, base_port_ifindex, if_names):
    """Pure mapping: dot1dTpFdbPort rows (MAC in OID suffix -> bridge port),
    dot1dBasePortIfIndex (bridge port -> ifIndex), ifName/ifDescr."""
    entries = []
    for oid, bridge_port in fdb:
        parts = oid.split(".")
        if len(parts) < 6:
            continue
        try:
            mac_bytes = [int(x) for x in parts[-6:]]
        except ValueError:
            continue
        if any(b > 255 for b in mac_bytes):
            continue
        mac = ":".join("%02X" % b for b in mac_bytes)
        if_index = base_port_ifindex.get(bridge_port, bridge_port)
        port = if_names.get(if_index) or str(bridge_port)
        entries.append({"mac": mac, "port": str(port),
                        "bridgePort": bridge_port, "ifIndex": if_index})
    return entries


def snmp_mac_table(ip, community):
    """Managed-switch MAC -> port table via SNMP v2c (read-only).

    dot1dTpFdbPort 1.3.6.1.2.1.17.4.3.1.2, fallback Q-BRIDGE
    dot1qTpFdbPort 1.3.6.1.2.1.17.7.1.2.2.1.2 (VLAN id before MAC).
    Community is used for this request only, never stored/logged.
    Unmanaged switches have no SNMP/MAC table: caller must say so.
    """
    ip = str(ip or "").strip()
    if not _valid_ip(ip):
        return {"error": "Enter a valid switch IP."}
    if not community:
        return {"error": "Enter the SNMP community."}
    try:
        fdb = _snmp_walk(ip, community, "1.3.6.1.2.1.17.4.3.1.2")
        if not fdb:  # Q-BRIDGE: strip VLAN segment before MAC
            q = _snmp_walk(ip, community, "1.3.6.1.2.1.17.7.1.2.2.1.2")
            fdb = [(".".join(o.split(".")[:-7] + o.split(".")[-6:]), v)
                   for o, v in q]
        base = {}
        for oid, val in _snmp_walk(ip, community, "1.3.6.1.2.1.17.1.4.1.2"):
            try:
                base[int(oid.split(".")[-1])] = val
            except (ValueError, TypeError):
                pass
        names = {}
        for base_oid in ("1.3.6.1.2.1.31.1.1.1.1", "1.3.6.1.2.1.2.2.1.2"):
            for oid, val in _snmp_walk(ip, community, base_oid, cap=512):
                try:
                    idx = int(oid.split(".")[-1])
                except ValueError:
                    continue
                if val and idx not in names:
                    names[idx] = str(val)
    except Exception as e:
        return {"error": "No SNMP reply (%s). Managed switch? SNMP on? "
                         "Community correct?" % e}
    entries = _mac_table_from_walks(fdb, base, names)
    if not entries:
        return {"error": "Switch replied but MAC table is empty. "
                         "Unmanaged switch cannot be discovered."}
    return {"ok": True, "entries": entries, "count": len(entries)}
