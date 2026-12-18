import pathlib, sys
R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R))
import app, nvr_tools

# 94:E1:AC and F8:4D:FC are both Hikvision OUIs (IEEE registry).
d = app.identify_device({"ip": "192.168.1.22", "mac": "94:E1:AC:52:18:BB",
                         "open_ports": [80, 554, 8000], "type": "Camera/NVR", "hostname": "", "model": "", "title": ""})
assert d["brand"] == "Hikvision", d
assert d["type"] == "Unknown type (Camera/NVR?)", d
d = app.identify_device({"ip": "192.168.1.30", "mac": "F8:4D:FC:36:BE:80",
                         "open_ports": [80, 554, 8000], "type": "Camera/NVR", "hostname": "", "model": "DS-2CD2143G2-I", "title": ""})
assert d["brand"] == "Hikvision" and d["type"] == "Camera (IPC)", d
d = app.identify_device({"ip": "192.168.1.64", "mac": "94:E1:AC:00:00:01",
                         "open_ports": [80, 554, 8000], "type": "Camera/NVR", "hostname": "", "model": "DS-7632NI-K2", "title": ""})
assert d["brand"] == "Hikvision" and d["type"] == "NVR", d
d = app.identify_device({"ip": "192.168.1.99", "mac": "00:11:22:33:44:55",
                         "open_ports": [80], "type": "", "hostname": "", "model": "", "title": ""})
assert d["brand"] == "Other", d
# 8000 SDK port alone with RTSP is Hikvision evidence even without OUI.
d = app.identify_device({"ip": "192.168.1.50", "mac": "", "open_ports": [554, 8000],
                         "type": "Camera/NVR", "hostname": "", "model": "", "title": ""})
assert d["brand"] == "Hikvision", d

# SADP reply must keep model/serial/mac (old code overwrote it with ONVIF parse).
sadp_xml = ("<ProbeMatch><IPv4Address>192.168.1.30</IPv4Address>"
            "<DeviceType>DS-2CD2143G2-I</DeviceType>"
            "<DeviceSN>DS-2CD2143G2-I20240101AAWR1234567</DeviceSN>"
            "<MAC>f8:4d:fc:36:be:80</MAC><SoftwareVersion>V5.7.0</SoftwareVersion>"
            "<Activated>true</Activated></ProbeMatch>")

class FakeSock:
    def __init__(self, *a): self.sent = False
    def settimeout(self, t): pass
    def sendto(self, payload, addr): self.sent = True
    def recvfrom(self, n):
        if not hasattr(self, "done"):
            self.done = True
            return sadp_xml.encode(), ("192.168.1.30", 37020)
        raise nvr_tools.socket.timeout()
    def close(self): pass

orig = nvr_tools.socket.socket
nvr_tools.socket.socket = lambda *a, **k: FakeSock()
try:
    devices, seen = [], set()
    # shorten wait: patch time so loop ends quickly after first timeout cycle
    real_time = nvr_tools.time.time
    calls = {"n": 0}
    def fake_time():
        calls["n"] += 1
        return real_time() + (10 if calls["n"] > 3 else 0)
    nvr_tools.time.time = fake_time
    nvr_tools._probe_udp(37020, "<Probe/>", "SADP", devices, seen)
finally:
    nvr_tools.socket.socket = orig
    nvr_tools.time.time = real_time
assert len(devices) == 1, devices
assert devices[0]["model"] == "DS-2CD2143G2-I", devices
assert devices[0]["serial"].startswith("DS-2CD"), devices
assert devices[0]["mac"] == "f8:4d:fc:36:be:80", devices
assert devices[0]["brand"] == "Hikvision", devices
print("device identify + sadp parse ok")
