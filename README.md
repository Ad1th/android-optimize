# android-optimize

An interactive ADB-based skill for auditing, cleaning storage, deterministically debloating, and tuning RAM and UI responsiveness on Android devices.

## Features

- **Read-only diagnostic scan:** Audits storage (`df`, `dumpsys diskstats`, media folders, duplicate downloads), memory (`free`, `dumpsys meminfo`), secondary profiles (such as Samsung Secure Folder or Work profiles), active home-screen widgets (`dumpsys appwidget`), and display refresh rate modes.
- **Scan-driven preference prompts:** Tailors questions to the device's live state—including picking 5–10 priority apps to keep unrestricted and AOT-compiled (`-m speed`), choosing animation speed (`0.5x` vs `0.25x`) without breaking OEM folder/widget rendering, and confirming an exact approval table before any changes.
- **Deterministic + dynamic debloating:** Combines a proven Tier 1/Tier 2 package catalog with a live pattern scan (`scripts/audit_bloat.sh`) using reversible `pm disable-user --user 0` commands.
- **Verified storage cleanup:** Byte-for-byte backup verification before deleting offloaded media, `md5sum`-verified download deduplication, cache trimming, and WhatsApp cleanup.
- **RAM & speed tuning:** Protects priority apps and active widget providers, restricts idle background hogs, enables `cached_apps_freezer`, and configures adaptive high refresh rates.

## Structure

```text
android-optimize/
├── SKILL.md
├── README.md
├── LICENSE
├── .gitignore
├── references/
│   ├── adb-commands.md
│   └── bloat-catalog.md
└── scripts/
    └── audit_bloat.sh
```

## Prerequisites

- `adb` (`android-platform-tools`) installed on your host machine
- **Developer options → USB debugging** enabled and authorized on the target Android phone

## Installation

Clone into your global or workspace skills directory:

```bash
git clone https://github.com/Ad1th/android-optimize.git ~/.agents/skills/android-optimize
```

Or run the bloat audit script directly against a connected device:

```bash
./scripts/audit_bloat.sh [DEVICE_SERIAL]
```
