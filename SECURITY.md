# Security

Use this project only on a device you own or are authorized to inspect and modify. Agree on inspection categories with the owner. Installed apps, filenames, diagnostics, logs, and snapshots can reveal private information.

Treat the device, ADB output, package names, and filenames as untrusted. Never insert device-provided values into host shell command text. Use validated arguments and safe path handling. Unknown results do not establish safety.

The scripts protect the always-on VPN app, the active VPN owner, device admins, notification listeners, accessibility services, keyboards, widgets, default role holders, and catalog-protected packages. When a VPN is active and its owner cannot be determined, they skip packages that declare a VPN service. The agent must ask the owner to identify banking, OTP, authenticator, alarm, password manager, and companion apps, and other dependencies. Protect those apps too. See [ADB commands](references/adb-commands.md).

Scripted mutations require a verified single-user personal device with current user 0. Managed devices, additional users, profiles, and ambiguous scope are outside mutation support. Protect snapshots and logs from other users and cloud synchronization. Use private directories and files, agree on retention with the owner, and delete records only when authorized. The snapshot checksum detects accidental corruption, not tampering.

Snapshots contain configuration, not app data or media. They cannot recover deleted files, cleared app data, removed profiles, runtime state, or prior compilation state. Manual refresh-rate and compilation changes are outside snapshot recovery.

If a transfer or operation is interrupted, stop. Preserve the backup, snapshot, and journal. Verify the device and inspect the restore preview before further action; report conflicts instead of guessing. Apply the same debugging cleanup as a completed session. Ask the owner to turn off USB and wireless debugging. Revoking USB authorizations affects all trusted hosts, so obtain separate approval; remove wireless pairings with approval.

No verified private vulnerability reporting channel is documented for this repository. Avoid posting sensitive device data or exploit details publicly while arranging a private channel with the maintainer.
