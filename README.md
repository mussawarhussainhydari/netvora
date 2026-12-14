# Netvora

Netvora is a CCTV, network and ZK attendance/access control assistant for site technicians.

It helps with site memory, device lists, fault history, LAN scanning, and bandwidth/storage calculations. Configuration changes require user approval.

## Android signing

Release APKs are signed with the permanent Netvora release key. The keystore and its passwords are stored only as GitHub Actions secrets (ANDROID_KEYSTORE_BASE64, ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS, ANDROID_KEY_PASSWORD) and must never be committed. The build workflow decodes the keystore from secrets, builds assembleRelease, and verifies the APK signature. Users upgrading from v2.4.0 or earlier must uninstall the old app one last time before installing v2.5.0; future updates install over v2.5.0.
