#!/usr/bin/env python3
"""Drive the app with uiautomator so CI can screenshot the screens we care about.

Every tap comes from the live view hierarchy; nothing here guesses coordinates
except inside a slider track we read from the hierarchy first.
"""
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

PKG = 'com.vanpire.music'


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout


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
        b = n.get('bounds') or ''
        m = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', b)
        if not m:
            continue
        x1, y1, x2, y2 = map(int, m.groups())
        out.append({
            'label': text or desc,
            'text': text,
            'desc': desc,
            'cls': n.get('class') or '',
            'clickable': n.get('clickable') or '',
            'x': (x1 + x2) // 2,
            'y': (y1 + y2) // 2,
            'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2,
        })
    return out


def nodes():
    return [(n['label'], n['x'], n['y']) for n in raw_nodes() if n['label']]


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


def dump(tag):
    print('--- hierarchy at %s ---' % tag)
    for n in raw_nodes():
        if n['label'] or n['clickable'] == 'true':
            print('  node %s clickable=%s %r %d %d %d %d' % (n['cls'], n['clickable'], n['label'],
                                                             n['x1'], n['y1'], n['x2'], n['y2']))


def sliders():
    return [n for n in raw_nodes() if 'SeekBar' in n['cls'] or 'ProgressBar' in n['cls']]


def set_slider(bar, fraction):
    """Tap a point along a slider track we just read from the hierarchy."""
    x = int(bar['x1'] + (bar['x2'] - bar['x1']) * fraction)
    y = bar['y']
    print('slider %s -> fraction %.2f at %d,%d' % (bar['cls'], fraction, x, y))
    sh('adb shell input tap %d %d' % (x, y))
    time.sleep(2.0)


def scroll_until(candidates, tries=10, max_len=40):
    for _ in range(tries):
        if find(candidates, max_len):
            return True
        sh('adb shell input swipe 160 520 160 200 300')
        time.sleep(1.2)
    return bool(find(candidates, max_len))


def goto_settings():
    """Settings sits behind the Profile icon in the home top bar."""
    if find(['Appearance'], 40):
        print('already in settings')
        return True
    for attempt in range(3):
        if tap(['Profile'], timeout=6):
            time.sleep(2.5)
            shot('screen-profile.png')
            print('profile labels:', labels())
            if find(['Appearance'], 40):
                return True
            if tap(['Settings', 'Preferences', 'More'], timeout=6):
                time.sleep(2.0)
                if find(['Appearance'], 40):
                    return True
        print('settings attempt %d did not land' % attempt)
        sh('adb shell input keyevent KEYCODE_BACK')
        time.sleep(1.5)
    dump('settings-failure')
    return False


def main():
    print('--- launching ---')
    sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    time.sleep(8)
    shot('screen-01-launch.png')
    print('launch labels:', labels())

    # Onboarding: each step has its own consent button. Declining diagnostics is deliberate.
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
    print('home labels:', labels())

    if not goto_settings():
        print('could not reach settings')
    shot('screen-03-settings.png')
    print('settings labels:', labels())

    tap(['Appearance'], timeout=8)
    shot('screen-04-appearance.png')
    print('appearance labels:', labels())

    found = scroll_until(['Transparency'], tries=10)
    print('transparency slider present:', found)
    shot('screen-05-appearance-glass.png')
    print('glass labels:', labels())

    bars = sliders()
    for i, b in enumerate(bars):
        print('bar %d' % i, b['cls'], b['x1'], b['y1'], b['x2'], b['y2'])
    if len(bars) >= 2:
        set_slider(bars[0], 0.02)   # transparency near minimum
        set_slider(bars[1], 0.98)   # strength near maximum
        shot('screen-06-glass-strong.png')
        set_slider(bars[0], 0.98)   # transparency near maximum
        set_slider(bars[1], 0.02)   # strength near minimum
        shot('screen-07-glass-clear.png')
        set_slider(bars[0], 0.45)
        set_slider(bars[1], 0.65)
    else:
        print('fewer than two sliders visible, skipping the extremes')

    # Library list: scroll it and read the renderer's own frame stats.
    tap(['Back', 'Navigate up', 'Close'], timeout=4)
    tap(['Back', 'Navigate up', 'Close'], timeout=4)
    tap(['Home'], timeout=8)
    tap(['Library'], timeout=8)
    shot('screen-08-library.png')
    print('library labels:', labels())
    sh('adb shell dumpsys gfxinfo %s reset >/dev/null 2>&1' % PKG)
    for _ in range(6):
        sh('adb shell input swipe 160 520 160 200 220')
        time.sleep(0.8)
    for _ in range(6):
        sh('adb shell input swipe 160 200 160 520 220')
        time.sleep(0.8)
    sh('adb shell dumpsys gfxinfo %s > gfxinfo.txt 2>/dev/null' % PKG)
    print('--- gfxinfo ---')
    print(sh("grep -E 'Total frames rendered|Janky frames|50th percentile|90th percentile|95th percentile|99th percentile|Number Missed Vsync' gfxinfo.txt"))

    # Home -> play something -> mini player and the now-playing sheet, where the glass panels live.
    tap(['Home'], timeout=8)
    shot('screen-09-home.png')
    song = tap(['Silent Night', 'Jingle Bell Rock', 'I Saw Mommy Kissing Santa Claus', 'WTF GOIN'], timeout=8)
    time.sleep(7)
    shot('screen-10-miniplayer.png')
    print('miniplayer labels:', labels())
    if song:
        hit = None
        for n in raw_nodes():
            if n['label'] and n['label'] == song and n['y'] > 430:
                hit = n
                break
        if not hit:
            for n in raw_nodes():
                if n['clickable'] == 'true' and 430 < n['y'] < 600 and n['label']:
                    hit = n
                    break
        if hit:
            print('tap mini player %r at %d,%d' % (hit['label'], hit['x'], hit['y']))
            sh('adb shell input tap %d %d' % (hit['x'], hit['y']))
            time.sleep(4)
        else:
            print('no mini player node found')
            dump('miniplayer-failure')
    shot('screen-11-player.png')
    print('player labels:', labels())


if __name__ == '__main__':
    main()
    sys.exit(0)
