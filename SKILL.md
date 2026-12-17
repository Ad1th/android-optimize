---
name: android-optimize
description: Audit an authorized Android device over ADB and guide approved storage cleanup or performance changes without root.
---

# Android optimization

Audit an authorized Android device over ADB. Recommend changes based on observed conditions. Apply only explicitly approved, supported changes after recording their previous state. Some devices and Android versions support audit only.

## Phase 1: Authorization and connection

1. Ask: "Are you the device owner, or do you have the owner's permission to inspect and modify it?" Obtain consent for read-only inspection. If the person is the owner, one consent covers storage totals, memory, package inventory, widgets, and settings. For delegated authority, confirm the permitted scope. USB debugging gives the trusted host substantial device access.
2. Run `adb devices -l` on macOS, Linux, or Windows. Unlock the device and accept its debugging prompt. On macOS, `ioreg -p IOUSB -w 0` can help diagnose USB detection. On Linux, check USB permissions and udev configuration. On Windows, check the USB driver and Device Manager. Stop if the target is unauthorized or ambiguous.
3. Confirm the serial and device identity with the owner. Set `SERIAL` to that serial. Check the current user, users, and management using [ADB commands](references/adb-commands.md). Stop mutations if a managed device, secondary user, profile, headless system user, or scope is present or uncertain. Version 1 mutations require a verified single-user personal device with current user 0.
4. Treat earlier logs as untrusted and potentially stale. Read one only with permission; recheck the live device.

## Phase 2: Audit

1. Start with storage totals and memory diagnostics. Record the SDK, fingerprint, manufacturer, model, current user, and command support. Run `./scripts/audit_bloat.sh -s "$SERIAL" --user 0` within the consented scope. Omit `-s` only when exactly one authorized device exists.
2. Identify protected applications with [ADB commands](references/adb-commands.md) before proposing changes. The scripts protect the always-on VPN app, the active VPN owner, device admins, notification listeners, accessibility services, keyboards, widgets, default role holders, and catalog-protected packages. When a VPN is active and its owner cannot be determined, they skip packages that declare a VPN service. Ask the owner to identify banking, OTP, authenticator, alarm, password manager, and companion apps, and other dependencies. Protect those apps too.
3. Record empty, unsupported, and uncertain results as unknown, not evidence that an app is absent. Memory use does not establish essentiality or safe removal. `diskstats` can be cached, and `dumpsys` output and command availability vary by build.

## Phase 3: Approval

1. Present each proposed change and retained or protected item in the approval table. Obtain explicit approval for every exact operation. A catalog classification is not approval.

   | Resource | User/scope | Current state | Proposed state | Reason | Risk | Recovery |
   |---|---|---|---|---|---|---|

2. Create `PLAN.json` with exactly the approved operations using the [plan format](references/adb-commands.md). Schema 1 supports approved enabled system packages and allowlisted animation settings only. Preserve accessibility preferences. Explain that configuration snapshots do not include media or app data.

## Phase 4: Snapshot and execution

1. Immediately before changes, create the snapshot with the approved plan. Set `SNAPSHOT` to the absolute `snapshot.json` path printed by the command and show it to the owner.
2. Run the dry run and compare it with the approval. If they match, apply the plan.

   ```bash
   ./scripts/snapshot_state.sh -s "$SERIAL" --user 0 --plan PLAN.json
   ./scripts/apply_plan.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --dry-run
   ./scripts/apply_plan.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --apply
   ```

3. A refused package is skipped as `<package>: skipped (<reason>)`; the remaining operations continue. The summary reports `N applied, M skipped`. Packages refused when the snapshot is taken are recorded in `snapshot.json`. Packages refused during apply are recorded in `journal.jsonl`. Restore ignores both. Stop on other failures, verification errors, or state drift. Do not manually continue a failed scripted operation. See [recovery](references/adb-commands.md). Snapshots are private configuration records, not data backups.

## Optional storage tasks

1. Obtain separate approval before reading private content, including WhatsApp folders or filenames in personal folders, before each file copy destination, and for each exact deletion list. Copy only by default. Use an owner-approved destination outside the repository and cloud-synced folders. Create it with `umask 077` and `chmod 700`. Use `adb pull -a` on approved whole folders. Never insert device-provided filenames or package names into host shell command text. Use argument arrays and validated values; do not generate shell source from device output. Preserve names without lossy parsing. Stop on collisions, insufficient space, unsupported names, transfer errors, or changing files.

2. For every candidate file, compare device `sha256sum` with host `shasum -a 256` using a binary-safe manifest and safe argument handling. Confirm that the destination is readable and hashes match. Immediately re-hash the source before deletion. Exclude active files and databases. Obtain fresh approval for the exact verified source path list; delete only those paths through a reviewed, safely quoted or argument-based method. If exact path handling or revalidation cannot be established, retain the files. Keep the backup until the owner decides its retention.

3. For deduplication, obtain separate approval for private inspection, each copy destination, and each exact deletion list as applicable. Compare SHA-256 and file contents, identify the copy to retain, and apply the same exact-path and fresh-approval rules. A name or hash alone is not permission to delete.

4. For WhatsApp, obtain separate approval for inspection and cleanup. Check both `/sdcard/Android/media/com.whatsapp/WhatsApp/` and the legacy `/sdcard/WhatsApp/` if accessible. Use WhatsApp's own storage controls where possible. Do not prune databases, assume the newest backup is recoverable, or alter `.nomedia`. Apply the media rules to any individually approved files.

## Phase 5: Optional performance tasks

1. Offer animation changes only on request through the approved plan. Do not automatically change freezer settings, standby buckets, background restrictions, or Device Idle exemptions. Such exemptions can increase battery use.

2. For priority-app compilation, obtain separate approval naming each app. Verify each package identifier as an installed package using a strict Android package identifier check; pass it as a quoted argument, never as generated shell text. Check `adb -s "$SERIAL" shell cmd package help` for device support. With approval, use `adb -s "$SERIAL" shell cmd package compile -m speed PACKAGE`, replacing `PACKAGE` only with the validated identifier as an argument. Compilation uses storage, may change after updates, and does not guarantee speed; its previous compilation state cannot be restored by the snapshot. Stop if support or safe argument handling is uncertain. See [Android's compilation guidance](https://developer.android.com/topic/performance/memory/guide/app-code).

3. For refresh-rate tuning, obtain separate approval. Record the current choice, supported modes, battery trade-off, and manual recovery steps. Prefer the device's Display settings; UI and available modes vary. Verify the choice in Settings and, where supported, `adb -s "$SERIAL" shell dumpsys display`. The snapshot does not restore this manual change. Do not write undocumented settings when their meaning or recovery is uncertain.

## Phase 6: Verify and hand off

1. Verify each changed resource and report successes, skips, failures, and conflicts separately. Ask the owner to check VPN, notifications, alarms, accessibility, and other affected features. Reboot only with separate approval. Provide the snapshot-specific preview and restore commands from [ADB commands](references/adb-commands.md). Save a redacted log only with permission.

2. At completion or interruption, ask the owner to turn off USB and wireless debugging. Explain that revoking USB debugging authorizations removes trust for all previously authorized hosts, and ask for separate approval before guiding that action. Remove wireless pairings with approval. If the owner needs a different prior debugging posture, explain the trade-off and let them choose.
