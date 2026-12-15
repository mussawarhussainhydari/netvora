# Netvora

Netvora is a CCTV, network and ZK attendance/access control assistant for site technicians.

It helps with site memory, device lists, fault history, LAN scanning, and bandwidth/storage calculations. Configuration changes require user approval.

## v2.6.2

- Android IP scan and SADP/ONVIF discovery now run in a foreground service, so scanning continues when Netvora is minimized or the screen is off. A persistent notification shows progress with a Stop action, results are saved and restored when you return, and a completion notification reports how many devices were found.
- Added scan CSV export, saved IP ranges, device-type confidence reasons, site snapshot compare (new/missing/changed), Wake-on-LAN, ping graph, traceroute, an expanded offline MAC vendor list, and an RTSP open-in-player helper (Android) / copy-for-VLC helper (desktop).
- In-app RTSP live view is deferred to a later release.
- Downloads: [Netvora.apk](https://github.com/mussawarhussainhydari/netvora/releases/download/v2.6.2/Netvora.apk) - [Netvora.exe](https://github.com/mussawarhussainhydari/netvora/releases/download/v2.6.2/Netvora.exe)

## Android signing

Release APKs are signed with the permanent Netvora release key. The keystore and its passwords are stored only as GitHub Actions secrets (ANDROID_KEYSTORE_BASE64, ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS, ANDROID_KEY_PASSWORD) and must never be committed. The build workflow decodes the keystore from secrets, builds assembleRelease, and verifies the APK signature. Users upgrading from v2.4.0 or earlier must uninstall the old app one last time before installing v2.5.0; future updates install over v2.5.0.
