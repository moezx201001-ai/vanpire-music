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
CHROME = {
    'home', 'search', 'library', 'back', 'profile', 'history', 'listen together', 'settings',
    'appearance', 'interface', 'content', 'playback', 'lyrics', 'privacy & security',
    'open a random item', 'recognize music', 'shuffle', 'speed dial', 'more options',
    'sign in', 'statistics', 'integrations', 'search settings',
    'top results', 'tracks', 'play', 'save', 'more options', 'clear', 'songs', 'videos',
    'albums', 'artists', 'playlists', 'all', 'top result', 'show all',
}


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


def swipe_up():
    sh('adb shell input swipe 160 520 160 220 300')
    time.sleep(1.2)


def open_settings():
    if find(['Appearance'], 40):
        return True
    for attempt in range(3):
        if tap(['Profile'], timeout=6):
            time.sleep(2.0)
            if find(['Appearance'], 40):
                return True
            if tap(['Settings', 'Preferences'], timeout=6):
                time.sleep(2.0)
                if find(['Appearance'], 40):
                    return True
        print('settings attempt %d did not land' % attempt)
        sh('adb shell input keyevent KEYCODE_BACK')
        time.sleep(1.5)
    dump('settings-failure')
    return False


def open_glass():
    """Appearance page scrolled so the Liquid Glass group and both sliders are on screen."""
    if not open_settings():
        return None
    if not find(['Appearance'], 40):
        return None
    if not find(['Transparency'], 40):
        tap(['Appearance'], timeout=8)
        time.sleep(1.5)
    for _ in range(8):
        bars = glass_bars()
        if len(bars) == 2:
            return bars
        swipe_up()
    print('could not get both glass sliders on screen')
    dump('glass-failure')
    return None


def glass_bars():
    """The two sliders that sit next to the Transparency and Strength labels."""
    raw = raw_nodes()
    bars = [n for n in raw if 'SeekBar' in n['cls']]
    out = []
    for want in ('Transparency', 'Strength'):
        lab = None
        for n in raw:
            if n['label'].lower().startswith(want.lower()):
                lab = n
                break
        if not lab:
            continue
        best = None
        for b in bars:
            dy = b['y'] - lab['y']
            if -40 < dy < 160:
                if best is None or abs(dy) < abs(best['y'] - lab['y']):
                    best = b
        if best:
            out.append((want, lab, best))
    return out


def pct_labels():
    return [n['label'] for n in raw_nodes() if n['label'].endswith('%')]


def drag_track(bar, frac, method='swipe'):
    x = int(bar['x1'] + (bar['x2'] - bar['x1']) * frac)
    y = bar['y']
    if method == 'swipe':
        sh('adb shell input swipe %d %d %d %d 600' % (bar['x1'] + 4, y, x, y))
    elif method == 'motionevent':
        sh('adb shell input motionevent DOWN %d %d' % (bar['x1'] + 4, y))
        for step in range(1, 6):
            xx = int(bar['x1'] + 4 + (x - bar['x1'] - 4) * step / 5.0)
            sh('adb shell input motionevent MOVE %d %d' % (xx, y))
            time.sleep(0.08)
        sh('adb shell input motionevent UP %d %d' % (x, y))
    time.sleep(2.0)


def tap_track(bar, frac):
    span = bar['x2'] - bar['x1']
    x = int(bar['x1'] + max(0.02, min(0.98, frac)) * span)
    sh('adb shell input tap %d %d' % (x, bar['y']))
    time.sleep(1.8)
    return x


def set_glass(bars, transparency=None, strength=None):
    """Compose sliders here take a tap on the track; drags and the d-pad did nothing."""
    before = pct_labels()
    print('slider values before:', before)
    for want, lab, bar in bars:
        frac = transparency if want == 'Transparency' else strength
        if frac is None:
            continue
        print('slider %s bounds x%d..%d y%d' % (want, bar['x1'], bar['x2'], bar['y']))
        for f in (frac, 0.15 if frac < 0.5 else 0.85):
            x = tap_track(bar, f)
            now = pct_labels()
            print('  tap %.2f at x=%d -> %s' % (f, x, now))
            if now != before:
                break
    print('slider values after:', pct_labels())


def preview_shot(name):
    """Nudge the page until the preview card is fully on screen, capture it, then go back to the sliders."""
    for _ in range(6):
        pill = None
        for n in raw_nodes():
            if n['label'] == 'vanpire' and n['y2'] - n['y1'] < 120:
                pill = n
                break
        if pill and pill['y1'] > 90 and pill['y2'] < 560:
            shot(name)
            break
        if pill and pill['y1'] <= 90:
            sh('adb shell input swipe 160 200 160 380 300')
        else:
            sh('adb shell input swipe 160 380 160 200 300')
        time.sleep(0.9)
    else:
        print('could not centre the preview card')
        shot(name)
    for _ in range(6):
        if find(['Transparency'], 40):
            return
        sh('adb shell input swipe 160 520 160 200 300')
        time.sleep(0.9)


def measure(tag):
    """Scroll the library list and read the renderer's own frame stats for that scroll."""
    sh('adb shell dumpsys gfxinfo %s reset >/dev/null 2>&1' % PKG)
    for _ in range(6):
        sh('adb shell input swipe 160 520 160 200 220')
        time.sleep(0.8)
    for _ in range(6):
        sh('adb shell input swipe 160 200 160 520 220')
        time.sleep(0.8)
    sh('adb shell dumpsys gfxinfo %s > gfxinfo-%s.txt 2>/dev/null' % (PKG, tag))
    print('--- gfxinfo %s ---' % tag)
    print(sh("grep -E 'Total frames rendered|Janky frames|50th percentile|90th percentile|95th percentile|99th percentile' gfxinfo-%s.txt" % tag))


def to_library():
    tap(['Back', 'Navigate up', 'Close'], timeout=4)
    tap(['Back', 'Navigate up', 'Close'], timeout=4)
    tap(['Home'], timeout=6)
    tap(['Library'], timeout=8)


def main():
    print('--- launching ---')
    sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    time.sleep(8)
    shot('screen-01-launch.png')
    print('launch labels:', labels())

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

    # Liquid Glass settings page, with both sliders and the preview card.
    bars = open_glass()
    shot('screen-03-appearance-glass.png')
    print('glass labels:', labels())

    if bars:
        set_glass(bars, transparency=0.15, strength=0.90)
        preview_shot('screen-04-glass-strong.png')
        bars = open_glass()
        set_glass(bars, transparency=0.85, strength=0.10)
        preview_shot('screen-05-glass-clear.png')
        bars = open_glass()
        set_glass(bars, transparency=0.45, strength=0.65)
    else:
        print('sliders not reachable, skipping the extremes')

    # Frame stats for the library list with the blur off, then with it at full strength.
    to_library()
    shot('screen-06-library.png')
    print('library labels:', labels())
    to_library()
    measure('warmup')
    bars_off = open_glass()
    if bars_off:
        set_glass(bars_off, strength=0.15)
    to_library()
    measure('glass-off')

    bars_on = open_glass()
    if bars_on:
        set_glass(bars_on, strength=0.85)
    to_library()
    measure('glass-full')

    # Home -> play something -> mini player and the now-playing sheet, where the glass panels live.
    tap(['Home'], timeout=8)
    shot('screen-07-home.png')
    played = None
    if tap(['Search'], timeout=8):
        sh('adb shell input text "christmas"')
        time.sleep(1.0)
        sh('adb shell input keyevent 66')
        time.sleep(6)
        shot('screen-07b-search.png')
        print('search labels:', labels())
        for attempt in range(4):
            cand = None
            for n in raw_nodes():
                lab = n['label']
                if (lab and 120 < n['y'] < 520 and len(lab) > 4
                        and lab.lower() not in CHROME
                        and ',' not in lab and 'plays' not in lab and '%' not in lab):
                    cand = n
                    break
            if not cand:
                print('no result row candidate')
                break
            row = None
            for n in raw_nodes():
                if n['clickable'] == 'true' and n['x1'] <= cand['x'] <= n['x2'] and n['y1'] <= cand['y'] <= n['y2']:
                    row = n
            target = row or cand
            print('tap result %r row %s at %d,%d' % (cand['label'], row['label'] if row else None, target['x'], target['y']))
            sh('adb shell input tap %d %d' % (target['x'], target['y']))
            time.sleep(7)
            if find(['Pause', 'Collapsed player', 'Open player', 'Mini player'], 30) or \
                    any(n['label'] == cand['label'] and n['y'] > 430 for n in raw_nodes()):
                played = cand['label']
                break
            print('no playback after tap, trying the next row')
    if not played:
        for cand in ('Play', 'Shuffle', 'Play all'):
            if tap([cand], timeout=4):
                time.sleep(8)
                played = cand
                break
    print('playing:', played)
    shot('screen-08-miniplayer.png')
    print('miniplayer labels:', labels())

    tap(['Home'], timeout=6)
    time.sleep(2)
    shot('screen-08b-home-miniplayer.png')
    hit = None
    for n in raw_nodes():
        if n['label'] and n['y'] > 430 and (n['label'] == played or n['desc'] in ('Collapsed player', 'Open player')):
            hit = n
            break
    if not hit:
        best = 0
        for n in raw_nodes():
            width = n['x2'] - n['x1']
            if (n['clickable'] == 'true' and n['y1'] >= 540 and n['y2'] <= 640
                    and width >= 240 and width > best):
                hit = n
                best = width
        if hit:
            # tap the left side of the bar, over the title, so we open the sheet instead of toggling play
            hit = dict(hit, x=hit['x1'] + 55)
    if hit:
        print('mini player bar at %d,%d w=%d' % (hit['x'], hit['y'], hit['x2'] - hit['x1']))
        points = [(60, hit['y']), (160, hit['y']), (160, hit['y1'] + 12)]
        for i, (x, y) in enumerate(points):
            sh('adb shell input tap %d %d' % (x, y))
            time.sleep(3.5)
            shot('screen-09-player-%d.png' % (i + 1))
            labs = labels()
            print('after tap %d,%d: %s' % (x, y, labs[:18]))
            if any(l in labs for l in ('Queue', 'Lyrics', 'Up next', 'Related')):
                print('sheet opened')
                break
        else:
            sh('adb shell input swipe 160 600 160 320 350')
            time.sleep(3.5)
            shot('screen-09-player-4.png')
            print('after swipe up:', labels()[:18])
    else:
        print('no mini player node found')
        dump('miniplayer-failure')
    shot('screen-09-player.png')
    print('player labels:', labels())


if __name__ == '__main__':
    main()
    sys.exit(0)
