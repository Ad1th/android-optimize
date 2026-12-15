#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: restore_defaults.sh [-s SERIAL] [--dry-run] [--all | --packages | --all-disabled-system | --ui | --unrestrict]

Reverses optimizations applied via android-optimize over ADB.

Options:
  -s SERIAL               Target a specific ADB device serial
  --dry-run               Print commands without modifying the device
  --all                   Restore catalog packages, UI/freezer settings, and app background limits
  --packages              Re-enable Tier 1 & Tier 2 catalog packages that are currently disabled
  --all-disabled-system   Re-enable ALL disabled-user system packages on user 0
  --ui                    Restore 1.0x animations, transparency/blur defaults, and cached_apps_freezer
  --unrestrict            Restore RUN_ANY_IN_BACKGROUND allow + active bucket on enabled 3rd-party apps
  -h, --help              Show this help message
EOF
}

SERIAL=""
DRY_RUN=0
DO_PACKAGES=0
DO_ALL_DISABLED_SYS=0
DO_UI=0
DO_UNRESTRICT=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    -s)
      SERIAL="${2:-}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --all)
      DO_PACKAGES=1
      DO_UI=1
      DO_UNRESTRICT=1
      shift
      ;;
    --packages)
      DO_PACKAGES=1
      shift
      ;;
    --all-disabled-system)
      DO_ALL_DISABLED_SYS=1
      shift
      ;;
    --ui)
      DO_UI=1
      shift
      ;;
    --unrestrict)
      DO_UNRESTRICT=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ $DO_PACKAGES -eq 0 && $DO_ALL_DISABLED_SYS -eq 0 && $DO_UI -eq 0 && $DO_UNRESTRICT -eq 0 ]]; then
  usage
  exit 1
fi

ADB_CMD=(adb)
if [[ -n "$SERIAL" ]]; then
  ADB_CMD=(adb -s "$SERIAL")
fi

run_adb() {
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] ${ADB_CMD[*]} shell $*"
  else
    "${ADB_CMD[@]}" shell "$@"
  fi
}

CATALOG_PACKAGES=(
  com.facebook.appmanager
  com.facebook.system
  com.facebook.services
  com.google.mainline.telemetry
  com.google.android.adservices.api
  com.android.providers.partnerbookmarks
  com.samsung.discover
  com.samsung.discover.sep
  com.mygalaxy.service
  com.sec.android.diagmonagent
  com.samsung.android.dqagent
  com.samsung.android.rubin.app
  com.samsung.android.da.daagent
  com.samsung.android.knox.analytics.uploader
  com.samsung.attribution
  com.sec.android.app.chromecustomizations
  com.samsung.android.privacydashboard
  com.samsung.android.networkdiagnostic
  com.samsung.drmboost
  com.samsung.ipservice
  com.samsung.android.scpm
  com.sec.spp.push
  com.samsung.android.game.gamehome
  com.samsung.android.game.gametools
  com.samsung.android.game.gos
  com.sec.android.app.kidshome
  com.samsung.android.kidsinstaller
  com.samsung.android.aremojieditor
  com.sec.android.mimage.avatarstickers
  com.samsung.android.stickercenter
  com.samsung.android.arzone
  com.samsung.android.dynamiclock
  com.samsung.storyservice
  com.sec.android.daemonapp
  com.samsung.android.scs
  com.google.android.as
  com.samsung.android.app.routines
  com.samsung.android.scloud
  com.samsung.android.mdecservice
  com.samsung.android.smartmirroring
  com.sec.android.app.shealth
)

if [[ $DO_ALL_DISABLED_SYS -eq 1 ]]; then
  echo "=== Re-enabling ALL disabled system packages on user 0 ==="
  DISABLED_SYS=$("${ADB_CMD[@]}" shell pm list packages --user 0 -d -s | sed 's/^package://' | tr -d '\r')
  for p in $DISABLED_SYS; do
    run_adb "pm enable $p"
  done
elif [[ $DO_PACKAGES -eq 1 ]]; then
  echo "=== Re-enabling disabled catalog packages on user 0 ==="
  DISABLED_ALL=$("${ADB_CMD[@]}" shell pm list packages --user 0 -d | sed 's/^package://' | tr -d '\r')
  for p in "${CATALOG_PACKAGES[@]}"; do
    if printf '%s\n' "$DISABLED_ALL" | grep -Fxq "$p"; then
      run_adb "pm enable $p"
    fi
  done
fi

if [[ $DO_UI -eq 1 ]]; then
  echo "=== Restoring default UI, animation, and freezer settings ==="
  run_adb "settings put global window_animation_scale 1.0 && settings put global transition_animation_scale 1.0 && settings put global animator_duration_scale 1.0 && settings put global accessibility_reduce_transparency 0 && settings delete global disable_window_blurs >/dev/null 2>&1 || true && settings put global cached_apps_freezer device_default"
fi

if [[ $DO_UNRESTRICT -eq 1 ]]; then
  echo "=== Restoring default background permissions for enabled 3rd-party apps ==="
  ENABLED_3P=$("${ADB_CMD[@]}" shell pm list packages --user 0 -e -3 | sed 's/^package://' | tr -d '\r')
  for p in $ENABLED_3P; do
    run_adb "cmd appops set $p RUN_ANY_IN_BACKGROUND allow && am set-standby-bucket $p active"
  done
fi

echo "Done."
