#!/usr/bin/env python3
"""Drive the app with uiautomator so CI can screenshot the screens we care about.

Every tap comes from the live view hierarchy; nothing here guesses coordinates.
"""
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

PKG = 'com.vanpire.music'


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout


def nodes():
    sh('adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1')
    xml = sh('adb shell cat /sdcard/ui.xml')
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
        out.append((label, (x1 + x2) // 2, (y1 + y2) // 2))
    return out


def find(candidates, max_len=28):
    """Return (label, x, y) for the first node that exactly matches a candidate, else a short substring match."""
    current = nodes()
    low = [(l, x, y) for l, x, y in current if len(l) <= max_len]
    for cand in candidates:
        for l, x, y in low:
            if l.lower() == cand.lower():
                return l, x, y
    for cand in candidates:
        for l, x, y in low:
            if cand.lower() in l.lower():
                return l, x, y
    return None


def tap(candidates, timeout=10, max_len=28):
    deadline = time.time() + timeout
    while time.time() < deadline:
        hit = find(candidates, max_len)
        if hit:
            label, x, y = hit
            print('tap %r at %d,%d' % (label, x, y))
            sh('adb shell input tap %d %d' % (x, y))
            time.sleep(1.8)
            return label
        time.sleep(1.0)
    print('no match for', candidates)
    return None


def shot(name):
    sh('adb exec-out screencap -p > %s' % name)
    print('screenshot', name)


def labels():
    return [l for l, _, _ in nodes()]


def main():
    print('--- launching ---')
    sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    time.sleep(6)
    shot('screen-01-launch.png')
    print('labels:', labels()[:25])

    # Onboarding: six steps, each with its own consent button. Declining diagnostics is deliberate.
    tap(['Begin setup', 'Get started'])
    for i in range(12):
        seen = labels()
        if any(x in seen for x in ('Home', 'Songs', 'Library', 'Search')):
            print('onboarding finished')
            break
        got = tap(['No', 'Not now', 'Skip', 'Next', 'Continue', "Don't allow", 'Deny', 'Done', 'Finish', 'Allow'], timeout=6)
        if not got:
            break
        shot('screen-onboarding-%02d.png' % (i + 2))
    shot('screen-02-home.png')
    print('home labels:', labels()[:30])

    tap(['Settings', 'More', 'Menu'], timeout=8)
    shot('screen-03-settings.png')
    print('settings labels:', labels()[:30])

    tap(['Appearance'], timeout=8)
    shot('screen-04-appearance.png')
    print('appearance labels:', labels()[:30])

    for _ in range(8):
        if find(['Transparency'], 40):
            break
        sh('adb shell input swipe 160 520 160 180 300')
        time.sleep(1.2)
    shot('screen-05-liquid-glass.png')
    print('liquid glass labels:', labels()[:30])

    # Now playing, where the glass panels live.
    tap(['Close', 'Back', 'Navigate up'], timeout=4)
    tap(['Close', 'Back', 'Navigate up'], timeout=4)
    tap(['Play'], timeout=6)
    shot('screen-06-player.png')
    print('player labels:', labels()[:30])


if __name__ == '__main__':
    main()
    sys.exit(0)
