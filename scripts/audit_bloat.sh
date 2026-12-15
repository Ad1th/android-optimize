#!/usr/bin/env bash
set -euo pipefail

SERIAL="${1:-}"
ADB_CMD=(adb)
if [[ -n "$SERIAL" ]]; then
  ADB_CMD=(adb -s "$SERIAL")
fi

TIER1=(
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
)

TIER2=(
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

ENABLED_SYS=$("${ADB_CMD[@]}" shell pm list packages --user 0 -e | sed 's/^package://' | tr -d '\r')

echo "=== TIER 1 (Deterministic Baseline Matches Currently Enabled) ==="
for p in "${TIER1[@]}"; do
  if printf '%s\n' "$ENABLED_SYS" | grep -Fxq "$p"; then
    echo "$p"
  fi
done

echo ""
echo "=== TIER 2 (Optional OEM Extras Currently Enabled) ==="
for p in "${TIER2[@]}"; do
  if printf '%s\n' "$ENABLED_SYS" | grep -Fxq "$p"; then
    echo "$p"
  fi
done

echo ""
echo "=== EXTRA CANDIDATES (Dynamic Pattern Scan on System Packages) ==="
"${ADB_CMD[@]}" shell pm list packages --user 0 -e -s | sed 's/^package://' | tr -d '\r' | \
  grep -iE 'analytics|telemetry|diag|feedback|adservices|partner|facebook|glance|aura|ironsource|oobe|discover|appcloud|msa|joyose|crashbox|heytap|nearme' | \
  sort -u || true
