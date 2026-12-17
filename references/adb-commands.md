# ADB command reference

Use an owner-confirmed serial in `SERIAL`. Commands and output vary by Android release and OEM. A failed, empty, or inaccessible query is unknown, not proof that a protected app is absent. One consent from the device owner covers read-only inspection of storage totals, memory, package inventory, widgets, and settings. Obtain separate approval before reading private content, including filenames in personal folders.

## Connection and identity

```bash
adb devices -l
adb -s "$SERIAL" shell getprop ro.product.model
adb -s "$SERIAL" shell getprop ro.product.manufacturer
adb -s "$SERIAL" shell getprop ro.build.version.sdk
adb -s "$SERIAL" shell getprop ro.build.fingerprint
```

## Users and management

```bash
adb -s "$SERIAL" shell am get-current-user
adb -s "$SERIAL" shell pm list users
adb -s "$SERIAL" shell dumpsys device_policy
```

Inspect device owners, profile owners, and active administrators in `device_policy`. Stop mutations when management, user scope, or profiles are ambiguous.

## Package inventory

```bash
adb -s "$SERIAL" shell pm list packages --user 0 -e -s
adb -s "$SERIAL" shell pm list packages --user 0 -e -3
adb -s "$SERIAL" shell pm list packages --user 0 -d
./scripts/audit_bloat.sh -s "$SERIAL" --user 0
```

## Protected roles and services

```bash
adb -s "$SERIAL" shell settings --user 0 get secure always_on_vpn_app
adb -s "$SERIAL" shell dumpsys connectivity
adb -s "$SERIAL" shell dumpsys device_policy
adb -s "$SERIAL" shell settings --user 0 get secure enabled_notification_listeners
adb -s "$SERIAL" shell settings --user 0 get secure enabled_accessibility_services
adb -s "$SERIAL" shell settings --user 0 get secure default_input_method
adb -s "$SERIAL" shell cmd role help
adb -s "$SERIAL" shell cmd role get-role-holders --user 0 android.app.role.SMS
adb -s "$SERIAL" shell cmd role get-role-holders --user 0 android.app.role.DIALER
adb -s "$SERIAL" shell cmd role get-role-holders --user 0 android.app.role.BROWSER
adb -s "$SERIAL" shell cmd role get-role-holders --user 0 android.app.role.HOME
adb -s "$SERIAL" shell cmd role get-role-holders --user 0 android.app.role.ASSISTANT
adb -s "$SERIAL" shell dumpsys alarm
adb -s "$SERIAL" shell dumpsys companiondevice
adb -s "$SERIAL" shell dumpsys appwidget
adb -s "$SERIAL" shell pm list packages --user 0 -3
```

Inspect VPN connectivity, active alarms, companion associations, and widget providers. The scripts protect the always-on VPN app, the active VPN owner, device admins, notification listeners, accessibility services, keyboards, widgets, default role holders, and catalog-protected packages. When a VPN is active and its owner cannot be determined, they skip packages that declare a VPN service. Ask the owner to identify banking, OTP, authenticator, alarm, password manager, and companion apps, and other dependencies. Protect those apps and anything uncertain. Service names and role availability vary. Alarms may not currently be scheduled and companion output may be inaccessible.

## Storage and memory

```bash
adb -s "$SERIAL" shell df -h /data
adb -s "$SERIAL" shell free -m
adb -s "$SERIAL" shell dumpsys diskstats
adb -s "$SERIAL" shell dumpsys meminfo
adb -s "$SERIAL" shell cat /proc/pressure/memory
```

`diskstats` may contain cached values. `/proc/pressure/memory` may be unavailable. Output formats vary.

## Settings and scope

| Namespace | Examples | Scope |
|---|---|---|
| `global` | animation scales | Device-wide |
| `secure` | VPN, listeners, accessibility, default input method | Per user |
| `system` | User-facing settings | Per user; OEM behavior varies |

Explicitly select the user for per-user queries. Freezer support and standby behavior depend on Android version and device capabilities. Schema 1 permits only allowlisted animation settings and approved package enabled states. `am force-stop` defaults to all users on AOSP; AppOps and standby commands can default to the current user, while Device Idle allowlisting is device-wide. Do not assume these scopes match the package inventory.

## Plan, snapshot, apply, and restore

After approval, create `PLAN.json` with schema 1, the SHA-256 of the serial as `serial_sha256`, `user: 0`, and an `operations` array. Each package operation has `kind: "package"`, `package`, and `target: "disabled-user"`. Each animation operation has `kind: "setting"`, `namespace: "global"`, an allowlisted `key`, and its string `target`. Reject duplicate resources, unknown fields, and unapproved operations.

```bash
./scripts/snapshot_state.sh -s "$SERIAL" --user 0 --plan PLAN.json
./scripts/apply_plan.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --dry-run
./scripts/apply_plan.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --apply
./scripts/restore_defaults.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --dry-run
./scripts/restore_defaults.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --apply
```

Use the absolute `snapshot.json` path printed by snapshot creation. The default state root is `${XDG_STATE_HOME:-$HOME/.local/state}/android-optimize/snapshots/<sha256-of-serial>/user-0/<UTC-timestamp>-<random-id>/`. The directory contains `snapshot.json`, `snapshot.sha256`, and `journal.jsonl`. The checksum detects accidental corruption, not malicious modification. Preview is the default; `--apply` and `--dry-run` are mutually exclusive. Legacy broad restore flags are unsupported. A refused package is reported as `<package>: skipped (<reason>)` and the remaining operations continue. The summary reports `N applied, M skipped`. Packages refused when the snapshot is taken are recorded in `snapshot.json`. Packages refused during apply are recorded in `journal.jsonl`. Restore ignores both. On interruption, stop and inspect the journal and restore preview; do not guess or overwrite conflicting changes.

## Destructive and unsupported operations

Configuration snapshots do not recover app data, deleted files, removed profiles, runtime state, or prior compilation state. Do not use automatic force-stop, app clearing, bulk cache eviction, profile removal, or uninstall as cleanup. Manual storage, compilation, and refresh-rate procedures require their own approvals and safeguards in [the skill](../SKILL.md).
