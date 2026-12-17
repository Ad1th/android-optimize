# android-optimize

An agent skill for auditing an authorized Android device over ADB and guiding approved configuration and storage changes without root.

> ADB can expose private information and modify device behavior. Configuration snapshots cannot recover deleted files, cleared application data, removed profiles or lost application runtime state. Only use this tool with the device owner's authorization.

One consent from the device owner covers read-only inspection of storage totals, memory, package inventory, widgets, and settings. Reading private content, including filenames in personal folders, requires separate approval. Scripted changes require an approved plan, a snapshot, and a preview. The owner can separately approve manual media offload, exact-hash deduplication, WhatsApp cleanup, app compilation, or refresh-rate changes. Read [SKILL.md](SKILL.md) for the safety rules.

Snapshot restoration can attempt to restore recorded configuration changed by that run, subject to device identity, state drift, and command support. It cannot recover deleted media, app data, profiles, app runtime state, or the previous compilation state. Manual refresh-rate and compilation changes are outside snapshot recovery. Keep independent backups.

## Requirements

Bash 3.2 or later, Python 3.9 or later, compatible Android Platform Tools (`adb`), and an authorized device. Mutation support is limited to verified single-user personal devices with current user 0. OEM and Android compatibility varies. Windows users need a compatible Bash and Python environment as well as a working ADB driver.

## Workflow

Review the skill and install a reviewed commit or release. Connect the device and confirm its serial using `adb devices -l`. After the owner consents to read-only inspection, run:

```bash
./scripts/audit_bloat.sh -s "$SERIAL" --user 0
```

After approval of the exact plan described in [ADB commands](references/adb-commands.md), capture its state and preview it. Set `SNAPSHOT` to the absolute path printed by the snapshot command.

```bash
./scripts/snapshot_state.sh -s "$SERIAL" --user 0 --plan PLAN.json
./scripts/apply_plan.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --dry-run
./scripts/apply_plan.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --apply
./scripts/restore_defaults.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --dry-run
./scripts/restore_defaults.sh -s "$SERIAL" --user 0 --from "$SNAPSHOT" --apply
```

A refused package is skipped as `<package>: skipped (<reason>)`; the run continues and reports `N applied, M skipped`. Packages refused when the snapshot is taken are recorded in `snapshot.json`. Packages refused during apply are recorded in `journal.jsonl`. Restore ignores both. Preview before each apply. The snapshot is stored under `${XDG_STATE_HOME:-$HOME/.local/state}/android-optimize/snapshots/<sha256-of-serial>/user-0/<UTC-timestamp>-<random-id>/`. It contains private device information. See [SECURITY.md](SECURITY.md) for handling and recovery limits.

The scripts protect the always-on VPN app, the active VPN owner, device admins, notification listeners, accessibility services, keyboards, widgets, default role holders, and catalog-protected packages. When a VPN is active and its owner cannot be determined, they skip packages that declare a VPN service. The agent must ask the owner to identify banking, OTP, authenticator, alarm, password manager, and companion apps, and other dependencies. Protect those apps too.

## Files

- [SKILL.md](SKILL.md): agent workflow.
- [ADB commands](references/adb-commands.md) and [package catalog](references/bloat-catalog.md): diagnostics and package review.
- `references/packages.txt`: shared package classifications.
- `scripts/`: audit, snapshot, apply, and restore commands.
- `tests/` and `.github/`: automated checks.
- [CHANGELOG.md](CHANGELOG.md): unreleased changes.

## Device coverage

| Model | Android version | Build | OEM skin | Audit | Snapshot | Apply | Restore | Known limitations |
|---|---|---|---|---|---|---|---|---|
| Unverified | Unverified | Unverified | Unverified | Unverified | Unverified | Unverified | Unverified | Physical device validation pending |

## Historical measurements

The following numbers were reported for one 4 GB RAM Android 16 One UI device. The run is unverified and uncontrolled; workload, reboot timing, and repeat trials are unknown. These figures do not establish expected results.

| Metric | Before | After |
|---|---|---|
| Storage used | 92 GB of 105 GB | 78 GB of 105 GB |
| Free RAM | 71 MB | 362 MB |
| Swap used | 2,410 MB | 1,527 MB |

## Measure changes

Use the same workload and comparable thermal and battery conditions. Record reboot status and time since reboot. With permission, run at least five comparable trials and report median startup time using `am start -W` for an approved app. Capture `dumpsys gfxinfo PACKAGE framestats` where supported and `/proc/pressure/memory` where readable. Record storage, swap, and available memory as secondary observations. Separate storage-cleanup gains from performance tuning. Do not force-stop apps for measurements. Validate package identifiers and pass them as arguments rather than constructing shell commands from device output.
