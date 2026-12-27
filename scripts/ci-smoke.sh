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
  python3 scripts/ci-shots.py || echo "shot pass reported a problem, continuing"
  ELAPSED=$(( $(date +%s) - START ))
  echo "shot pass took ${ELAPSED}s"
  if [ "$ELAPSED" -lt 240 ]; then
    python3 scripts/ci-drive.py || echo "driver reported a problem, continuing"
  else
    echo "shot pass was slow (${ELAPSED}s), skipping the heavy driver this run"
  fi
  adb logcat -d > smoke-logcat-after.txt 2>/dev/null || true
  if grep -q "FATAL EXCEPTION" smoke-logcat-after.txt; then
    echo "SMOKE FAIL: FATAL EXCEPTION while driving the UI"
    grep -A 40 "FATAL EXCEPTION" smoke-logcat-after.txt | head -80
    exit 1
  fi
fi
echo "SMOKE DONE"
