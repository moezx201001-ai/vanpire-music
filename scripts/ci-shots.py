#!/usr/bin/env python3
"""Fast screenshot pass: home, library and a playlist, in light and (if the device allows) dark.

This exists because the full driver makes hundreds of uiautomator dumps and on a software-rendered
emulator that ran past the job timeout four times in a row. Everything here is bounded: a handful of
dumps, no slider dragging, no playback, and the dark pass is skipped the moment the device stops
answering.
"""
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

PKG = 'com.vanpire.music'


def sh(cmd, timeout=45):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout).stdout
    except subprocess.TimeoutExpired:
        print('timeout:', cmd)
        return ''


def raw_nodes():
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
        m = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', n.get('bounds') or '')
        if not m:
            continue
        x1, y1, x2, y2 = map(int, m.groups())
        out.append({'label': text or desc, 'x': (x1 + x2) // 2, 'y': (y1 + y2) // 2,
                    'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'clickable': n.get('clickable') or ''})
    return out


def tap_one(candidates, tries=3):
    """One dump, then tap the best match. No polling loop: dumps are the expensive part."""
    for _ in range(tries):
        nodes = [n for n in raw_nodes() if n['label']]
        for want in candidates:
            for n in nodes:
                if n['label'].lower() == want.lower():
                    print('tap %r' % n['label'])
                    sh('adb shell input tap %d %d' % (n['x'], n['y']))
                    time.sleep(2.0)
                    return True
        time.sleep(1.0)
    print('no match for', candidates)
    return False


def tap_bottom(label, min_y=440):
    """Tap a bottom-navigation item by label, ignoring the same word in a page title."""
    for n in raw_nodes():
        if n['label'].lower() == label.lower() and n['y'] >= min_y:
            print('tap bottom %r' % n['label'])
            sh('adb shell input tap %d %d' % (n['x'], n['y']))
            return True
    print('no bottom tab for', label)
    return False


def shot(name):
    sh('adb exec-out screencap -p > %s' % name, timeout=60)
    print('screenshot', name)


def device_ok():
    return 'ok' in sh('adb shell echo ok', timeout=20)


def main():
    sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    time.sleep(10)
    shot('shot-01-launch.png')

    # Onboarding, bounded.
    # The walk is six onboarding pages; four tries left the app stuck on "Step 5 of 6" and every
    # later shot captured the settings page instead of Home.
    for _ in range(10):
        labels = [n['label'].lower() for n in raw_nodes() if n['label']]
        if any(x in labels for x in ('home', 'search', 'library')):
            break
        if not tap_one(['Begin setup', 'Get started', 'No', 'Not now', 'Skip', 'Next', 'Continue',
                        "Don't allow", 'Deny', 'Done', 'Finish', 'Allow']):
            break
        time.sleep(1.5)

    shot('shot-02-home.png')
    print('home labels:', [n['label'] for n in raw_nodes() if n['label']][:18])

    if tap_one(['Library']):
        time.sleep(2.0)
        shot('shot-03-library.png')
        print('library labels:', [n['label'] for n in raw_nodes() if n['label']][:18])
        # The first playlist or album tile on the page.
        tile = None
        for n in raw_nodes():
            if n['clickable'] == 'true' and 200 < n['y'] < 520 and (n['x2'] - n['x1']) > 60:
                tile = n
                break
        if tile:
            sh('adb shell input tap %d %d' % (tile['x'], tile['y']))
            time.sleep(3.0)
            shot('shot-04-playlist.png')
            print('playlist labels:', [n['label'] for n in raw_nodes() if n['label']][:18])

    # Scrolled straight after the home shot: album art under the glass top bar is the Liquid Glass
    # proof shot. The app restores its last route on launch, so tap the Home tab first or this lands
    # on whatever screen the previous run left behind.
    if device_ok():
        # The app restores its last route, and a detail screen has no bottom bar at all: walk back to
        # the tabs before looking for Home, or the swipe scrolls whatever was left open.
        for _ in range(4):
            if tap_bottom('Home'):
                break
            sh('adb shell input keyevent KEYCODE_BACK')
            time.sleep(1.5)
        time.sleep(2.0)
        sh('adb shell input swipe 160 560 160 180 400')
        time.sleep(2.5)
        shot('shot-07-home-scrolled.png')
        sh('adb shell input swipe 160 180 160 560 300')
        time.sleep(1.5)
        # The other end of the transparency slider, same screen, so the two are comparable.
        sh('adb shell am start -n %s/com.metrolist.android.MainActivity --ei vanpire_glass_transparency 100' % PKG)
        time.sleep(3.0)
        sh('adb shell input swipe 160 560 160 180 400')
        time.sleep(2.0)
        shot('shot-09-home-scrolled-clear.png')
        sh('adb shell am start -n %s/com.metrolist.android.MainActivity --ei vanpire_glass_transparency 45' % PKG)
        time.sleep(2.0)
        # Frame cost of the current single-capture glass, for the cards tradeoff: reset, scroll, read.
        sh('adb shell dumpsys gfxinfo %s reset' % PKG)
        for _ in range(4):
            sh('adb shell input swipe 160 520 160 220 250')
            time.sleep(0.4)
        sh('adb shell dumpsys gfxinfo %s > gfxinfo-scroll.txt' % PKG)
        print('gfxinfo captured')
    else:
        print('scrolled pass skipped: device not answering')

    # Player and lyrics: the list layout needs a picture, not a description. Best effort, every step
    # guarded, because a slow emulator can miss a tap.
    if device_ok():
        tap_bottom('Home')
        time.sleep(1.5)
        # The emulator screen is 320x640: the speed dial grid sits around y 330-600.
        tiles = [n for n in raw_nodes() if n['clickable'] == 'true' and 330 < n['y'] < 600 and (n['x2'] - n['x1']) > 60]
        if not tiles:
            # A missing screenshot must never look like a pass.
            print('FAIL: no speed dial tile on screen for the player capture')
            sys.exit(2)
        # Not the first tile: that one is Liked songs, which is empty on a fresh install.
        tile = tiles[min(1, len(tiles) - 1)]
        if tiles:
            sh('adb shell input tap %d %d' % (tile['x'], tile['y']))
            time.sleep(4.5)
            # Song rows carry a title; filter out the toolbar and the chips by requiring a label
            # that is not one of the known controls.
            skip = {'date added', 'reorder', 'search', 'play', 'shuffle', 'library', 'home'}
            rows = [
                n for n in raw_nodes()
                if n['clickable'] == 'true' and 200 < n['y'] < 600 and n['label']
                and n['label'].strip().lower() not in skip and len(n['label']) > 3
            ]
            if not rows:
                print('FAIL: no song row on screen for the player capture')
                sys.exit(2)
            if rows:
                sh('adb shell input tap %d %d' % (rows[0]['x'], rows[0]['y']))
                time.sleep(6.0)
                # The mini player sits just above the floating bar.
                sh('adb shell input tap 160 545')
                time.sleep(3.0)
                shot('shot-10-player.png')
                sh('adb shell am start -n %s/com.metrolist.android.MainActivity --ei vanpire_lyrics_list 1' % PKG)
                time.sleep(3.0)
                shot('shot-11-player-lyrics-list.png')
                sh('adb shell am start -n %s/com.metrolist.android.MainActivity --ei vanpire_lyrics_list 0' % PKG)
                time.sleep(1.5)

    # Dark, only if the device still answers after the system switch.
    sh('adb shell cmd uimode night yes')
    time.sleep(3)
    if not device_ok():
        print('dark pass: device unresponsive after night mode, skipped')
        return
    sh('adb shell am force-stop %s' % PKG)
    time.sleep(1)
    sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    time.sleep(10)
    shot('shot-05-dark-home.png')
    sh('adb shell input swipe 160 560 160 180 400')
    time.sleep(2.0)
    shot('shot-08-dark-home-scrolled.png')
    sh('adb shell input swipe 160 180 160 560 300')
    time.sleep(1.5)
    if tap_one(['Library']):
        time.sleep(2.0)
        shot('shot-06-dark-library.png')
    print('dark labels:', [n['label'] for n in raw_nodes() if n['label']][:18])


if __name__ == '__main__':
    main()
    sys.exit(0)
