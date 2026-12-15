# ADB Reference Commands

## 1. Connectivity & Device Info
```bash
ioreg -p IOUSB -w 0
adb devices -l
adb -s <SERIAL> shell "getprop ro.product.model; getprop ro.build.version.release; pm list users; df -h /data; free -m"
```

## 2. Memory, Widgets & Settings Audit
```bash
adb -s <SERIAL> shell "dumpsys meminfo | head -n 50"
adb -s <SERIAL> shell "dumpsys appwidget | grep 'provider='"
adb -s <SERIAL> shell "settings get global window_animation_scale; settings get global transition_animation_scale; settings get global animator_duration_scale; settings get global cached_apps_freezer; settings get secure enabled_accessibility_services"
adb -s <SERIAL> shell "dumpsys display | grep -E 'mActiveModeId|mActiveRenderFrameRate|supportedModes|REFRESH_RATE_MODE' | head -n 15"
```

## 3. Package & Storage Audit
```bash
adb -s <SERIAL> shell pm list packages --user 0 -e -s
adb -s <SERIAL> shell pm list packages --user 0 -e -3
adb -s <SERIAL> shell pm list packages --user 0 -d
adb -s <SERIAL> shell dumpsys diskstats
adb -s <SERIAL> shell "du -sh /sdcard/*"
```

## 4. Safe Deduplication Check
```bash
adb -s <SERIAL> shell 'for f in /sdcard/Download/*; do [ -f "$f" ] && md5sum "$f"; done'
```

## 5. Reversible Tuning & Compilation
```bash
# Animations (safe fast values: 0.25 or 0.5)
adb -s <SERIAL> shell "settings put global window_animation_scale 0.25 && settings put global transition_animation_scale 0.25 && settings put global animator_duration_scale 0.25"

# App freezer
adb -s <SERIAL> shell "settings put global cached_apps_freezer enabled"

# Disable / re-enable bloat for user 0
adb -s <SERIAL> shell "pm disable-user --user 0 <pkg>"
adb -s <SERIAL> shell "pm enable <pkg>"

# Priority app protection + full AOT compilation
adb -s <SERIAL> shell "cmd appops set <pkg> RUN_ANY_IN_BACKGROUND allow && am set-standby-bucket <pkg> active && cmd deviceidle whitelist +<pkg> && cmd package compile -m speed <pkg>"

# Background restriction for non-priority, non-widget apps
adb -s <SERIAL> shell "cmd appops set <pkg> RUN_ANY_IN_BACKGROUND ignore && am set-standby-bucket <pkg> restricted && am force-stop <pkg>"
```
