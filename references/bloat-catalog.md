# Deterministic Bloat & Telemetry Catalog

Use this catalog together with the live device audit (`scripts/audit_bloat.sh` and `dumpsys meminfo`) so every device gets the proven deterministic baseline **plus** any extra device-specific bloat discovered on that phone.

All disables should use `pm disable-user --user 0 <pkg>` (reversible via `pm enable <pkg>`).

---

## Tier 1: Proven Baseline Bloat, Meta Stubs & Telemetry

If present and enabled on the phone (`pm list packages --user 0 -e`), include these in the **Recommended Baseline Debloat** option (shown in the approval table):

### Cross-Device / Meta / Google Telemetry
- `com.facebook.appmanager` (Meta App Manager)
- `com.facebook.system` (Meta App Installer)
- `com.facebook.services` (Meta Services)
- `com.google.mainline.telemetry` (Google Mainline Telemetry)
- `com.google.android.adservices.api` (Google AdServices API)
- `com.android.providers.partnerbookmarks` (Partner Bookmarks)

### Samsung Telemetry, Diagnostics & Ad/Discovery Stubs
- `com.samsung.discover` (Samsung Discover — also check/clear app data)
- `com.samsung.discover.sep`
- `com.mygalaxy.service`
- `com.sec.android.diagmonagent` (Samsung Diagnostics)
- `com.samsung.android.dqagent` (Device Quality Agent)
- `com.samsung.android.rubin.app` (Customization Service tracking)
- `com.samsung.android.da.daagent` (Device Analytics)
- `com.samsung.android.knox.analytics.uploader` (Knox Analytics Uploader)
- `com.samsung.attribution` (Attribution tracking)
- `com.sec.android.app.chromecustomizations` (Samsung Chrome partner customizations)
- `com.samsung.android.privacydashboard` (Privacy Dashboard history logger)
- `com.samsung.android.networkdiagnostic` (Network Diagnostics)
- `com.samsung.drmboost`
- `com.samsung.ipservice`
- `com.samsung.android.scpm` (Samsung Configuration Policy Manager)
- `com.sec.spp.push` (Samsung Push Service — does not affect WhatsApp/Instagram/Google FCM notifications)

---

## Tier 2: Common Optional OEM Extras (Ask User Before Disabling)

Present these dynamically only if installed/enabled on the target device, explaining any feature trade-offs:

- **Gaming / Kids / AR / Lockscreen Ads:**
  - `com.samsung.android.game.gamehome` (Gaming Hub)
  - `com.samsung.android.game.gametools` (Game Booster)
  - `com.samsung.android.game.gos` (Game Optimizing Service)
  - `com.sec.android.app.kidshome`, `com.samsung.android.kidsinstaller`
  - `com.samsung.android.aremojieditor`, `com.sec.android.mimage.avatarstickers`, `com.samsung.android.stickercenter`, `com.samsung.android.arzone`
  - `com.samsung.android.dynamiclock` (Glance / Dynamic Lockscreen)
  - `com.samsung.storyservice` (Gallery Stories)
- **Ecosystem / Background Services (only disable if user confirms unused & no active widget relies on them):**
  - `com.sec.android.daemonapp` (Weather daemon & widget)
  - `com.samsung.android.scs` (Samsung Core Services on-device text/entity scanner)
  - `com.google.android.as` (Android System Intelligence — Live Caption / Now Playing / Smart Text)
  - `com.samsung.android.app.routines` (Modes & Routines)
  - `com.samsung.android.scloud` (Samsung Cloud)
  - `com.samsung.android.mdecservice` (Call & text on other devices)
  - `com.samsung.android.smartmirroring` (Smart View)
  - `com.sec.android.app.shealth` (Samsung Health — confirm step tracking & widgets are unused)

---

## Tier 3: Dynamic Pattern Discovery (Non-Samsung / Carrier / Other OEMs)

When auditing any Android phone (Pixel, OnePlus, Xiaomi, Motorola, Nothing, carrier-branded, etc.), scan `pm list packages --user 0 -e -s` for additional telemetry, adware, or carrier stubs such as:
- `analytics`, `telemetry`, `diag`, `feedback`, `adservices`, `ads`, `partner`, `aura`, `ironsource`, `glance`, `oobe`, `discover`, `appcloud`, `msa`, `joyose`, `crashbox`, `heytap`, `nearme`

Always inspect any matched package in `dumpsys meminfo` and verify its purpose before proposing it in the user's approval table.

---

## Safety Allowlist (Do NOT Disable Blindly)

- **Core Android / Google:** `com.google.android.gms`, `com.google.android.gsf`, `com.android.vending`, `com.google.android.webview`, `com.android.systemui`, `com.android.phone`, `com.android.providers.*` (except `partnerbookmarks`)
- **Camera & Gallery:** `com.sec.android.app.camera`, `com.sec.android.gallery3d`, `com.samsung.faceservice`, `com.samsung.android.provider.filterprovider`, `com.sec.android.mimage.photoretouching`, `com.samsung.android.smartcapture`
- **Wallpaper / Launcher / Input:** `com.samsung.android.wallpaper.live`, `com.sec.android.app.launcher`, active keyboard IME
- **Quick Share / Assistant (unless user asks to remove):** `com.samsung.android.app.sharelive`, `com.samsung.android.mcfserver`, `com.samsung.android.mcfds`, `com.samsung.android.beaconmanager`, `com.google.android.googlequicksearchbox`
- **Knox / Biometrics / Telephony / IMS:** `com.sec.imsservice`, `com.sec.epdg`, `com.samsung.android.biometrics.*`, `com.samsung.android.knox.containercore`, `com.samsung.knox.securefolder`
