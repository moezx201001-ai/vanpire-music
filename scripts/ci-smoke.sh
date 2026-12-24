#!/usr/bin/env bash
# Smoke test: install the signed release APK, launch it, prove the process survives, capture a frame.
set -u
PKG=com.vanpire.music
APK=$(ls androidApp/build/outputs/apk/foss/release/*.apk 2>/dev/null | head -1)
if [ -z "$APK" ]; then
  APK=$(ls androidApp/build/outputs/apk/*/release/*.apk 2>/dev/null | head -1)
fi
if [ -z "$APK" ]; then
  echo "SMOKE FAIL: no release APK found"
  find androidApp/build/outputs -name '*.apk' || true
  exit 1
fi
echo "installing $APK"
adb install -r -t "$APK" || { echo "INSTALL FAILED"; exit 1; }
adb logcat -c || true
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1
sleep 30
PID=$(adb shell pidof "$PKG" | tr -d '\r')
if [ -z "$PID" ]; then
  echo "SMOKE FAIL: process $PKG is not running after launch"
  adb logcat -d | tail -300
  exit 1
fi
echo "process alive: $PID"
adb exec-out screencap -p > smoke-launch.png || true
adb shell dumpsys activity activities | grep -i "mResumedActivity" | head -3 || true
if adb logcat -d | grep -q "FATAL EXCEPTION"; then
  echo "SMOKE FAIL: FATAL EXCEPTION in logcat"
  adb logcat -d | grep -A 40 "FATAL EXCEPTION" | head -80
  exit 1
fi
echo "SMOKE PASS"
