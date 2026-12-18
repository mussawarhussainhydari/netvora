"""v1.5.12.25: Free IPs collapsed by default in all three scanner copies."""
import pathlib
root = pathlib.Path(__file__).resolve().parent.parent
for rel in ["scanner_table.js", "net_tools.py",
            "android/app/src/main/java/com/netvora/app/ExtraFeatures.java"]:
    t = (root / rel).read_text(encoding="utf-8")
    assert "freeOpen:false" in t, rel + ": freeOpen must default false"
    assert "function renderFree()" in t, rel + ": renderFree missing"
    assert "nvFreeToggle" in t and "Free IPs (" in t, rel + ": toggle missing"
    # chips only rendered when open
    assert "state.freeOpen?(" in t, rel + ": chips must be gated on freeOpen"
    # old always-render 253-chip line gone
    assert "line-height:1.9" not in t, rel + ": old chip grid still present"
    # render cache prevents repeated heavy re-render
    assert "freeCacheKey" in t, rel + ": render cache missing"
    # scan guard + button state, no double scan
    assert "if(state.scanning)return;" in t, rel + ": scan guard missing"
    assert "sb.disabled=true" in t and "b2.disabled=false" in t, rel + ": scan button state"
    # no alert/confirm in scanner module
    assert "alert(" not in t.split("function runScan")[1].split("function hideOld")[0], rel
print("PASS free IPs collapsed by default, toggle, cache, scan guard (3 copies)")
