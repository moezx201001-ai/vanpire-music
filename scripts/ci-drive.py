#!/usr/bin/env python3
"""Drive the app with uiautomator so CI can screenshot the screens we care about.

Finds a node by text or content-desc, taps its centre, and screenshots. Nothing here
guesses coordinates: every tap comes from the live view hierarchy.
"""
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

PKG = 'com.vanpire.music'


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout


def dump():
    sh('adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1')
    xml = sh('adb shell cat /sdcard/ui.xml')
    return xml


def nodes(xml):
    out = []
    try:
        root = ET.fromstring(xml)
    except Exception:
        return out
    for n in root.iter('node'):
        text = (n.get('text') or '').strip()
        desc = (n.get('content-desc') or '').strip()
        label = text or desc
        if not label:
            continue
        b = n.get('bounds') or ''
        m = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', b)
        if not m:
            continue
        x1, y1, x2, y2 = map(int, m.groups())
        out.append((label, (x1 + x2) // 2, (y1 + y2) // 2, text, desc))
    return out


def tap_label(candidates, timeout=12):
    """Tap the first node whose label matches any candidate (case-insensitive substring)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for label, cx, cy, _, _ in nodes(dump()):
            low = label.lower()
            for cand in candidates:
                if cand.lower() in low:
                    print('tap %r -> %r at %d,%d' % (cand, label, cx, cy))
                    sh('adb shell input tap %d %d' % (cx, cy))
                    time.sleep(1.6)
                    return label
        time.sleep(1.0)
    print('no match for', candidates)
    return None


def shot(name):
    sh('adb exec-out screencap -p > %s' % name)
    print('screenshot', name)


def main():
    print('--- launching ---')
    sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    time.sleep(6)
    shot('screen-01-launch.png')
    print('visible labels:', [n[0] for n in nodes(dump())][:25])

    # onboarding: 6 steps
    tap_label(['Begin setup', 'Get started', 'Continue', 'Next'])
    for i in range(8):
        if not tap_label(['Next', 'Continue', 'Done', 'Finish', 'Allow', 'Skip'], timeout=6):
            break
        shot('screen-onboarding-%02d.png' % (i + 2))
    shot('screen-02-home.png')

    # open settings from wherever it lives
    tap_label(['Settings', 'Open settings'], timeout=8)
    shot('screen-03-settings.png')
    print('settings labels:', [n[0] for n in nodes(dump())][:30])

    tap_label(['Appearance'], timeout=8)
    shot('screen-04-appearance.png')
    print('appearance labels:', [n[0] for n in nodes(dump())][:30])

    # scroll to the Liquid Glass group
    for i in range(6):
        if tap_label(['Transparency'], timeout=2):
            break
        sh('adb shell input swipe 160 500 160 200 300')
        time.sleep(1.0)
    shot('screen-05-liquid-glass.png')


if __name__ == '__main__':
    main()
    sys.exit(0)
