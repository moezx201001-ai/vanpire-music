#!/usr/bin/env python3
"""Opens a freshly installed build, walks first-run setup, then opens the Updates screen and records
what it says. The update check does not run before setup finishes, so a probe that skips setup sees
nothing at all and grades the app wrongly.
"""
import importlib.util
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('shots', os.path.join(HERE, 'ci-shots.py'))
shots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shots)

PKG = 'com.vanpire.music'
SETUP_LABELS = ['Begin setup', 'No', 'Continue', 'Finish', 'Skip', 'Done', 'Get started']


def labels():
    return [n['label'] for n in shots.raw_nodes() if n['label']]


def finish_setup():
    for _ in range(10):
        seen = labels()
        if not seen:
            time.sleep(2.0)
            continue
        if any('Step' in s for s in seen) or any(s in SETUP_LABELS for s in seen):
            for want in SETUP_LABELS:
                if any(s.lower() == want.lower() for s in seen):
                    shots.tap_one([want], tries=1)
                    break
            continue
        return True
    return False


def main():
    shots.sh('adb shell monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    time.sleep(12)
    ok = finish_setup()
    print('setup finished:', ok)
    shots.sh('adb shell am start -a com.metrolist.music.action.UPDATES -n %s/com.metrolist.android.MainActivity' % PKG)
    time.sleep(10)
    shots.shot('shot-00-update-check.png')
    print('updates screen labels:', labels()[:20])


if __name__ == '__main__':
    main()
    sys.exit(0)
