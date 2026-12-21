"""v1.5.12.50 scan interface fix: local LAN first, virtual/CGNAT last,
dropdown selection respected on Scan (not nets[0])."""
import pathlib
R = pathlib.Path(__file__).resolve().parent.parent
for rel in ["scanner_table.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/ExtraFeatures.java"]:
    s = (R / rel).read_text()
    assert "ifaceRank" in s and "100&&p[1]>=64" in s, rel
    assert "state.selectedNet" in s, rel
    assert "var cn=state.selectedNet" in s, rel
    assert "var cn=state.nets[0]" not in s, rel
    assert "seedSelfGateway(state.selectedNet" in s, rel
    assert "sel.value=String(Math.max(0,nets.indexOf(chosen)))" in s, rel
    print("PASS", rel)
# backend ranking
import sys
sys.path.insert(0, str(R))
import net_tools
src = (R / "net_tools.py").read_text()
assert "CGNAT/virtual last" in src
assert "primary = nets[0]" in src
info = net_tools.network_info()
ips = [n["ip"] for n in info["interfaces"]]
def rank(ip):
    o = [int(x) for x in ip.split(".")]
    if o[0] == 192 and o[1] == 168: return 0
    if o[0] == 10: return 1
    if o[0] == 172 and 16 <= o[1] <= 31: return 2
    if o[0] == 100 and 64 <= o[1] <= 127: return 9
    return 5
assert ips == sorted(ips, key=rank), ips
if ips:
    assert info["primary"]["ip"] == ips[0]
print("PASS backend order", ips)
print("ALL PASS")
