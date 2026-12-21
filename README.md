# AinV Solution

AinV Solution (formerly AinView, originally Netvora) is a CCTV, networking and ZK attendance/access control assistant for site technicians, under the main brand **AinV**. Tagline: SCAN - DIAGNOSE - SOLVE. The inbuilt AI assistant is **AinV Ai**.

It helps with site memory, device lists, fault history, LAN scanning, and bandwidth/storage calculations. Configuration changes require user approval.

## v1.5.12.50

- **Renamed to AinV Solution** (main brand AinV; PDF editor is AinV PDF Editor, AI is AinV Ai). Android app label, headers, window titles, installer and shortcuts now say AinV Solution; downloads are `AinV-Solution.apk`, `AinV-Solution.exe` and `AinV-Solution-Setup.exe` (`AinV-Ai.exe` unchanged).
- Install-over safe: same package ID (`com.netvora.app`), same signing key, same data folder, so Site Vault, saved devices and settings are preserved. The logo image still reads "AinView SOLUTIONS" until new artwork is approved.

## v1.5.12.22

- **AinV Ai voice notes**: send a voice note, AinV Ai understands it and replies with a voice note plus text. Typed messages keep text replies with a speaker button.
- **Laptop control (desktop)**: "laptop slow hai check karo" diagnosis in chat; install/uninstall/download/delete/open only after in-chat confirmation.
- **English default + Language setting**: English / Roman Urdu / Urdu (RTL) in Ai Settings.
- Downloads: [Netvora.apk](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.22/Netvora.apk) - [Netvora.exe](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.22/Netvora.exe) (file names pending workflow rename; app inside is AinView)

## v1.5.12.21

- **AinV Ai online**: apni free Google Gemini API key AinV Ai settings mein dalen (aistudio.google.com/apikey, card nahi chahiye). Key sirf device par save hoti hai aur sirf Google Gemini ko jati hai. Online sawal/search ka jawab Gemini deta hai; Site Vault passwords kabhi Gemini ko nahi bheje jate.
- **Offline search behtar**: Roman Urdu har spelling chalti hai, maslan "site vault men al ghurair dhondo".
- **Seekhna**: "seekho: sawal = jawab" se AinV Ai yaad rakhta hai, sirf is device par.
- Big home logo removed, corner logo tap opens sidebar/menu (hamburger removed), branding/background/data preserved, same package/signing install-over.
- Downloads: [Netvora.apk](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.21/Netvora.apk) - [Netvora.exe](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.21/Netvora.exe) (file names pending workflow rename; app inside is AinView)

## v1.5.12.16

- Saved Devices duplicates fixed (dedupe by IP, MAC/model/brand merged), Bandwidth calculation clearer (decimal %, estimate basis, brand auto from device), clicking a device IP opens its page in the browser, table headers readable, Current Subnet vs Specified Range clearly different, professional design with subtle pattern, and Check Update now shows a direct Download button (EXE on desktop, APK on Android).

- Bandwidth / Load page: select one camera for its Mbps, select all for total load and NVR incoming Mbps, switch uplink load vs capacity (100 Mbps / 1 Gbps / 10 Gbps) with OK/Warning/Overload verdict. Measured bitrate comes from the device encoder config (Hikvision ISAPI, Dahua Encode CGI, ONVIF) only when the device answers; otherwise the value is clearly labelled ESTIMATE. Switch model capacity (switching capacity, uplink, PoE budget, approx camera count) from a built-in database; online spec search runs only after the user taps OK in the app and sends only the model string. SNMP v2c uplink load for managed switches (community typed by user, never saved).
- Scan popups fix retained: ping/arp/traceroute console windows no longer flash on Windows during scan (CREATE_NO_WINDOW), sidebar navigation hardened, Free IPs collapsed by default.
- Downloads: [Netvora.apk](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.16/Netvora.apk) - [Netvora.exe](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.16/Netvora.exe)

## v1.5.12.12

- Proper Windows desktop software: double-click Netvora.exe opens its own Netvora window (own taskbar icon, minimize/maximize/close) - no browser, no localhost page, no Python install needed. Works offline on the site LAN. Data is kept in %APPDATA%\Netvora so Site Vault/saved devices survive updates. Note: Site Vault entries saved in the old browser version do not move automatically - import your Excel/CSV once in Site Vault in the desktop app.
- Downloads: [Netvora.apk](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.12/Netvora.apk) - [Netvora.exe](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.12/Netvora.exe)

## v1.5.12.11

- Desktop scan HTTP 404 fixed (POST /api/scan), duplicate Device Management / Site Vault / Home removed, Home Device Management summary, Current Subnet / Specified Range scanner with Export CSV and Manually Add, clean Saved Devices table.
- Downloads: [Netvora.apk](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.11/Netvora.apk) - [Netvora.exe](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.11/Netvora.exe)

## v1.5.12.10
- Added Wisenet / Hanwha (Hanwha Vision, formerly Samsung Techwin) and CP Plus (Aditya Infotech) camera brands: scanner brand tabs/filters beside Hikvision, Dahua, UNV and ZK; detection by MAC OUI, hostname/model keywords, ONVIF scopes/manufacturer and HTTP title/banner; Device Reset brand list with official reset guidance; NVR Camera Passwords brand options.

## v1.5.12.9 Home / Saved Devices / Site Vault search fixes

- Home: duplicate old tile grid removed; only Device/Site/Tools icon sections remain, dark navy cards.
- Saved Devices: scanner Save and Saved Devices share netvora_devices key with migration; IP/name/type search works.
- Site Vault: live search filters site/device/username/IP, only matches, no-match message. Share checkbox and Is Site Ki Saari Share Select buttons removed.
- Android IP scan and SADP/ONVIF discovery now run in a foreground service, so scanning continues when Netvora is minimized or the screen is off. A persistent notification shows progress with a Stop action, results are saved and restored when you return, and a completion notification reports how many devices were found.
- Added scan CSV export, saved IP ranges, device-type confidence reasons, site snapshot compare (new/missing/changed), Wake-on-LAN, ping graph, traceroute, an expanded offline MAC vendor list, and an RTSP open-in-player helper (Android) / copy-for-VLC helper (desktop).
- In-app RTSP live view is deferred to a later release.
- Site Vault: one huge WhatsApp message with many sites concatenated in running text now splits into separate entries per site (username, password(s) including Cam pwd lists, IP, device type, gateway/subnet/IDF notes). Direct Excel .xlsx import inside Site Vault (Site, Device, Username, Password, IP columns, parsed locally), plus .zip/.txt/.csv/paste. Import preview is grouped by site with counts, search, and select/unselect all.
- Downloads: [Netvora.apk](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.9/Netvora.apk) - [Netvora.exe](https://github.com/mussawarhussainhydari/netvora/releases/download/v1.5.12.9/Netvora.exe)

## Android signing

Release APKs are signed with the permanent Netvora release key. The keystore and its passwords are stored only as GitHub Actions secrets (ANDROID_KEYSTORE_BASE64, ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS, ANDROID_KEY_PASSWORD) and must never be committed. The build workflow decodes the keystore from secrets, builds assembleRelease, and verifies the APK signature. Users upgrading from v2.4.0 or earlier must uninstall the old app one last time before installing v2.5.0; future updates install over v2.5.0.

## Version numbering

Display versions stay on the 1.5.12.x line: v1.5.12.3, then v1.5.12.4, v1.5.12.7,
v1.5.12.9, and so on — only the last number increments. The internal
version_code keeps increasing above the old codes (v2.6.1 was 261,
v2.6.2 was 262, v1.5.12.1 was 263, v1.5.12.3 was 265,
v1.5.12.4 was 266, v1.5.12.7 was 269, v1.5.12.9 is 270), and update detection compares version_code,
not the display string, so Android install-over updates keep working.
Note: the already-installed v2.6.1/v2.6.2 apps only compared version
strings, so moving to v1.5.12.9 needs one manual direct APK/EXE
download (it installs over both); after that,
.2/.3 updates are offered in-app by version_code.

## v1.5.12.4 Site Vault import fix

WhatsApp export ZIP import (chat txt read inside the ZIP), clean site names with no date/time/sender, entries grouped by site and device type (NVR/DVR, Camera, Server, Access Control/ZK, Router/WiFi, Other), and Android file chooser fix (ZIP/TXT/CSV/.netvora selectable, cancel handled). Internal versionCode 266.

## v1.5.12.3 navigation fix

Home Dashboard tiles and sidebar entries open again. Root cause: the Android scan-tools JS (ExtraFeatures) is a Java text block, which turned JS backslash escapes into a literal newline/unescaped quote, so the whole main script failed to parse and go() was undefined. Escapes are fixed, extra JS now runs in its own script block, and tests/check_navigation.py regression-tests every tile/sidebar entry in CI.

## Site Vault (v1.5.12.9)

Site Vault keeps site usernames/passwords on the device only, encrypted with
AES-GCM-256; the key is derived from the user's PIN with PBKDF2-SHA256
(210,000 iterations, random salt and IV). The PIN and plaintext passwords are
never stored. If the PIN is forgotten, the vault cannot be recovered — it can
only be deleted and recreated.

Import happens inside the app: a WhatsApp exported chat `.zip` or `.txt` file
(Export chat → Without media), bulk-pasted messages (including one huge message with many sites concatenated in running text, split into separate entries per site), a CSV file, or an Excel .xlsx file with the
columns `Site Name,Location,Device Type,Device Name,IP Address,Username,Password,Notes`.
Only messages that look like site credentials are kept; unrelated chat is
ignored and never saved. A preview with select/unselect is shown before saving,
and duplicates are removed.

Sharing: select one site (or selected entries), set a separate share PIN, and
Netvora creates an encrypted `.netvora` file. A colleague opens it in Netvora
with that PIN and can search/view/copy the entries. Send the PIN separately
from the file. There is no plaintext password export.

On the laptop, open Netvora at `http://127.0.0.1:8765` so the browser allows
WebCrypto; the LAN IP address is not a secure context in most browsers.

`site_vault.js` is the single source for the vault UI/logic.
`tools/sync_site_vault.py` embeds it into `app.py` and `MainActivity.java`;
run it after editing the vault, then run the tests:

    node --test tests/site_vault.test.js
    python3 tests/check_embedded_vault.py

AinV Ai v1.5.12.21: smart vault lookup in chat with context follow-ups.

## Temporary Mode (colleague ke laptop par)

`AinView.exe --temporary` (ya `AinView-Temporary.bat`) chalane se PIN lock
lagta hai, saara data temporary folder mein rehta hai (normal Site Vault /
saved data touch nahi hota), remember-password band rehta hai, aur band
karne par data delete ho jata hai. Normal mode mein Home/Settings card se
PIN pehle set kar sakte hain (sirf hash save hota hai); doosre laptop par
pehli dafa session PIN set hota hai. "Band karke file bhi delete" helper
.bat se band hone ke baad EXE delete karti hai, kyunke chal rahi EXE khud
ko delete nahi kar sakti. Web/server wala login abhi nahi hai, baad mein.
