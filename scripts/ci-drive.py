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
    """Run a shell command with a hard timeout.

    uiautomator dump hangs when the UI is busy, and a single unbounded call stalled a whole smoke job
    for thirty minutes twice. Every call is bounded now, and a timeout is reported rather than raised.
    """
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=45).stdout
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
    # Get back to a main screen first: the Profile icon only exists where the bottom nav is shown.
    for _ in range(6):
        current = labels()
        if all(x in current for x in ('Home', 'Search', 'Library')):
            break
        sh('adb shell input keyevent KEYCODE_BACK')
        time.sleep(1.2)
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


def device_responsive():
    """One cheap round trip. Night mode restarts system UI and can leave the emulator wedged, and
    every later adb call would then burn its timeout, which is what stalled whole smoke jobs."""
    return 'ok' in sh('adb shell echo ok')


def to_dark_theme():
    """Switch the system to dark mode and relaunch, so the app follows it.

    Driving the in-app Appearance page turned out to be unreliable - the theme control is not on the
    page the driver lands on - so this uses the platform switch instead, which the app follows when
    its theme setting is the default 'follow system'.
    """
    sh('adb shell cmd uimode night yes')
    time.sleep(3)
    if not device_responsive():
        print('dark pass: device unresponsive after night mode, skipping the dark captures')
        return False
    sh('adb shell am force-stop %s' % PKG)
    time.sleep(1)
    sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    time.sleep(10)
    print('dark pass: system night mode on, app relaunched')
    return True


def dark_pass():
    """Same two surfaces on the dark theme: home with the pill, and the now-playing sheet.

    A fixed tap coordinate missed twice - once landing on the search field - so this relaunches the
    app to a known state, dismisses the keyboard, and finds the pill through the hierarchy.
    """
    if not to_dark_theme():
        return
    sh('adb shell input keyevent 4')
    time.sleep(1.0)
    tap(['Home'], timeout=8)
    time.sleep(2.0)
    if 'Speed dial' not in labels():
        print('dark pass: not on home, relaunching')
        sh('adb shell am force-stop %s' % PKG)
        time.sleep(1)
        sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
        time.sleep(10)
    shot('screen-20-dark-home.png')
    print('dark home labels:', labels()[:16])

    hit = None
    for n in raw_nodes():
        if n['clickable'] == 'true' and n['y1'] >= 520 and n['y2'] <= 640 and (n['x2'] - n['x1']) >= 180:
            if hit is None or (n['x2'] - n['x1']) > (hit['x2'] - hit['x1']):
                hit = n
    if hit:
        print('dark pass: tapping pill at %d,%d width %d' % (hit['x1'] + 40, hit['y'], hit['x2'] - hit['x1']))
        sh('adb shell input tap %d %d' % (hit['x1'] + 40, hit['y']))
        time.sleep(4.5)
    else:
        print('dark pass: no pill found in the hierarchy')
    shot('screen-21-dark-sheet.png')
    print('dark sheet labels:', labels()[:20])
    tap(['Collapse', 'Close'], timeout=5)
    time.sleep(2.0)
    shot('screen-22-dark-pill.png')
    print('dark pill labels:', labels()[:16])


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

    # ---- Liquid Glass proof: same two surfaces at both extremes of both sliders ----

    def leave_settings():
        for _ in range(4):
            if any(x in labels() for x in ('Home', 'Search', 'Library')):
                return True
            sh('adb shell input keyevent KEYCODE_BACK')
            time.sleep(1.5)
        return any(x in labels() for x in ('Home', 'Search', 'Library'))

    def play_and_capture(tag):
        """Start playback from search, then capture the mini player and the now-playing sheet."""
        leave_settings()
        if tap(['Search'], timeout=8):
            sh('adb shell input text "christmas"')
            time.sleep(1.0)
            sh('adb shell input keyevent 66')
            time.sleep(6)
            cand = None
            for n in raw_nodes():
                lab = n['label']
                if lab and 150 < n['y'] < 520 and len(lab) > 4 and lab.lower() not in CHROME \
                        and ',' not in lab and 'plays' not in lab and '%' not in lab:
                    cand = n
                    break
            if cand:
                sh('adb shell input tap %d %d' % (cand['x'], cand['y']))
                time.sleep(6)
            tap(['Play all', 'Play', 'Shuffle'], timeout=5)
            time.sleep(8)
        shot('screen-%s-miniplayer.png' % tag)
        print('%s miniplayer labels:' % tag, labels()[:20])
        hit = None
        for n in raw_nodes():
            if n['clickable'] == 'true' and n['y1'] >= 540 and n['y2'] <= 640 and (n['x2'] - n['x1']) >= 240:
                hit = n
        if hit:
            sh('adb shell input tap %d %d' % (hit['x1'] + 55, hit['y']))
            time.sleep(4)
        shot('screen-%s-sheet.png' % tag)
        print('%s sheet labels:' % tag, labels()[:20])
        tap(['Collapse'], timeout=5)
        time.sleep(1.5)

    bars = open_glass()
    shot('screen-03-appearance-glass.png')
    print('glass labels:', labels())

    if bars:
        set_glass(bars, transparency=0.20, strength=0.95)
        preview_shot('screen-04-glass-strong-preview.png')
        play_and_capture('05-strong')
        bars = open_glass()
        if bars:
            set_glass(bars, transparency=0.95, strength=0.20)
            preview_shot('screen-06-glass-clear-preview.png')
            play_and_capture('07-clear')
        else:
            print('could not reopen the glass settings for the second extreme')
    else:
        print('sliders not reachable, nothing to prove')

    # One scroll pass with the blur at full strength, so a cliff would show up.
    bars = open_glass()
    if bars:
        set_glass(bars, transparency=0.45, strength=1.0)
    to_library()
    measure('glass-full')
    shot('screen-08-library.png')

    # Same surfaces on the dark theme: the theme colour is what made the controls look tinted on his phone.
    dark_pass()

if __name__ == '__main__':
    main()
    sys.exit(0)
