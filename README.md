# android-optimize

An interactive ADB-based skill and toolkit for auditing, cleaning storage, deterministically debloating, and tuning RAM and UI responsiveness on Android devices—with **zero root required** and a built-in **one-command undo script**.

## Real-World Benchmark (4 GB RAM Android 16 / One UI Device)

| Metric | Before | After |
| :--- | :--- | :--- |
| **Storage used (`/data`)** | `92 GB / 105 GB` (`13 GB` free, `88%`) | **`78 GB / 105 GB` (`28 GB` free, `74%`)** |
| **Free RAM (`free -m`)** | `71 MB` free | **`362 MB` free** |
| **Swap used (`free -m`)** | `2,410 MB` used | **`1,527 MB` used (`-883 MB`)** |
| **Telemetry & OEM bloat** | 40+ background stubs/services active | **Disabled reversibly via `pm disable-user`** |

*(Includes full `-m speed` ahead-of-time compilation on 12 daily priority apps while keeping Camera, WhatsApp, browsers, music, widgets, live wallpaper, and voice assistant intact.)*

## Features

- **Read-only diagnostic scan:** Audits storage (`df`, `dumpsys diskstats`, media folders, duplicate downloads), memory (`free`, `dumpsys meminfo`), secondary profiles (such as Samsung Secure Folder or Work profiles), active home-screen widgets (`dumpsys appwidget`), and display refresh rate modes.
- **Scan-driven preference prompts:** Tailors questions to the device's live state—including picking 5–10 priority apps to keep unrestricted and AOT-compiled (`-m speed`), choosing animation speed (`0.5x` vs `0.25x`) without breaking OEM folder/widget rendering, and confirming an exact approval table before any changes.
- **Deterministic + dynamic debloating:** Combines a proven Tier 1/Tier 2 package catalog with a live pattern scan (`scripts/audit_bloat.sh`) using reversible `pm disable-user --user 0` commands.
- **Verified storage cleanup:** Byte-for-byte backup verification before deleting offloaded media, `md5sum`-verified download deduplication, cache trimming, and WhatsApp cleanup.
- **RAM & speed tuning:** Protects priority apps and active widget providers, restricts idle background hogs, enables `cached_apps_freezer`, and configures adaptive high refresh rates.
- **One-command undo (`scripts/restore_defaults.sh`):** Reverses disabled packages, animation/freezer settings, and background app restrictions anytime (supports `--dry-run` and selective flags).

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
    ├── audit_bloat.sh
    └── restore_defaults.sh
```

## Prerequisites

- `adb` (`android-platform-tools`) installed on your host machine
- **Developer options → USB debugging** enabled and authorized on the target Android phone

## Quick Start

### Standalone CLI

```bash
git clone https://github.com/Ad1th/android-optimize.git
cd android-optimize

# 1. Scan enabled Tier 1 / Tier 2 bloat and extra telemetry patterns (read-only)
./scripts/audit_bloat.sh

# 2. Undo everything if needed (preview first with --dry-run)
./scripts/restore_defaults.sh --dry-run --all
./scripts/restore_defaults.sh --all
```

### Install as a Skill

```bash
npx skills add Ad1th/android-optimize
```

Or clone manually into your skills directory:

```bash
git clone https://github.com/Ad1th/android-optimize.git ~/.agents/skills/android-optimize
```
