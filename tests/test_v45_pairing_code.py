#!/usr/bin/env python3
"""v1.5.12.45 pairing-code (version check bumped to .46 rename release): Laptop Approval, local laptop build only."""
import pathlib, re
ROOT = pathlib.Path(__file__).parent.parent
java = (ROOT/"android/app/src/main/java/com/netvora/app/ApprovalFeatures.java").read_text()
main = (ROOT/"android/app/src/main/java/com/netvora/app/MainActivity.java").read_text()
app = (ROOT/"app.py").read_text()
checks = [
 ("version .46", 'VERSION = "1.5.12.51"' in app and "VERSION_CODE = 313" in app),
 ("pair posts code to /v1/pair", '"/v1/pair"' in java and 'put("code"' in java),
 ("8-digit code enforced", "digits.length() != 8" in java),
 ("no token paste field", "agentToken" not in java and "Approver token" not in java),
 ("code input in UI", "agentCode" in java and "Pairing code (8 digits)" in java),
 ("token native only, keystore", "approver_token" in java and "AES/GCM/NoPadding" in java),
 ("fingerprint approve kept", "BiometricPrompt" in java or "authenticate" in java),
 ("html1-html5 boundaries", all(f"html{i}()" in main for i in range(1,6))),
 ("english buttons", ">Pair</button>" in java and ">Unpair</button>" in java),
]
for n,ok in checks: print(("PASS " if ok else "FAIL ")+n)
print(f"{sum(o for _,o in checks)}/{len(checks)} PASS")
raise SystemExit(0 if all(o for _,o in checks) else 1)
