---
name: android-optimize
description: >-
  Interactive runbook to audit, debloat, clean storage, and optimize RAM/performance
  on any Android phone over ADB. Use when the user asks to optimize, speed up,
  debloat, free storage, or fix lag/RAM pressure on an Android device.
---

# Android Phone Optimizer

Follow this phased workflow to safely clean up storage, debloat background services, and maximize responsiveness on an Android phone via `adb` while strictly respecting the user's preferences.

## Phase 1: Connect & Load Existing Preferences

1. Check if a prior optimization log exists (for example in `~/Documents/*optimization-log.md`) and read it first if the user references prior preferences.
2. Verify USB and ADB connectivity (on macOS, `adb` requires `BypassSandbox: true` to reach `tcp:5037`):
   - `ioreg -p IOUSB -w 0` (confirms physical USB connection on macOS)
   - `adb devices -l`
3. If `adb devices -l` is empty or `unauthorized`:
   - Guide the user to enable **Developer options → USB debugging**, unlock the phone, switch USB mode away from charging-only if needed, and accept **Allow USB debugging?**.
   - Stop and wait until `adb devices -l` shows `device`.

## Phase 2: Read-Only Diagnostic Audit

Always inspect before changing anything. Gather:

1. **Device, Storage & RAM:**
   - `adb -s <SERIAL> shell "getprop ro.product.model; getprop ro.build.version.release; pm list users; df -h /data; free -m"`
   - Check `dumpsys diskstats` to get total `App Cache Size` and per-package `App/Data/Cache` sizes (note: disabled apps still keep full APK + data on disk!).
   - Check top `/sdcard` folders (`du -sh /sdcard/*`), WhatsApp media/DBs, Call Recordings, Camera `.mp4` sizes by year, and `/sdcard/Download` APKs / large files.
2. **RAM, Active Widgets & Settings:**
   - `adb -s <SERIAL> shell "dumpsys meminfo | head -n 50"` (watch for heavy OEM telemetry, secondary profiles like `user 150` Secure Folder, and active accessibility services).
   - `adb -s <SERIAL> shell "dumpsys appwidget | grep 'provider='"` (record every active home-screen widget provider so you never break live widgets silently).
   - Check current animation scales (`window_animation_scale`, `transition_animation_scale`, `animator_duration_scale`), `cached_apps_freezer`, display refresh rate modes (`dumpsys display`), and `enabled_accessibility_services`.
   - Run [audit_bloat.sh](./scripts/audit_bloat.sh) (`<SERIAL>`) to deterministically match the proven baseline packages from [bloat-catalog.md](./references/bloat-catalog.md) **and** surface any additional OEM/carrier telemetry or adware enabled on this specific phone.
   - Also list all enabled/disabled user packages (`pm list packages --user 0 -e -3` / `-d`) and check `dumpsys meminfo | head -n 50` to spot what is actively consuming RAM right now.

See [ADB Reference Commands](./references/adb-commands.md) for the exact inspection and parsing snippets.

## Phase 3: Dynamic Scan-Driven Questions & Approval Table

Never ask generic questions blindly—use the **exact numbers, apps, widgets, and bottlenecks discovered in Phase 2** to give concrete suggestions and dynamically ask the user via `ask_question` (using `is_multi_select: true` where helpful):

1. **Goals & Trade-offs (tailored to scan findings):**
   - Storage target (e.g., currently `87 GB / 105 GB` used → aim for `< 80 GB`) and whether battery life matters right now vs. maximum smoothness (e.g., enabling 90/120 Hz if currently locked at 60 Hz).
2. **Your Core "Unrestricted & Compiled" Apps (typically 5–10 apps):**
   - List the top user apps currently installed/running on the device and ask which **5–10 apps** the user wants to devote unrestricted resources to (keep `active`, `deviceidle whitelist`ed, and `-m speed` AOT compiled—e.g., Camera, messaging, browsers, music, Instagram, AI assistants, UPI/payment apps, daily utility apps), noting that full `-m speed` trades a little free storage for faster launches and scrolling.
   - Explain that all *other* non-essential 3rd-party apps (excluding active widget providers and essential system/IME/dialer apps) can be background-restricted so they don't camp in RAM when closed.
3. **How Extreme Visual & Feature Optimizations Should Go:**
   - **Animations & UI:** Ask the user to choose between balanced (`0.5x`) vs. extreme (`0.25x`), and explicitly warn that `0.0x`, `accessibility_reduce_transparency=1`, or disabling blurs can break OEM home-screen folders/widgets (e.g., solid black folders on One UI).
   - **Widgets, Wallpaper & Ecosystem Features:** Dynamically list active home-screen widgets found in `dumpsys appwidget`, live wallpaper services, voice assistants ("Hey Google"), Quick Share, Digital Wellbeing, and OEM telemetry/monitoring services (`diagmonagent`, `privacydashboard`, `networkdiagnostic`, `scs`, `spp.push`, etc.) so the user chooses what to keep vs. disable.
   - **Secondary Profiles (if detected in `pm list users` / `dumpsys meminfo`):** Point out exact RAM used by Secure Folder / Work Profile (`user 150`, etc.) and ask how they want to handle it.
4. **Dynamic Storage & Bloat Suggestions + Exact Approval Table (Required before destructive edits):**
   - Surface the biggest scan-specific space wins (e.g., disabled apps still holding GBs of APK+data, oldest Camera `.mp4` years to back up to Mac, Call Recordings, WhatsApp `Animated Gifs` / older `Databases`, leftover APKs, bloated app data, exact-hash duplicates).
   - Before deleting files, uninstalling apps, or clearing app data, **present a Markdown table** showing the exact items, sizes, actions, and an explicit list of kept items, and wait for the user's approval or keep-list adjustments.

## Phase 4: Execute Storage Cleanup & Debloat

1. **Verified Media Offload (never delete before verifying):**
   - Pull approved media to a workspace backup folder (e.g., `~/PhoneBackup/...`).
   - Verify exact file count and byte size (`stat -c '%s|%n'` on phone vs `os.path.getsize` on host) for every file before deleting from the phone.
   - Trigger MediaStore rescan (`content call --uri content://media --method scan_volume --arg external_primary`) afterward.
2. **Exact-Hash Deduplication:**
   - Never delete `* (1)*` / `*(2)*` files by filename alone—compute `md5sum` first and only delete byte-identical duplicates.
3. **Caches, Leftover APKs & WhatsApp:**
   - Run `pm trim-caches 999999999999` and `pm clear` only on approved bloated apps.
   - When trimming WhatsApp `Databases/`, always keep the latest `msgstore.db.crypt*`. When clearing media subfolders like `Animated Gifs`, restore `.nomedia` files afterward.
4. **Reversible Debloat (Deterministic Baseline + Dynamic Findings):**
   - Always disable all approved Tier 1 packages from [bloat-catalog.md](./references/bloat-catalog.md) that matched in `audit_bloat.sh`, plus any approved Tier 2 or OEM-specific packages found during the live scan.
   - Prefer `pm disable-user --user 0 <pkg>` (reversible via `pm enable <pkg>`) over `pm uninstall --user 0`. Only uninstall user-installed apps the user approved.

## Phase 5: Lightweight Performance & RAM Tuning

Apply optimizations with these strict guardrails:

1. **Animation & UI Guardrails:**
   - Set `window_animation_scale`, `transition_animation_scale`, and `animator_duration_scale` to `0.25` (or `0.5`).
   - **Avoid** `0.0` animation scales, `accessibility_reduce_transparency=1`, or `disable_window_blurs=1` on One UI / OEM launchers unless tested—they commonly render home-screen folders solid black or break widget animations.
2. **Refresh Rate & App Freezer:**
   - Enable adaptive high refresh rate if battery is not the priority (verify active `fps` in `dumpsys display`).
   - Set `settings put global cached_apps_freezer enabled`.
3. **Priority vs. Non-Priority Apps:**
   - For user-prioritized apps: `cmd appops set <pkg> RUN_ANY_IN_BACKGROUND allow`, `am set-standby-bucket <pkg> active`, `cmd deviceidle whitelist +<pkg>`, and `cmd package compile -m speed <pkg>` (use `-m speed-profile` if storage is tight).
   - For non-priority 3rd-party apps (**excluding** active widget providers from `dumpsys appwidget`, active IMEs, dialer/SMS, and user-kept apps): `cmd appops set <pkg> RUN_ANY_IN_BACKGROUND ignore`, `am set-standby-bucket <pkg> restricted`, and `am force-stop <pkg>`.
4. **Secondary Profiles (Secure Folder / Work Profile):**
   - Remember `adb shell` receives `SecurityException` on `user != 0`. Never attempt to bypass this; instead report any `(user N)` processes from `dumpsys meminfo` and guide the user to disable/restrict bloat apps inside that profile's own **Settings → Apps** UI (or uninstall the profile if unused).

## Phase 6: Verify & Save Log

1. Run a final check of `df -h /data`, `free -m`, `dumpsys meminfo`, and `dumpsys display` to verify all changes.
2. Recommend a single reboot to flush stale swap/cached processes and offer to run a post-reboot verification check.
3. Let the user know they can reverse disabled packages, UI tweaks, and background restrictions anytime with [restore_defaults.sh](./scripts/restore_defaults.sh) (`--dry-run --all` / `--all`).
4. If the user asks (or for ongoing maintenance), save a concise `.md` log of device specs, preferences, disabled/restricted packages, backup paths, and revert commands.
