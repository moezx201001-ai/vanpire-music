#!/usr/bin/env bash
# Smoke test: install the signed release APK, launch it, prove the process survives, then drive the
# UI to the screens we want evidence for.
set -u
PKG=com.vanpire.music
APK=$(ls apk/*.apk androidApp/build/outputs/apk/foss/release/*.apk androidApp/build/outputs/apk/*/release/*.apk 2>/dev/null | head -1)
if [ -z "$APK" ]; then
  echo "SMOKE FAIL: no APK found"
  ls -la apk 2>/dev/null || true
  exit 1
fi
# Updater proof, once per build: install the previous published release, let it check for a newer
# one, and record what it says. A build that cannot see its own update is a promise broken.
echo "--- updater proof ---"
# Installs the newest release that is NOT the one this run will publish, so the installed version is
# older than a published release and the check has something to offer. Best effort: it prints a loud
# verdict but does not fail the job, because the release must not hinge on this probe.
# Anonymous API calls from a shared runner get rate limited, which looked exactly like "no previous
# release" and made the probe useless. Use the job token when it is there.
RELEASES_API="https://api.github.com/repos/moezx201001-ai/vanpire-music/releases?per_page=5"
if [ -n "${GH_TOKEN:-}" ]; then
  RELEASES_JSON=$(curl -sf -H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github+json" "$RELEASES_API" || true)
else
  RELEASES_JSON=$(curl -sf -H "Accept: application/vnd.github+json" "$RELEASES_API" || true)
fi
PREV=$(printf '%s' "$RELEASES_JSON" \
  | python3 -c 'import sys,json
try: r=json.load(sys.stdin)
except Exception: r=[]
print(r[1]["assets"][0]["browser_download_url"] if len(r)>1 and r[1].get("assets") else "")' 2>/dev/null || true)
UPDATER_VERDICT="UPDATER PROOF: FAIL (not run)"
: > update-check-log.txt
if [ -n "$PREV" ]; then
  echo "previous release: $PREV"
  adb uninstall "$PKG" >/dev/null 2>&1 || true
  if curl -sfL "$PREV" -o prev.apk && adb install -t prev.apk; then
    adb logcat -c || true
    # The check does not run until first-run setup is done, so the probe walks through it first.
    python3 scripts/ci-updater-probe.py 2>&1 | tail -12 || true
    adb logcat -d | grep -E "AppUpdate" | tail -20 > update-check-log.txt || true
    echo "--- update check log ---"; cat update-check-log.txt || true
    UPDATER_VERDICT=$(python3 scripts/ci-updater-verdict.py update-check-log.txt 2>/dev/null || echo "UPDATER PROOF: FAIL (verdict script errored)")
    adb shell am force-stop "$PKG" || true
  else
    UPDATER_VERDICT="UPDATER PROOF: FAIL (could not install the previous release)"
  fi
else
  UPDATER_VERDICT="UPDATER PROOF: FAIL (no previous release found; release list bytes=${#RELEASES_JSON})"
fi
echo "$UPDATER_VERDICT"
echo "$UPDATER_VERDICT" >> update-check-log.txt

echo "installing $APK"
adb install -r -t "$APK" || { echo "INSTALL FAILED"; exit 1; }
adb logcat -c || true
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1
sleep 30
adb logcat -d > smoke-logcat.txt 2>/dev/null || true
PID=$(adb shell pidof "$PKG" | tr -d '\r')
if [ -z "$PID" ]; then
  echo "SMOKE FAIL: process $PKG is not running after launch"
  tail -200 smoke-logcat.txt || true
  exit 1
fi
echo "process alive: $PID"
adb exec-out screencap -p > smoke-launch.png || true
adb shell dumpsys activity activities | grep -i "mResumedActivity" | head -3 || true
if grep -q "FATAL EXCEPTION" smoke-logcat.txt; then
  echo "SMOKE FAIL: FATAL EXCEPTION in logcat"
  grep -A 40 "FATAL EXCEPTION" smoke-logcat.txt | head -80
  exit 1
fi
echo "SMOKE PASS: launched"

if command -v python3 >/dev/null 2>&1; then
  # Fast screenshot pass first: home, library, playlist, both themes. The heavy driver that drags the
  # glass sliders and measures frames runs only when that pass finished quickly.
  START=$(date +%s)
  # A capture that could not take its shot is a failure, not a pass: the evidence is the point.
  python3 scripts/ci-shots.py || { echo "SMOKE FAIL: the screenshot pass did not complete"; exit 1; }
  ELAPSED=$(( $(date +%s) - START ))
  echo "shot pass took ${ELAPSED}s"
  # The heavy driver (hundreds of uiautomator dumps on a software-rendered emulator) ran past the job
  # timeout every time it was reached, so the evidence pass above is the only one that runs now.
  adb logcat -d > smoke-logcat-after.txt 2>/dev/null || true
  if grep -q "FATAL EXCEPTION" smoke-logcat-after.txt; then
    echo "SMOKE FAIL: FATAL EXCEPTION while driving the UI"
    grep -A 40 "FATAL EXCEPTION" smoke-logcat-after.txt | head -80
    exit 1
  fi
fi
echo "SMOKE DONE"
